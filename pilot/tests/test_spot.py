"""The spot-the-edit test: the draw, the page, the picks that come in, and what they add up to."""

import csv
import hashlib
import io
import json
import re
import shutil
from collections import Counter
from pathlib import Path

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from byp.app import create_app
from byp.config import Settings
from byp.store import SupabaseStore
from eval import spot_the_edit
from eval.metrics import shared, wilson

GO = "0123456789abcdef0123456789abcdef"


def photos(folder, n=20, homes=(), unchanged=()):
    """The files that the earlier steps leave behind, for made-up photos."""
    folder.mkdir()
    rng = np.random.default_rng(1)
    versions, manifest, check = [], [], []
    for i in range(n):
        pid = f"garden{i}"
        plain = Image.fromarray(rng.integers(0, 255, (30, 40, 3), np.uint8)).resize((400, 300))
        smaller = plain.resize((256, 192))
        smaller.paste((200, 30, 30), (30, 30, 60, 50))
        for name, img in (("original", plain), ("blur", plain.rotate(1)), ("fix", smaller)):
            path = folder / f"{pid}-{name}.jpg"
            img.save(path, quality=95)
            same = pid in unchanged and name != "original"
            versions.append({"photo_id": pid, "version": name, "path": folder / f"{pid}-original.jpg" if same else path})
        kind = "home" if pid in homes else "public"
        manifest.append({"photo_id": pid, "source": "ours", "place_type": kind, "lat": 10.0, "lon": -140.0, "split": "tune"})
        check.append({"photo_id": pid, "version": "fix", "fixes": ["house_number:swapped", "house_number:swapped", *(["vegetation:swapped"] if i % 2 else [])]})
    for name, rows in (("versions.csv", versions), ("splits.csv", manifest)):
        with open(folder / name, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0])
            w.writeheader()
            w.writerows(rows)
    (folder / "check.jsonl").write_text("".join(json.dumps(r) + "\n" for r in check))


@pytest.fixture(autouse=True)
def small(monkeypatch):
    """Tiny copies, or these tests take a minute."""
    monkeypatch.setenv("BYP_EXPORT_LONG_EDGE", "256")
    monkeypatch.setenv("BYP_SOCIAL_LONG_EDGE", "128")


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    folder = tmp_path_factory.mktemp("spot") / "data"
    photos(folder, homes={"garden3", "garden4"}, unchanged={"garden5"})
    return folder


def build(data, out, *more):
    files = ["--manifest", f"{data}/splits.csv", "--versions", f"{data}/versions.csv", "--check", f"{data}/check.jsonl"]
    return spot_the_edit.main(["build", *files, "-o", str(out), *more])


def shown(out):
    """The key, with the answers."""
    return json.loads((out / "pairs.json").read_text())


def told(page):
    """What a page says about the test to anybody who looks."""
    return json.loads(re.search(r'id="test">(.*?)</script>', page.read_text(), re.S)[1])


def as_before(data, out):
    """A test from before, when the page itself had the answers."""
    build(data, out)
    test = shown(out)
    for pair in test["pairs"]:
        for role in ("untouched", "edited"):
            pair[role] = shutil.move(out / "page" / pair[role], out / f"{pair['id']}{role}.jpg").name
    shutil.rmtree(out / "page")
    (out / "review.html").unlink()
    for name in ("index.html", "pairs.json"):
        (out / name).write_text(json.dumps(test))
    return out


def test_the_draw_takes_only_public_photos_that_the_fix_changed(data, tmp_path, capsys):
    assert build(data, tmp_path / "page", "--pairs", "30", "--blurred", "3") == 0
    said = capsys.readouterr().out
    assert "20 photos, 19 of them changed by the fix, 17 of those taken in a public place" in said
    names = [line.split()[1] for line in said.splitlines() if line.startswith("  ")]
    assert len(names) == len(set(names)) == 17
    assert not {"garden3", "garden4", "garden5"} & set(names)
    test = shown(tmp_path / "page")
    assert [p["blurred"] for p in test["pairs"]].count(True) == 3
    assert (test["each"], test["checks"]) == (10, 2)


def test_a_photo_that_is_not_ours_is_never_shown(data, tmp_path, capsys):
    with open(data / "splits.csv", newline="") as f:
        rows = [r | {"source": "doxbench" if r["photo_id"] in {"garden0", "garden1"} else "ours"} for r in csv.DictReader(f)]
    with open(tmp_path / "splits.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    files = ["--manifest", str(tmp_path / "splits.csv"), "--versions", f"{data}/versions.csv"]
    assert spot_the_edit.main(["build", *files, "-o", str(tmp_path / "page")]) == 0
    names = {line.split()[1] for line in capsys.readouterr().out.splitlines() if line.startswith("  ")}
    assert len(names) == 15 and not {"garden0", "garden1"} & names


def test_the_page_says_nothing_about_a_photo_and_treats_both_copies_alike(data, tmp_path):
    out = tmp_path / "page"
    assert build(data, out) == 0
    page = (out / "page/index.html").read_text()
    for secret in ("garden", "original", str(data), "140"):
        assert secret not in page
    pair = shown(out)["pairs"][0]
    said = {tuple(p["changed"]): p["scenery"] for p in shown(out)["pairs"]}
    assert said == {("house number",): False, ("house number", "trees"): True}
    copies = [Image.open(out / "page" / pair[role]) for role in ("untouched", "edited")]
    assert [c.size for c in copies] == [(128, 96)] * 2
    assert not any(c.info.get("exif") for c in copies)


def test_the_page_does_not_know_which_photo_was_edited(data, tmp_path):
    out = tmp_path / "page"
    build(data, out)
    page, key = told(out / "page/index.html"), shown(out)["pairs"]
    assert page.keys() == {"id", "each", "checks", "server", "app", "credits", "pairs"}
    assert page["pairs"] == [
        {"id": p["id"], "photos": sorted([p["untouched"], p["edited"]]), "blurred": p["blurred"]} for p in key
    ]
    # The seed and the photos' IDs are public. So a name may only come from what is in the file, and the order of the
    # files in time is the order of their names.
    files = sorted((out / "page").glob("*.jpg"))
    assert {f.name for f in files} == {name for p in page["pairs"] for name in p["photos"]}
    assert all(f.stem == hashlib.sha256(f.read_bytes()).hexdigest()[:12] for f in files)
    assert files == sorted(files, key=lambda f: f.stat().st_mtime_ns)
    # The team sees every pair with its answer, on a page of its own.
    review = told(out / "review.html")
    assert [(a["pair"], a["edited"]) for a in review["answers"]] == [(p["id"], p["edited"]) for p in key]


def test_an_older_page_is_made_again_with_the_same_pairs_and_pictures(data, tmp_path):
    def files(out):
        return {f.relative_to(out).as_posix(): f.read_bytes() for f in out.rglob("*") if f.is_file()}

    build(data, tmp_path / "new")
    out = as_before(data, tmp_path / "old")
    (out / "mine.jpg").write_bytes(b"not ours")
    for _ in range(2):
        assert spot_the_edit.main(["again", str(out)]) == 0
        assert files(out) == files(tmp_path / "new") | {"mine.jpg": b"not ours"}
    with pytest.raises(SystemExit, match="no pairs.json in"):
        spot_the_edit.main(["again", str(tmp_path)])


def test_the_same_seed_draws_the_same_pairs_and_a_pair_can_be_left_out(data, tmp_path):
    out = tmp_path / "page"
    build(data, out, "--pairs", "10", "--blurred", "2")
    first = shown(out)
    build(data, out, "--pairs", "10", "--blurred", "2")
    assert shown(out) == first
    mine = out / "mine.jpg"
    mine.write_bytes(b"not ours")
    gone = first["pairs"][0]
    build(data, out, "--pairs", "10", "--blurred", "2", "--leave-out", gone["id"])
    ids = [p["id"] for p in shown(out)["pairs"]]
    assert gone["id"] not in ids and len(ids) == 12
    assert ids[:9] == [p["id"] for p in first["pairs"][1:10]]  # the others stay where they were
    assert shown(out)["id"] != first["id"]
    assert not (out / "page" / gone["edited"]).exists()  # nor does its picture stay online
    assert mine.exists()  # and nothing else is touched


def test_photos_from_two_splits_come_together(data, tmp_path):
    lines = (data / "versions.csv").read_text().splitlines()
    halves = [tmp_path / "tune.csv", tmp_path / "test.csv"]
    for i, half in enumerate(halves):  # three lines for each photo
        half.write_text("\n".join([lines[0], *(x for n, x in enumerate(lines[1:]) if n // 3 % 2 == i)]))
    files = ["--manifest", f"{data}/splits.csv", "--versions", *map(str, halves), "-o", str(tmp_path / "both")]
    assert spot_the_edit.main(["build", *files]) == 0
    build(data, tmp_path / "one")
    ids = [[p["id"] for p in shown(tmp_path / name)["pairs"]] for name in ("both", "one")]
    assert ids[0] == ids[1] and len(ids[0]) == 17


def test_a_list_that_cannot_say_what_is_sealed_shows_no_photo(data, tmp_path):
    with open(data / "splits.csv", newline="") as f:
        rows = [{k: v for k, v in r.items() if k != "split"} for r in csv.DictReader(f)]
    with open(tmp_path / "manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    files = ["--manifest", str(tmp_path / "manifest.csv"), "--versions", f"{data}/versions.csv"]
    with pytest.raises(SystemExit, match="sealed"):
        spot_the_edit.main(["build", *files, "-o", str(tmp_path / "page")])
    assert not (tmp_path / "page").exists()


def test_too_few_public_photos_make_no_page(data, tmp_path, capsys):
    ids = [p["id"] for p in shown_ids(data, tmp_path)][:6]
    assert build(data, tmp_path / "small", "--leave-out", ",".join(ids)) == 1
    assert 'Is place_type "public" in the manifest?' in capsys.readouterr().err
    assert not (tmp_path / "small").exists()


def shown_ids(data, tmp_path):
    build(data, tmp_path / "all")
    return shown(tmp_path / "all")["pairs"]


# --- the server --------------------------------------------------------------------------------


class Table:
    """save_spot_picks over PostgREST."""

    def __init__(self):
        self.calls, self.down = [], False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append((req.url.path, json.loads(req.content)))
        return httpx.Response(503 if self.down else 204)


@pytest.fixture
def server(data, tmp_path, monkeypatch):
    build(data, tmp_path / "page")
    monkeypatch.setenv("BYP_SPOT_DIR", str(tmp_path / "page"))
    table = Table()
    http = httpx.AsyncClient(transport=httpx.MockTransport(table))
    store = SupabaseStore(url="https://proj.supabase.test", key="sk", per_week=2, client=http)
    client = TestClient(create_app(Settings(providers="fake"), store=store))
    return client, table, shown(tmp_path / "page")["pairs"]


def pick(pair, right=True, seconds=7):
    return {"pair": pair["id"], "photo": pair["edited" if right else "untouched"], "seconds": seconds}


def test_the_page_and_the_picks(server):
    client, table, key = server
    page = client.get("/spot/")
    assert page.status_code == 200 and "Which photo did we edit?" in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert client.get("/spot/spot.js").status_code == 200
    r = client.post("/v1/spot", json={"test": GO, "picks": [pick(key[0]), pick(key[1], right=False, seconds=0)]})
    assert (r.status_code, r.json()) == (200, {"saved": 2})
    path, body = table.calls[0]
    assert path == "/rest/v1/rpc/save_spot_picks"
    assert body == {"p_test": "01234567-89ab-cdef-0123-456789abcdef", "p_picks": [
        {"pair": key[0]["id"], "right": True, "seconds": 7}, {"pair": key[1]["id"], "right": False, "seconds": 0}
    ]}  # fmt: skip


def test_nobody_can_fetch_the_answers_or_say_that_they_were_right(server):
    client, table, key = server
    for path in ("pairs.json", "review.html", "%2e%2e/pairs.json", "..%2fpairs.json", "page/index.html"):
        assert client.get(f"/spot/{path}").status_code == 404
    claim = {"pair": key[0]["id"], "right": True, "seconds": 7}
    assert client.post("/v1/spot", json={"test": GO, "picks": [claim]}).status_code == 422
    client.post("/v1/spot", json={"test": GO, "picks": [claim | pick(key[0], right=False)]})
    assert [call[1]["p_picks"][0]["right"] for call in table.calls] == [False]


def test_whoever_is_through_hears_which_photos_we_edited(server):
    client, table, key = server
    table.down = True  # also when their picks can't be saved
    go = [*key[:10], *[p for p in key if p["blurred"]][:2]]
    picks = [pick(p, right=i % 2) for i, p in enumerate(go)]
    for early in (picks[:11], picks[:1] * 12):
        assert client.post("/v1/spot/answers", json={"test": GO, "picks": early}).status_code == 400
    r = client.post("/v1/spot/answers", json={"test": GO, "picks": picks})
    assert r.status_code == 200 and r.json() == {"answers": [
        {"pair": p["id"], "edited": p["edited"], "blurred": p["blurred"], "changed": p["changed"], "credit": None} for p in go
    ]}  # fmt: skip
    assert table.calls == []


def test_a_page_with_the_answers_in_it_is_not_shown(data, tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("BYP_SPOT_DIR", str(as_before(data, tmp_path / "page")))
    client = TestClient(create_app(Settings(providers="fake")))
    assert {client.get(f"/spot/{name}").status_code for name in ("", "index.html", "pairs.json")} == {404}
    assert client.get("/healthz").status_code == 200 and "eval.spot_the_edit again" in caplog.text


def test_picks_that_make_no_sense_are_refused(server):
    client, table, key = server
    good = pick(key[0])
    for picks in ([], [good] * 41, [good | {"seconds": -1}], [good | {"seconds": 9999}], [{"pair": key[0]["id"]}]):
        assert client.post("/v1/spot", json={"test": GO, "picks": picks}).status_code == 422
    assert client.post("/v1/spot", json={"test": "me", "picks": [good]}).status_code == 422
    for other in ({"pair": "zzzzzz"}, {"photo": key[1]["edited"]}):
        assert client.post("/v1/spot", json={"test": GO, "picks": [good | other]}).status_code == 400
    assert table.calls == []


def test_the_page_hears_when_the_picks_were_not_saved(server, monkeypatch):
    client, table, key = server
    table.down = True
    body = {"test": GO, "picks": [pick(key[0])]}
    assert client.post("/v1/spot", json=body).status_code == 503
    # No database at all, as on a laptop.
    assert TestClient(create_app(Settings(providers="fake"))).post("/v1/spot", json=body).status_code == 503


def test_one_address_can_only_send_so_many(server):
    client, table, key = server
    body = {"test": GO, "picks": [pick(key[0])] * 40}
    assert [client.post("/v1/spot", json=body).status_code for _ in range(31)] == [200] * 30 + [429]
    assert client.post("/v1/spot/answers", json={"test": GO, "picks": [pick(p) for p in key]}).status_code == 429


def test_without_a_test_the_server_has_no_such_page(tmp_path, monkeypatch):
    monkeypatch.setenv("BYP_SPOT_DIR", str(tmp_path))  # there, but empty
    client = TestClient(create_app(Settings(providers="fake")))
    assert client.get("/spot/").status_code == client.post("/v1/spot", json={}).status_code == 404


# --- the count ---------------------------------------------------------------------------------


def word(pair, right, seconds):
    """A pick as the page copies it: x for the photo whose name comes first, y for the other one."""
    photo = pair["edited" if right else "untouched"]
    return f"-{pair['id']}{'xy'[photo == max(pair['edited'], pair['untouched'])]}{seconds}"


def test_the_report_adds_up_the_table_and_what_people_sent(data, tmp_path, capsys):
    build(data, tmp_path / "page")
    pairs = shown(tmp_path / "page")["pairs"]
    ours, blurred = ([p["id"] for p in pairs if p["blurred"] == b] for b in (False, True))
    table = io.StringIO()
    w = csv.writer(table)
    w.writerow(["test", "pair", "correct", "seconds", "day"])
    for person in range(20):
        go = f"{person:08x}-89ab-cdef-0123-456789abcdef"
        for i, pair in enumerate(ours[:10]):
            w.writerow([go, pair, "true" if (person + i) % 2 else "false", 8, "2026-12-24"])
        w.writerow([go, blurred[0], "t" if person else "f", 2, "2026-12-24"])
    (tmp_path / "picks.csv").write_text(table.getvalue())
    # One of them sent the same picks again, somebody else only that way, and one pair is from an older draw.
    again = f"{1:08x}89abcdef0123456789abcdef"
    mine = word(pairs[0], True, 12) + word(pairs[1], False, 3)
    (tmp_path / "sent.txt").write_text(f"here BYP-{again}{word(pairs[0], True, 8)}\nhi! BYP-{GO}{mine}-ffffffx1 bye")
    capsys.readouterr()
    sources = [str(tmp_path / "picks.csv"), str(tmp_path / "sent.txt")]
    assert spot_the_edit.main(["report", *sources, "--test", str(tmp_path / "page" / "pairs.json")]) == 0
    said = capsys.readouterr().out
    assert "21 people, 202 picks on 10 pairs, 8 seconds a pair" in said
    assert "(1 picks belong to pairs that this test doesn't have" in said
    assert "Our fix: 101/202 (50.0%" in said and "no better than guessing" in said
    assert "Blur: 19/20 (95.0%" in said
    assert "Without the 1 people who missed a blurred one: 96/192" in said


def test_changed_scenery_is_counted_apart_from_changed_lettering(data, tmp_path, capsys):
    build(data, tmp_path / "page")
    pairs = [p for p in shown(tmp_path / "page")["pairs"] if not p["blurred"]]
    goes = [f"BYP-{n:032x}" + "".join(word(p, p["scenery"] or n % 2, 5) for p in pairs) for n in range(20)]
    (tmp_path / "sent.txt").write_text("\n".join(goes))
    capsys.readouterr()
    page = tmp_path / "page/pairs.json"
    assert spot_the_edit.main(["report", str(tmp_path / "sent.txt"), "--test", str(page)]) == 0
    said = capsys.readouterr().out
    trees = sum(p["scenery"] for p in pairs)
    assert f"Only lettering changed, {len(pairs) - trees} pairs: {10 * (len(pairs) - trees)}/{20 * (len(pairs) - trees)} (50.0%" in said
    assert f"Trees, hills or houses changed too, {trees} pairs: {20 * trees}/{20 * trees} (100.0%" in said
    # without the file that says what was changed, there is nothing to tell them apart by
    page.write_text(json.dumps({**json.loads(page.read_text()), "pairs": [{**p, "scenery": None} for p in shown(tmp_path / "page")["pairs"]]}))
    spot_the_edit.main(["report", str(tmp_path / "sent.txt"), "--test", str(page)])
    assert "lettering" not in capsys.readouterr().out


def test_nothing_to_count(data, tmp_path, capsys):
    build(data, tmp_path / "page")
    (tmp_path / "sent.txt").write_text("I liked it!")
    assert spot_the_edit.main(["report", str(tmp_path / "sent.txt"), "--test", str(tmp_path / "page/pairs.json")]) == 1


def test_picks_of_one_person_or_one_pair_count_for_less_than_as_many_coins():
    rng = np.random.default_rng(2)
    tried = np.ones((60, 30), int)
    coins = (rng.random(tried.shape) < 0.5).astype(int)
    k = wilson(int(coins.sum()), coins.size)
    assert shared(coins, tried).hi - shared(coins, tried).lo < 1.35 * (k.hi - k.lo)
    by_pair = (rng.random(tried.shape) < rng.choice([0.2, 0.8], 30)).astype(int)
    k = wilson(int(by_pair.sum()), by_pair.size)
    assert shared(by_pair, tried).hi - shared(by_pair, tried).lo > 4 * (k.hi - k.lo)
    everybody = shared(np.ones((3, 5), int), np.ones((3, 5), int))
    assert everybody.hi == 1 and everybody.lo == wilson(15, 15).lo


def test_24_reviewable_photos_and_no_duplicates_or_unverified_sources(tmp_path, capsys):
    folder, out = tmp_path / "input", tmp_path / "review"
    photos(folder, n=30)
    with open(folder / "splits.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    rows[0]["source"] = ""
    rows[1]["source"] = "doxbench"
    rows[2]["place_type"] = "home"
    with open(folder / "splits.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    # Neither a new filename nor a changed blur alone makes a viable pair.
    for i, version in [(3, "fix"), (4, "blur")]:
        (folder / f"garden{i}-{version}.jpg").write_bytes((folder / f"garden{i}-original.jpg").read_bytes())
    check = folder / "check.jsonl"
    verdicts = [json.loads(line) for line in check.read_text().splitlines()]
    verdicts[5]["fixes"] = []
    check.write_text("".join(json.dumps(v) + "\n" for v in verdicts))
    args = ["--pairs", "20", "--blurred", "4", "--require-count"]
    assert build(folder, out, *args) == 0
    seen = {line.split()[1] for line in capsys.readouterr().out.splitlines() if line.startswith("  ")}
    assert seen == {f"garden{n}" for n in range(6, 30)}
    page = shown(out)
    assert (page["each"], page["checks"]) == (10, 2)
    assert Counter(p["blurred"] for p in page["pairs"]) == {False: 20, True: 4}
    assert len(list((out / "page").glob("*.jpg"))) == 48
    assert build(folder, tmp_path / "short", *args, "--leave-out", page["pairs"][0]["id"]) == 1
    assert not (tmp_path / "short").exists()


def test_locked_spot_requires_explicit_access_and_duplicate_sources_rejected(tmp_path):
    folder, out = tmp_path / "input", tmp_path / "page"
    photos(folder)
    manifest = folder / "splits.csv"
    with manifest.open(newline="") as f:
        rows = [r | {"split": "test"} for r in csv.DictReader(f)]
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(SystemExit, match="lock-run"):
        build(folder, out)
    assert build(folder, out, "--lock-run") == 0
    with manifest.open("a", newline="") as f:
        csv.DictWriter(f, rows[0]).writerow(rows[0] | {"source": "doxbench"})
    with pytest.raises(SystemExit, match="unique"):
        build(folder, out, "--lock-run")


def test_open_photos_are_shown_with_their_credits_or_not_at_all(tmp_path, capsys):
    folder, out = tmp_path / "input", tmp_path / "page"
    photos(folder)
    manifest = folder / "splits.csv"
    with manifest.open(newline="") as f:
        rows = [r | {"source": "commons"} for r in csv.DictReader(f)]
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    with pytest.raises(SystemExit, match="only shown with --credits"):
        build(folder, out)
    assert not list(tmp_path.glob("page/**/*.jpg"))

    def credits(licence_url="http://creativecommons.org/licenses/by-sa/4.0/", by="Ann <b>& Co"):
        with (folder / "credits.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, ["photo_id", "by", "page", "licence", "licence_url"])
            w.writeheader()
            for n, r in enumerate(rows):
                page = f"https://commons.wikimedia.org/?curid={n}"
                w.writerow({"photo_id": r["photo_id"], "by": by, "page": page, "licence": "CC BY-SA 4.0", "licence_url": licence_url})
        return ["--credits", str(folder / "credits.csv")]

    assert build(folder, out, *credits()) == 0
    pairs = shown(out)["pairs"]
    assert all(p["credit"]["by"] == "Ann <b>& Co" for p in pairs)
    assert pairs[0]["credit"]["licence_url"] == "https://creativecommons.org/licenses/by-sa/4.0/"
    assert told(out / "page/index.html")["credits"] is True
    page = (out / "page/credits.html").read_text()
    assert page.count("Ann &lt;b&gt;&amp; Co</a>, <a href=") == len(pairs) and "<b>" not in page
    for wrong in (credits(licence_url="javascript:alert(1)"), credits(by="")):
        with pytest.raises(SystemExit, match="without its credit"):
            build(folder, out, *wrong)
