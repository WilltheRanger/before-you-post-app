"""The command that puts a whole split through the fixer, against a made-up Gemini and a made-up map."""

import csv
import io
import json
from urllib.parse import parse_qs

import httpx
import numpy as np
import pytest
from PIL import Image

from byp.images import Box
from byp.fix.flow import Fix, FixOutcome, NotFixed
from byp.metadata import scan_hidden_data
from eval import fix_photos, make_versions, patient_map, run_check
from eval.make_splits import sealed_hash
from eval.metrics import pixels_changed
from eval.report import load_checked
from scripts.cost_of_a_fix import DRAWINGS, FakeGemini, answering, draw
from scripts.replay import QuietMap

from .conftest import make_jpeg

HOUSE = DRAWINGS["one house number"]


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "a-key-nobody-has")
    monkeypatch.setenv("BYP_FINDERS", "fake")  # reads nothing on these drawings
    monkeypatch.setenv("BYP_EXPORT_LONG_EDGE", "1024")  # half the server's, to be quick
    monkeypatch.setattr(patient_map, "WAITS_S", (0,))


@pytest.fixture
def here(monkeypatch):
    """The map as the command sees it: ``here(None)`` for one that doesn't answer."""

    def answers(osm) -> None:
        monkeypatch.setattr(fix_photos, "map_of_a_test", lambda settings, file: osm)

    answers(QuietMap())
    return answers


class Photos:
    """A folder with a manifest, and the commands with the names that the docs give everything."""

    def __init__(self, tmp_path, photos: dict[str, bytes | None], split="tune", lat="10.0"):
        self.tmp = tmp_path
        self.fixed, self.check = tmp_path / "fixed", tmp_path / "out" / "check.jsonl"
        self.versions = tmp_path / "versions"
        self.rows = []
        for name, data in photos.items():
            path = tmp_path / f"{name}-as-taken.jpg"
            if data is not None:
                path.write_bytes(data)
            self.rows.append({"photo_id": name, "path": str(path), "lat": lat, "lon": "-140.3", "split": split})
        self.write()

    def write(self):
        with (self.tmp / "splits.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["photo_id", "path", "lat", "lon", "split"])
            w.writeheader()
            w.writerows(self.rows)

    def fix(self, *extra, split="tune", budget="5", gemini=None):
        args = ["--manifest", str(self.tmp / "splits.csv"), "--split", split, *extra]
        args += ["--budget-usd", budget, "--check", str(self.check), "-o", str(self.fixed)]
        with answering(gemini or FakeGemini(HOUSE)):
            return fix_photos.main(args)

    def make_versions(self, *extra):
        args = [str(self.tmp / "splits.csv"), "--boxes", str(self.fixed / "boxes.json"), "-o", str(self.versions)]
        make_versions.main([*args, "--extra", f"fix={self.fixed}", *extra])
        with (self.versions / "versions.csv").open(newline="") as f:
            return {(r["photo_id"], r["version"]): r for r in csv.DictReader(f)}


def taken() -> bytes:
    """The drawn house as a phone would save it: larger than what is sent, and with the place in the file."""
    img = Image.open(io.BytesIO(draw(HOUSE)))
    img = img.resize((1500, round(1500 * img.height / img.width)))
    exif = Image.Exif()
    exif.get_ifd(0x8825).update({1: "N", 2: (10.0, 0.0, 0.0), 3: "W", 4: (140.0, 18.0, 0.0)})
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92, exif=exif)
    return out.getvalue()


# --- from photos to versions ----------------------------------------------------------


def test_photos_come_out_ready_for_the_attacks(tmp_path, here, capsys, monkeypatch):
    photos = Photos(tmp_path, {"p1": taken(), "p2": taken()})
    gemini = FakeGemini(HOUSE)
    assert photos.fix(gemini=gemini) == 0
    said = capsys.readouterr().out
    usd = sum(usd for _, usd in gemini.bills)
    assert "2 of 2 photos are fixed, and 2 of those pass our check" in said and f"${usd:.2f}" in said and usd > 0.05
    # What a person gets back: the size the server hands out, and nothing hidden in the file.
    back = (photos.fixed / "p1.jpg").read_bytes()
    assert max(Image.open(io.BytesIO(back)).size) == 1024 and scan_hidden_data(back) == []

    boxes = json.loads((photos.fixed / "boxes.json").read_text())
    assert boxes.keys() == {"p1", "p2"}
    (number,) = boxes["p1"]
    assert number["kind"] == "house_number" and fix_photos.share(HOUSE.things[0].box, Box(*number["box"])) > 0.9

    row = load_checked(photos.check)["p1", "fix"]
    assert row["passed"] and row["band"] == "far" and row["fixes"] == ["house_number:swapped"]
    # Codes, counts and prices. Nothing that says where it is or what was on the sign.
    assert set(row) == {
        "photo_id", "version", "level", "cost_usd", "ms", "band", "passed", "reasons", "checklist_hits",
        "rounds", "stopped", "made_plain", "fixes", "not_fixed",
    }  # fmt: skip
    assert "4821" not in photos.check.read_text() and "-140" not in photos.check.read_text()

    versions = photos.make_versions()
    assert versions.keys() == {(p, v) for p in ("p1", "p2") for v in ("original", "blur", "fix")}
    assert 0 < float(versions["p1", "fix"]["pixels_changed"]) < 0.05

    # Our own check does the other two. It would take the made-up number on the fixed photo for a real one.
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    args = ["--manifest", str(tmp_path / "splits.csv"), "--versions", str(photos.versions / "versions.csv")]
    run_check.main([*args, "-o", str(photos.check)])
    said = capsys.readouterr()
    assert "4 checks to run (2 already done)" in said.out and "made-up names" not in said.err
    assert load_checked(photos.check)["p1", "fix"] == row


def test_a_file_from_elsewhere_is_no_answer_from_the_fixer(tmp_path, here, capsys, monkeypatch):
    photos = Photos(tmp_path, {"p1": taken()})
    photos.fix()
    photos.make_versions()
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    args = ["--manifest", str(tmp_path / "splits.csv"), "--versions", str(photos.versions / "versions.csv")]
    run_check.main([*args, "-o", str(tmp_path / "other.jsonl")])
    assert "made-up names" in capsys.readouterr().err


def test_nobody_gets_made_up_answers_from_our_check_by_accident(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("BYP_PROVIDERS", raising=False)
    with pytest.raises(SystemExit):
        run_check.main(["--manifest", "m.csv", "--versions", "v.csv", "-o", str(tmp_path / "check.jsonl")])
    assert "BYP_PROVIDERS=live" in capsys.readouterr().err


def test_a_photo_with_nothing_to_hide_is_the_same_in_every_version(tmp_path, here):
    photos = Photos(tmp_path, {"plain": draw(DRAWINGS["nothing to fix"])})
    assert photos.fix(gemini=FakeGemini(DRAWINGS["nothing to fix"])) == 0
    assert json.loads((photos.fixed / "boxes.json").read_text()) == {"plain": []}
    versions = photos.make_versions("--erase")
    assert {v for _, v in versions} == {"original", "blur", "erase", "fix"}
    assert len({r["path"] for r in versions.values()}) == 1  # one picture, so the attacks can ask about it once
    assert {float(r["pixels_changed"]) for r in versions.values()} == {0.0}


def test_the_erased_version_is_only_made_when_asked_for(tmp_path, here):
    photos = Photos(tmp_path, {"p1": taken()})
    photos.fix()
    assert "erase" not in {v for _, v in photos.make_versions()}
    erased = photos.make_versions("--erase")["p1", "erase"]
    assert float(erased["pixels_changed"]) > 0


def test_a_smaller_copy_is_not_taken_for_a_change():
    rng = np.random.default_rng(0)
    grainy = Image.fromarray(rng.normal(128, 12, (1500, 2000, 1)).clip(0, 255).astype(np.uint8).repeat(3, axis=2))
    small = grainy.resize((1000, 750), Image.LANCZOS)
    assert pixels_changed(*make_versions.same_size(grainy, small)) == 0.0
    enlarged = small.resize(grainy.size, Image.LANCZOS)
    assert pixels_changed(*make_versions.same_size(grainy, enlarged)) > 0.2


def test_phone_sized_versions_are_compared_at_the_size_the_app_works_with(monkeypatch):
    monkeypatch.setattr(make_versions, "COMPARED_AT", 200)
    photo = Image.new("RGB", (300, 400), (90, 90, 90))
    a, b = make_versions.same_size(photo, photo.copy())
    assert a.shape == b.shape == (200, 150, 3)
    fixed = photo.resize((120, 160))
    assert make_versions.same_size(photo, fixed)[0].shape == (160, 120, 3)


def test_the_blurred_version_covers_what_the_fix_changed_and_the_signs_it_left():
    def box(x):
        return Box(x, 0.1, x + 0.1, 0.2)

    fixed = FixOutcome(
        b"", [], [Fix("street_sign", box(0.0), "swapped"), Fix("vegetation", box(0.2), "swapped")],
        [NotFixed("community_sign", box(0.4), "too_big"), NotFixed("skyline", box(0.6), "still_found"),
         NotFixed("other", Box(0.0, 0.5, 0.4, 0.8), "part_of_the_scene")],
        after=None, before=None, rounds=1, cost_usd=0.0,
    )  # fmt: skip
    found = [
        {"kind": "street_sign", "box": [0.01, 0.11, 0.09, 0.19]},  # inside the one that was changed
        {"kind": "license_plate", "box": box(0.8).as_list()},  # seen, and still there
        {"kind": "house", "box": [0.0, 0.3, 0.9, 0.9]},  # nobody blurs a house
        {"kind": "other", "box": [0.0, 0.51, 0.41, 0.8]},  # nor a square or a field that the fix left as it is
    ]
    kinds = [c["kind"] for c in fix_photos.to_blur(found, fixed)]
    assert kinds == ["street_sign", "vegetation", "license_plate", "community_sign"]


# --- money, and what can go wrong -------------------------------------------------------


def test_the_sealed_photos_stay_closed_until_the_lock_run(tmp_path, here, capsys):
    photos = Photos(tmp_path, {"p1": taken()}, split="test")
    gemini = FakeGemini(HOUSE)
    for extra in ((), ("--dry-run",)):
        with pytest.raises(SystemExit):
            photos.fix(*extra, split="test", gemini=gemini)
        assert "--lock-run" in capsys.readouterr().err
    assert photos.fix(split="tune", gemini=gemini) == 2  # none of the others is in it
    assert gemini.bills == [] and not photos.fixed.exists()
    assert photos.fix("--lock-run", split="test", gemini=gemini) == 0
    assert sealed_hash(photos.rows) in capsys.readouterr().out


def test_it_stops_at_the_budget_and_goes_on_from_there(tmp_path, here, capsys):
    photos = Photos(tmp_path, {f"p{i}": draw(HOUSE) for i in range(4)})
    assert photos.fix("--concurrency", "1", budget="0.08") == 1
    assert "photos left" in capsys.readouterr().out
    first = {p.name for p in photos.fixed.glob("*.jpg")}
    assert 0 < len(first) < 4
    assert len(photos.make_versions()) == 4 + 2 * len(first)  # what isn't fixed yet has no version, and not "no change"
    gemini = FakeGemini(HOUSE)
    assert photos.fix(gemini=gemini) == 0
    assert f"{4 - len(first)} photos to fix ({len(first)} already done)" in capsys.readouterr().out
    gemini.bills.clear()
    assert photos.fix(gemini=gemini) == 0 and gemini.bills == []


def test_without_credits_it_gives_up_soon_and_keeps_nothing_as_fixed(tmp_path, here, capsys):
    photos = Photos(tmp_path, {f"p{i}": draw(HOUSE) for i in range(6)})
    broke = lambda request: httpx.Response(402, json={"error": {"message": "Your credits are used up."}})  # noqa: E731
    assert photos.fix("--concurrency", "1", gemini=broke) == 2
    said = capsys.readouterr()
    assert said.out.count("no answer:") == 3 and "0 of 6 photos are fixed" in said.out and "Are there credits left?" in said.err
    assert not photos.fixed.exists() or not list(photos.fixed.iterdir())
    assert photos.fix() == 0  # and now with credits


def test_a_photo_that_cannot_be_used_is_named_and_does_not_hold_up_the_rest(tmp_path, here, capsys):
    photos = Photos(tmp_path, {"ok": draw(HOUSE), "torn": make_jpeg()[:900], "gone": None, "nowhere": draw(HOUSE)})
    photos.rows[-1]["lat"] = ""
    photos.write()
    gemini = FakeGemini(HOUSE)
    assert photos.fix("--dry-run", gemini=gemini) == 1
    said = capsys.readouterr().out
    assert "torn: not a readable image" in said and "gone: no such file" in said
    assert "nowhere: no location in the manifest" in said and "1 of 4 photos can be fixed" in said
    assert gemini.bills == [] and not photos.fixed.exists()
    assert photos.fix(gemini=gemini) == 1
    assert [p.name for p in photos.fixed.glob("*.jpg")] == ["ok.jpg"]


def test_a_bug_in_one_photo_does_not_cost_us_the_others(tmp_path, here, monkeypatch, capsys):
    photos = Photos(tmp_path, {"p1": draw(HOUSE), "p2": draw(HOUSE)})
    build = fix_photos.build_fixer

    def built(*args):
        fixer = build(*args)
        run, calls = fixer.run, []

        async def once_broken(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise ZeroDivisionError("at 10.0, -140.3")
            return await run(*args, **kwargs)

        fixer.run = once_broken
        return fixer

    monkeypatch.setattr(fix_photos, "build_fixer", built)
    assert photos.fix("--concurrency", "1") == 1
    assert "no answer: error_ZeroDivisionError" in capsys.readouterr().out
    assert len(list(photos.fixed.glob("*.jpg"))) == 1 and "-140" not in photos.check.read_text()


class NoMap(QuietMap):
    async def nearby_towns(self, lat, lon, n, radius_m):
        return None, None


def test_nothing_is_paid_for_without_a_map_our_reader_or_a_key(tmp_path, here, capsys, monkeypatch):
    photos, gemini = Photos(tmp_path, {"p1": taken()}), FakeGemini(HOUSE)
    with monkeypatch.context() as m:
        m.setenv("GEMINI_API_KEY", "")
        assert photos.fix(gemini=gemini) == 2
        assert "GEMINI_API_KEY" in capsys.readouterr().err
    with monkeypatch.context() as m:
        m.setattr("byp.app.own_finders", lambda names: ())
        assert photos.fix(gemini=gemini) == 2
        assert "sign reader" in capsys.readouterr().err
    here(NoMap())
    assert photos.fix(gemini=gemini) == 2
    assert "the map doesn't answer" in capsys.readouterr().err
    assert gemini.bills == [] and not photos.fixed.exists()


def test_the_map_is_asked_before_google_and_once_for_each_question(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BYP_OVERPASS_URL", "https://map.example")
    monkeypatch.setenv("BYP_OSM_MIN_INTERVAL_S", "0")
    asked, streets = [], 12

    def overpass(request):
        ql = parse_qs(request.content.decode())["data"][0]
        asked.append(ql)
        if len(asked) == 1:
            return httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"})
        there = [{"lat": 10.0 + n / 50, "lon": -140.3, "tags": {"name": f"Name {n}"}} for n in range(12)]
        if "is_in" in ql:
            found = [{"type": "node"} | t for t in there]
        elif "make found0" in ql:
            found = [{"type": f"found{n}", "tags": {}} for n in range(2)]
        else:
            found = [{"type": "way", "tags": t["tags"], "geometry": [t]} for t in there[:streets]]
        return httpx.Response(200, json={"elements": found})

    def online(request):
        if request.url.host == "map.example":
            return overpass(request)
        assert len(asked) >= 3  # the towns twice, because the first answer was none, and the streets
        return gemini(request)

    gemini = FakeGemini(DRAWINGS["never passes"])
    photos = Photos(tmp_path, {"p1": draw(DRAWINGS["never passes"])})
    assert photos.fix(gemini=online) == 0 and gemini.bills
    assert asked[0] == asked[1] and len(asked) == 1 + len(set(asked))

    streets = 0  # in the middle of nowhere no check has an answer, so there is nothing to pay for
    gemini.bills.clear()
    photos.rows[0] |= {"photo_id": "p2", "lat": "11.0"}
    photos.write()
    assert photos.fix(gemini=online) == 1 and not gemini.bills
    assert "no answer: no_streets_on_the_map" in capsys.readouterr().out


def test_a_budget_and_places_for_the_results_are_needed(tmp_path, capsys):
    photos = Photos(tmp_path, {"p1": taken()})
    with pytest.raises(SystemExit):
        fix_photos.main(["--manifest", str(tmp_path / "splits.csv"), "--split", "tune", "-o", str(photos.fixed)])
    assert "--budget-usd" in capsys.readouterr().err


def test_screen_and_public_draw_union_then_resume_without_duplicate_fixes(tmp_path, here, capsys):
    from eval.screen import spot_draw
    from .test_eval_numbers import _row

    photos = Photos(tmp_path, {p: draw(HOUSE) for p in ("a", "b", "c", "private", "dox-test")}, split="test")

    def run(*flags, **kwargs):
        return photos.fix("--lock-run", *flags, split="test", **kwargs)

    by_id = {r["photo_id"]: r for r in photos.rows}
    for p, row in by_id.items():
        row.update(source="doxbench" if p == "dox-test" else "ours", place_type="home" if p == "private" else "public")
    with (tmp_path / "splits.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, photos.rows[0])
        w.writeheader()
        w.writerows(photos.rows)
    draw_ids = spot_draw(by_id, 2)
    selected = {"dox-test", min(draw_ids)}
    src = tmp_path / "screen.jsonl"
    src.write_text("".join(json.dumps(_row(p, "original", p in selected)) + "\n" for p in by_id))
    gemini = FakeGemini(HOUSE)
    args = ["--placed-by", str(src), "--spot-photos", "2"]
    assert run(*args, "--dry-run", gemini=gemini) == 0 and not gemini.bills
    text = capsys.readouterr().out
    assert "2 screen hits, 2 in the spot draw, 1 in both. 3 distinct photos" in text
    assert "fixes $0.36, fresh attempts $0.26. Total $0.62" in text
    assert run("--placed-by", str(src), gemini=gemini) == 0
    assert {p.stem for p in photos.fixed.glob("*.jpg")} == selected
    assert run(*args, gemini=gemini) == 0
    assert {p.stem for p in photos.fixed.glob("*.jpg")} == selected | draw_ids
    assert len(photos.check.read_text().splitlines()) == 3
    gemini.bills.clear()
    assert run("--spot-photos", "2", gemini=gemini) == 0 and not gemini.bills
    assert run(*args, gemini=gemini) == 0 and not gemini.bills
    assert run("--spot-photos", "3", budget="0.01", gemini=gemini) == 1 and not gemini.bills
    with pytest.raises(SystemExit):
        run("--spot-photos", "4", gemini=gemini)
    assert not gemini.bills


def test_screen_fix_no_hits_and_a_lost_fix_are_not_bought_again(tmp_path, here):
    from .test_eval_numbers import _row

    photos = Photos(tmp_path, {"p": draw(HOUSE)})
    src = tmp_path / "screen.jsonl"
    src.write_text(json.dumps(_row("p", "original", False)) + "\n")
    args = ["--placed-by", str(src)]
    gemini = FakeGemini(HOUSE)
    assert photos.fix(*args, gemini=gemini) == 0 and not gemini.bills
    assert not photos.check.exists()
    src.write_text(json.dumps(_row("p", "original", True)) + "\n")
    assert photos.fix(*args, gemini=lambda r: httpx.Response(402, json={})) == 1
    assert photos.fix(*args, gemini=gemini) == 1 and not gemini.bills
    assert len(photos.check.read_text().splitlines()) == 1


def test_lost_fix_receipts_block_repurchase(tmp_path, here):
    from .test_eval_numbers import _row

    photos = Photos(tmp_path, {"p": draw(HOUSE)})
    src = tmp_path / "screen.jsonl"
    src.write_text(json.dumps(_row("p", "original", True)) + "\n")
    gemini = FakeGemini(HOUSE)
    args = ["--placed-by", str(src)]
    photos.fixed.mkdir()
    marker = photos.fixed / "p.fixing"
    marker.touch()
    with pytest.raises(SystemExit, match="interrupted"):
        photos.fix(*args, gemini=gemini)
    assert not gemini.bills
    marker.unlink()
    assert photos.fix(*args, gemini=gemini) == 0
    assert not marker.exists()
    gemini.bills.clear()
    record = json.loads(photos.check.read_text())
    photos.check.unlink()
    with pytest.raises(SystemExit, match="matching check ledger"):
        photos.fix(*args, gemini=gemini)
    photos.check.write_text(json.dumps(record | {"photo_id": "different-split"}) + "\n")
    with pytest.raises(SystemExit, match="per split"):
        photos.fix(*args, gemini=gemini)
    assert not gemini.bills


# --- Normal, then Strong ----------------------------------------------------------------


def test_what_fails_at_normal_gets_one_more_fix_at_strong(tmp_path, here, capsys):
    palms = DRAWINGS["house with palms"]  # Normal keeps large trees, and they give this one away
    photos = Photos(tmp_path, {"palms": draw(palms)})
    alone = FakeGemini(palms)
    photos.fix(gemini=alone)
    normal = load_checked(photos.check)["palms", "fix"]
    assert not normal["passed"] and "earlier" not in normal
    for used in (photos.check, photos.fixed / "palms.jpg", photos.fixed / "boxes.json"):
        used.unlink()

    both = FakeGemini(palms)
    assert photos.fix("--then", "strong", gemini=both) == 0
    row = load_checked(photos.check)["palms", "fix"]
    assert row["passed"] and row["level"] == "strong" and "passed at strong" in capsys.readouterr().out
    # Normal has painted its signs only where it was the last word: here they'd have been thrown away.
    assert row["earlier"] == [{"level": "normal", "band": "town", "reasons": row["earlier"][0]["reasons"], "stopped": "view_tells"}]
    assert "searchable_town" in row["earlier"][0]["reasons"] and normal["fixes"]
    strong = FakeGemini(palms)
    photos.check.unlink()
    photos.fix("--level", "strong", gemini=strong)
    pictures = [sum(what == "image edit" for what, _ in gemini.bills) for gemini in (alone, strong, both)]
    assert pictures[0] and pictures[1] == pictures[2]
    assert row["cost_usd"] == pytest.approx(sum(usd for _, usd in both.bills), abs=1e-4) and row["cost_usd"] > normal["cost_usd"]
    kinds = {b["kind"] for b in json.loads((photos.fixed / "boxes.json").read_text())["palms"]}
    assert "vegetation" in kinds  # the blurred version covers what the last fix changed


def test_a_photo_that_passes_at_normal_stays_there_and_one_that_never_passes_is_kept(tmp_path, here):
    for name, level, passed in (("one house number", "normal", True), ("never passes", "strong", False)):
        photos = Photos(tmp_path, {"p": draw(DRAWINGS[name])})
        photos.fix("--then", "strong", gemini=FakeGemini(DRAWINGS[name]))
        row = load_checked(photos.check)["p", "fix"]
        assert (row["level"], row["passed"], "earlier" in row) == (level, passed, level == "strong")
        assert (photos.fixed / "p.jpg").exists()
        photos.check.unlink()


@pytest.mark.parametrize("gives_up", [False, True])
def test_when_strong_gets_no_answer_the_photo_from_normal_counts(tmp_path, here, monkeypatch, gives_up):
    if not gives_up:
        monkeypatch.setenv("BYP_VIEW_TELLS_CUTOFF", "0")
    palms = DRAWINGS["house with palms"]
    photos = Photos(tmp_path, {"p": draw(palms)})
    build = fix_photos.build_fixer

    def built(*args):
        fixer = build(*args)
        run = fixer.run

        async def not_at_strong(*args, level, **kwargs):
            if level == "strong":
                raise TimeoutError
            return await run(*args, level=level, **kwargs)

        fixer.run = not_at_strong
        return fixer

    monkeypatch.setattr(fix_photos, "build_fixer", built)
    photos.fix("--then", "strong", gemini=FakeGemini(palms))
    row = load_checked(photos.check)["p", "fix"]
    if gives_up:  # as it came, which is no fix. The photo is still to be done.
        assert (row["band"], row["reasons"]) == ("unknown", ["error_TimeoutError"]) and not (photos.fixed / "p.jpg").exists()
    else:
        assert row["level"] == "normal" and row["band"] == "town" and (photos.fixed / "p.jpg").exists()


# --- the stop ---------------------------------------------------------------------------


def test_the_stop_holds_and_a_photo_it_cut_off_starts_again(tmp_path, here, capsys):
    photos = Photos(tmp_path, {f"p{i}": draw(HOUSE) for i in range(4)})
    meter = tmp_path / "google.sqlite"
    stop = ["--meter", str(meter), "--concurrency", "1", "--limit-usd"]
    gemini = FakeGemini(HOUSE)
    assert photos.fix(*stop, "0.36", gemini=gemini) == 2
    said = capsys.readouterr()
    paid = sum(usd for _, usd in gemini.bills)
    assert "the limit is reached" in said.err and f"on the meter: ${paid:.2f} of $0.36" in said.out and paid < 0.36
    rows = load_checked(photos.check)
    done = len(rows)
    assert 0 < done < 4 and all(r["passed"] for r in rows.values())  # none that the stop has cut off
    assert not list(photos.fixed.glob("*.fixing"))
    assert photos.fix(*stop, "5", gemini=gemini) == 0
    assert f"{4 - done} photos to fix ({done} already done)" in capsys.readouterr().out
    assert sum(usd for _, usd in gemini.bills) < 0.6


def test_no_photo_is_lost_when_the_credits_run_out(tmp_path, here, capsys):
    photos = _screened(tmp_path, {f"p{i}": True for i in range(3)})
    args = ["--placed-by", str(tmp_path / "screen.jsonl"), "--meter", str(tmp_path / "google.sqlite"), "--limit-usd", "5"]
    google = FakeGemini(HOUSE)

    def broke_soon(request):
        return google(request) if len(google.bills) < 8 else httpx.Response(402, json={"error": {}})

    assert photos.fix(*args, "--concurrency", "1", gemini=broke_soon) == 2
    assert "no credits left" in capsys.readouterr().err
    first = load_checked(photos.check)
    assert 0 < len(first) < 3 and all(r["passed"] for r in first.values()) and not list(photos.fixed.glob("*.fixing"))
    assert photos.fix(*args, gemini=google) == 0  # topped up
    assert len(load_checked(photos.check)) == 3


def test_an_interrupted_fix_starts_again_when_a_meter_has_counted_it(tmp_path, here):
    photos = _screened(tmp_path, {"p0": True, "p1": True})
    args = ["--placed-by", str(tmp_path / "screen.jsonl"), "--meter", str(tmp_path / "google.sqlite"), "--limit-usd", "5"]
    assert photos.fix(*args) == 0
    lines = photos.check.read_text().splitlines()
    photos.check.write_text(lines[0] + "\n")  # stopped before the second one's line was written
    lost = json.loads(lines[1])["photo_id"]
    (photos.fixed / f"{lost}.fixing").touch()
    gemini = FakeGemini(HOUSE)
    assert photos.fix(*args, gemini=gemini) == 0 and gemini.bills
    assert load_checked(photos.check).keys() == {("p0", "fix"), ("p1", "fix")}


def test_only_the_first_ones_of_the_lot_are_fixed(tmp_path, here, capsys):
    photos = _screened(tmp_path, {f"p{i}": i != 2 for i in range(6)})
    args = ["--placed-by", str(tmp_path / "screen.jsonl"), "--first"]
    assert photos.fix(*args, "2") == 0
    two = {p for p, _ in load_checked(photos.check)}
    assert photos.fix(*args, "4") == 0  # more only adds to them
    four = {p for p, _ in load_checked(photos.check)}
    assert len(two) == 2 and len(four) == 4 and two < four and "p2" not in four
    assert two == set(fix_photos.in_lot({"p0", "p1", "p3", "p4", "p5"})[:2])


def _screened(tmp_path, placed: dict[str, bool]) -> Photos:
    """Photos that an AI has had one guess at, and whether it placed them."""
    photos = Photos(tmp_path, {p: draw(HOUSE) for p in placed})
    rows = [
        {"photo_id": p, "version": "original", "attacker": "fake", "run": 0, "status": "ok", "n_guesses": 3, "cost_usd": 0,
         "closest_m": 100.0 if hit else 90000.0, "hit_town": hit, "stage": "screen", "split": "tune"}
        for p, hit in placed.items()
    ]  # fmt: skip
    (tmp_path / "screen.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return photos
