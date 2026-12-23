"""The two-stage protocol with drawings, local fakes and a mock batch service only."""

import csv
import json
import os
from collections import Counter

import httpx2
import pytest

from byp.config import TOWN_RADIUS_M
from eval import batches, fix_photos, make_versions, report, run_attack, run_check, screen
from eval.ledger import Book
from eval.make_splits import assign, sealed_hash

from .test_eval_numbers import BLUE, RED, _files, _row
from .test_half_price import FOUND_IT, Anthropic, CutOff, number


def write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return str(path)


def test_new_original_and_independent_attempts_even_for_identical_files(tmp_path, capsys, monkeypatch):
    files = _files(tmp_path, {"a": RED, "b": BLUE}, versions=screen.TRIO, split="tune")
    src, fresh = tmp_path / "screen.jsonl", tmp_path / "fresh.jsonl"
    common = files + ["--attackers", "fake", "--split", "tune"]
    with open(files[3], newline="") as f:
        rows = list(csv.DictReader(f))
    # The app found nothing it could change. Even when paths match, all three draws must be fresh.
    for r in rows:
        r["path"] = str(tmp_path / f"{r['photo_id']}-original.jpg")
    with open(files[3], "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    assert run_attack.main([*common, "--screen", "-o", str(src)]) == 0
    first = src.read_bytes()
    assert [r["version"] for r in screen.attempts(src)] == ["original"] * 2
    assert screen.read(src, {"a", "b"}, "tune").selected == {"a"}
    # A second independent answer differs from the one that qualified the photo.
    calls = []
    attack = run_attack.FakeAttacker.attack

    async def missed_again(self, image_jpeg, *, ocr_texts):
        calls.append(image_jpeg)
        return await attack(self, run_attack.prepare(str(tmp_path / "b-original.jpg")), ocr_texts=ocr_texts)

    monkeypatch.setattr(run_attack.FakeAttacker, "attack", missed_again)
    args = [*common, "--placed-by", str(src), "-o", str(fresh)]
    assert run_attack.main(args) == 0
    done = screen.attempts(fresh)
    assert len(done) == 3 and {r["version"] for r in done} == set(screen.TRIO)
    assert all(r["photo_id"] == "a" and not r["hit_town"] and r["stage"] == "fresh"
               and r["n_guesses"] == 3 and "same_as" not in r for r in done)
    assert all(not {"lat", "lon", "clues", "guesses", "path", "text"}.intersection(r) for r in done)
    assert run_attack.main(args) == 0
    assert len(calls) == 3 and len(set(calls)) == 1
    assert screen.attempts(fresh) == done and src.read_bytes() == first
    with pytest.raises(SystemExit, match="--placed-by"):
        report.main([str(fresh)])
    with pytest.raises(SystemExit, match="--placed-by"):
        report.main([str(src)])
    capsys.readouterr()
    assert report.main([str(fresh), "--placed-by", str(src), "--split", "tune", *files]) == 0
    said = capsys.readouterr().out
    assert "Selected: 1 of 2" in said and "Complete fresh trios: 1 of 1" in said and "| original | 0/1" in said
    assert "GO" not in said and "fake" not in said


def test_batch_online_shape_only_last_guess_near_and_errors_never_retried(tmp_path, monkeypatch, capsys):
    far = {"lat": 24.0, "lon": -140.3}
    near = FOUND_IT["guesses"][0]

    class Pretend(Anthropic):
        def _answer(self, request):
            assert len(request["params"]["messages"][0]["content"]) == 2
            reply = super()._answer(request)
            message = reply["result"]["message"]
            i = number(request)
            if len(self.sizes) == 1:
                guesses = [[far, far, near], [far] * 3, [near], [near] * 4,
                           [near] * 3, [near] * 3, [near] * 3, [far, {"lat": True, "lon": 4}, near]][i]
                if i == 4:
                    message["stop_reason"] = "max_tokens"
                if i == 5:
                    message["stop_reason"] = "refusal"
            else:
                guesses = [far] * 3 if i != 4 else []
            message["content"][0]["text"] = json.dumps(FOUND_IT | {"guesses": guesses})
            return reply

    server = Pretend(done_after=0)
    monkeypatch.setattr(batches, "POLL_S", 0)
    monkeypatch.setattr(run_attack, "make_attacker", lambda *a, **kw: server.attacker())
    common = _files(tmp_path, {f"p{i}": RED for i in range(8)}, versions=screen.TRIO, split="tune")
    src, fresh = tmp_path / "s.jsonl", tmp_path / "r.jsonl"
    common += ["--split", "tune", "--budget-usd", "5"]
    for _ in range(2):
        run_attack.main([*common, "--screen", "-o", str(src)])
        run_attack.main([*common, "--placed-by", str(src), "-o", str(fresh)])
    assert server.sizes == [8, 6] and len(server.deleted) == 2
    assert Counter(r["status"] for r in screen.attempts(src)) == {"ok": 3, "refused": 1, "error": 4}
    capsys.readouterr()
    assert report.main([str(fresh), "--placed-by", str(src), "--split", "tune", *common[:2]]) == 0
    text = capsys.readouterr().out
    assert "3 valid, 5 inconclusive" in text and "Selected: 2 of 8" in text
    assert "Complete fresh trios: 1 of 2. Incomplete: 1" in text
    assert all(f"| {v} | 0/1 " in text for v in screen.TRIO)
    assert "total $0.62" in text


@pytest.mark.parametrize("changes", [
    {"attacker": ""}, {"version": "fix"}, {"run": 1}, {"run": False}, {"same_as": "fix"},
    {"n_guesses": 2}, {"status": "refused"}, {"status": "error"}, {"status": "blocked"}, {"status": "unknown"},
    {"closest_m": -1}, {"closest_m": None}, {"closest_m": float("nan")}, {"closest_m": True}, {"hit_town": 1},
    {"hit_town": "false"}, {"hit_town": False}, {"photo_id": "foreign"}, {"cost_usd": -1}, {"stage": "fresh"},
])
def test_reject_bad_screen_rows(tmp_path, changes):
    src = tmp_path / "s.jsonl"
    write(src, [_row("a", "original", True) | changes])
    with pytest.raises(SystemExit):
        screen.read(src, {"a"}, "tune")


def test_three_miles_is_inclusive_and_the_original_exact_flag_survives_rounding(tmp_path):
    src = tmp_path / "s.jsonl"
    rows = [_row(p, "original", False) | {"closest_m": d, "hit_town": hit}
            for p, d, hit in [("a", TOWN_RADIUS_M, True), ("b", round(TOWN_RADIUS_M, 1), False),
                              ("c", round(TOWN_RADIUS_M, 1), True), ("d", TOWN_RADIUS_M + .01, False)]]
    rows += [_row(status, "original", False, status=status) for status in ("error", "refused", "blocked", "unknown")]
    write(src, rows)
    assert screen.read(src, {r["photo_id"] for r in rows}, "tune").selected == {"a", "c"}


def test_mixing_incomplete_ambiguous_or_broken_screens_is_rejected(tmp_path):
    src = tmp_path / "s.jsonl"
    a, b = [_row(p, "original", True) for p in ("a", "b")]
    for rows in ([a], [a, a], [a, b, a], [a, b | {"attacker": "other"}], [a, b | {"stage": "fresh"}]):
        write(src, rows)
        with pytest.raises(SystemExit):
            screen.read(src, {"a", "b"}, "tune")
    src.write_text("private-invalid-line")
    with pytest.raises(SystemExit) as error:
        screen.read(src, {"a"}, "tune")
    assert "private" not in str(error.value)


@pytest.mark.parametrize("flags", [
    ["--screen", "--placed-by", "x"], ["--screen", "--runs", "3"], ["--screen", "--leak"],
    ["--screen", "--full-price"], ["--screen", "--attackers", "opus,flash"], ["--screen", "--only-versions", "blur"],
    ["--screen"], ["--screen", "--budget-usd", "inf"], ["--screen", "--budget-usd", "-1"],
    ["--placed-by", "x", "--only-versions", "fix"], ["--placed-by", "x", "--budget-usd", "nan"],
])
def test_paid_protocol_checked_before_opening_files(flags):
    with pytest.raises(SystemExit):
        run_attack.main(["--manifest", "missing", "--split", "tune", "--versions", "missing", "-o", "x", *flags])


def test_sealed_commands_rejected_before_opening_files():
    for command in (["--screen"], ["--placed-by", "x"]):
        with pytest.raises(SystemExit):
            run_attack.main(["--manifest", "missing", "--split", "test", "--versions", "missing",
                             "-o", "x", "--attackers", "fake", *command])
    with pytest.raises(SystemExit):
        run_check.main(["--manifest", "missing", "--versions", "missing", "--split", "test", "-o", "x"])
    with pytest.raises(SystemExit):
        make_versions.main(["missing", "--split", "test", "-o", "x"])
    with pytest.raises(SystemExit):
        fix_photos.main(["--manifest", "missing", "--split", "test", "--placed-by", "x", "--dry-run"])
    with pytest.raises(SystemExit):
        report.main(["missing", "--split", "test", "--manifest", "missing", "--placed-by", "x"])


def test_no_reuse_through_alias_relabeling_or_state_file(tmp_path):
    files = _files(tmp_path, {"p": RED}, versions=screen.TRIO, split="tune")
    src, other = tmp_path / "s.jsonl", tmp_path / "other.jsonl"
    args = files + ["--split", "tune", "--attackers", "fake"]
    run_attack.main([*args, "--screen", "-o", str(src)])
    saved = src.read_bytes()
    alias = tmp_path / "alias.jsonl"
    (alias.hardlink_to if os.name == "nt" else alias.symlink_to)(src)  # Windows lets only some people make the other
    for out in (src, alias, src.with_suffix(".log"), Book.beside(src).file):
        with pytest.raises(SystemExit):
            run_attack.main([*args, "--placed-by", str(src), "-o", str(out)])
    other.write_bytes(saved)
    with pytest.raises(SystemExit):
        run_attack.main([*args, "--placed-by", str(src), "-o", str(other)])
    with pytest.raises(SystemExit):
        run_attack.main([*args, "-o", str(src)])
    with pytest.raises(SystemExit):
        report.main([str(src), "--placed-by", str(src), "--split", "tune", *files])
    assert src.read_bytes() == saved


def test_zero_hits_and_missing_versions_do_not_call_a_model(tmp_path, monkeypatch, capsys):
    files = _files(tmp_path, {"a": BLUE}, split="tune")
    src = tmp_path / "s.jsonl"
    monkeypatch.setattr(run_attack, "make_attacker", lambda *a, **k: pytest.fail("should not call a model"))
    for hit in (False, True):
        fresh = tmp_path / f"r-{hit}.jsonl"
        write(src, [_row("a", "original", hit)])
        assert run_attack.main([*files, "--split", "tune", "--placed-by", str(src), "--budget-usd", "5", "-o", str(fresh)]) == 0
        assert not fresh.read_bytes()
        assert report.main([str(fresh), "--placed-by", str(src), "--split", "tune", *files]) == 0
        text = capsys.readouterr().out
        assert "No complete fresh trios" in text and "**GO**" not in text


def test_lost_batch_receipt_prevents_automatic_resend(tmp_path, monkeypatch):
    class Lost(Anthropic):
        def __call__(self, req):
            super().__call__(req)
            raise httpx2.ReadError("offline")

    server = Lost()
    monkeypatch.setattr(run_attack, "make_attacker", lambda *a, **kw: server.attacker())
    src = tmp_path / "s.jsonl"
    args = _files(tmp_path, {"a": RED}, split="tune") + ["--split", "tune", "--screen", "--budget-usd", "1", "-o", str(src)]
    run_attack.main(args)
    with pytest.raises(SystemExit, match="upload"):
        run_attack.main(args)
    assert server.sizes == [1]


def screening(tmp_path, monkeypatch, server):
    """The command for round one with a pretend batch service, and its results file."""
    monkeypatch.setattr(batches, "POLL_S", 0)
    monkeypatch.setattr(run_attack, "make_attacker", lambda *a, **kw: server.attacker())
    src = tmp_path / "s.jsonl"
    files = _files(tmp_path, {"a": RED, "b": BLUE}, split="tune")
    return [*files, "--split", "tune", "--screen", "--budget-usd", "1", "-o", str(src)], src


def test_a_screen_that_was_cut_off_finds_its_batch_and_asks_no_photo_twice(tmp_path, monkeypatch):
    server = CutOff(arrives=True, done_after=0)
    args, src = screening(tmp_path, monkeypatch, server)
    assert run_attack.main(args) == 130 and not src.read_text()
    assert run_attack.main(args) == 0
    assert server.sizes == [2] and [r["status"] for r in screen.attempts(src)] == ["ok"] * 2
    assert run_attack.main(args) == 0 and server.sizes == [2]


def test_an_upload_that_is_nowhere_is_a_persons_decision(tmp_path, monkeypatch, capsys):
    server = CutOff(arrives=False, done_after=0)
    args, src = screening(tmp_path, monkeypatch, server)
    assert run_attack.main(args) == 130
    for _ in range(2):
        with pytest.raises(SystemExit, match="upload"):
            run_attack.main(args)
    book = Book.beside(src).file
    (upload,) = json.loads(book.read_text())
    assert f"take {upload} out of {book}" in capsys.readouterr().out and not server.sizes
    book.write_text("{}")
    assert run_attack.main(args) == 0 and server.sizes == [2]


def test_the_marker_that_an_older_run_left_still_stops_everything(tmp_path, monkeypatch):
    server = Anthropic(done_after=0)
    args, src = screening(tmp_path, monkeypatch, server)
    Book.beside(src).file.with_suffix(".sending").touch()
    with pytest.raises(SystemExit, match="upload"):
        run_attack.main(args)
    assert not server.sizes


def test_spot_draw_is_global_nested_and_independent_of_placements():
    team = [{"photo_id": f"{who}{n}", "photographer": who, "source": "ours", "place_type": "public"}
            for who in ("a", "b") for n in range(20)]
    locked = [{"photo_id": f"dox-{n}", "source": "doxbench", "place_type": "public"} for n in range(80)]
    rows = assign(team + locked, seed=20261220)
    assert Counter(r["split"] for r in rows) == {"tune": 20, "test": 100}
    original = sealed_hash(rows)
    by_id = {r["photo_id"]: r for r in reversed(rows)}
    chosen = screen.spot_draw(by_id, 24)
    assert len(chosen) == 24 and all(by_id[p]["source"] == "ours" for p in chosen)
    assert chosen < screen.spot_draw(dict(reversed(list(by_id.items()))), 34)
    assert original == sealed_hash(rows)
    with pytest.raises(SystemExit):
        screen.spot_draw(by_id, 41)


def test_fresh_report_rejects_outsiders_within_the_same_manifest_and_edited_screen(tmp_path):
    files = _files(tmp_path, {"a": RED, "b": BLUE}, versions=screen.TRIO, split="tune")
    src, fresh = tmp_path / "s.jsonl", tmp_path / "r.jsonl"
    common = [*files, "--attackers", "fake", "--split", "tune"]
    run_attack.main([*common, "--screen", "-o", str(src)])
    run_attack.main([*common, "--placed-by", str(src), "-o", str(fresh)])
    args = [str(fresh), "--placed-by", str(src), "--split", "tune", *files]
    rows = screen.attempts(fresh)
    write(fresh, rows + [rows[0] | {"photo_id": "b"}])
    with pytest.raises(SystemExit):
        report.main(args)
    write(fresh, rows)
    write(src, [r | {"cost_usd": 0.5} for r in screen.attempts(src)])
    with pytest.raises(SystemExit):
        report.main(args)
    with pytest.raises(SystemExit):
        run_attack.main([*common, "--placed-by", str(src), "-o", str(fresh)])


def two_rounds(tmp_path, placed=25, fixed=12):
    """40 photos as they are after both rounds, when the money ended before the last fix: the report's arguments."""
    ids = [f"p{i:02}" for i in range(40)]
    (tmp_path / "m.csv").write_text("photo_id,split,source\n" + "".join(f"{p},tune,ours\n" for p in ids))
    made = [(p, "original", 0) for p in ids] + [(p, v, 0 if p == "p00" else 0.04) for p in ids[:fixed] for v in ("blur", "fix")]
    (tmp_path / "v.csv").write_text("photo_id,version,path,pixels_changed\n" + "".join(f"{p},{v},x,{n}\n" for p, v, n in made))
    src, fresh = tmp_path / "s.jsonl", tmp_path / "r.jsonl"
    write(src, [_row(p, "original", i < placed) for i, p in enumerate(ids)])
    tags = screen.read(src, set(ids), "tune").tags | {"n_guesses": 3}
    rows = [_row(p, v, v == "original") | tags for p in ids[:fixed] for v in screen.TRIO]
    rows[-1] = _row(ids[fixed - 1], "fix", False, status="refused") | tags | {"n_guesses": 0}
    write(fresh, rows)
    return [str(fresh), "--placed-by", str(src), "--manifest", str(tmp_path / "m.csv"), "--split", "tune"]


def test_placed_photos_that_stay_out_of_the_comparison_are_counted_in_words(tmp_path, capsys):
    args = two_rounds(tmp_path)
    assert report.main([*args, "--versions", str(tmp_path / "v.csv")]) == 0
    said = capsys.readouterr().out
    assert "Selected: 25 of 40 originals. Complete fresh trios: 11 of 25. Incomplete: 14." in said
    assert "Of the 25 placed photos, 13 got no fixed copy. For 1 more, a valid answer about one of the three pictures is missing." in said
    assert "The comparison leaves them out and is about the other 11." in said
    assert "The fix changed nothing in 1 of these photos." in said
    assert report.main(args) == 0  # without the list of versions nobody can say which it was
    assert "Of the 25 placed photos, 14 have no fixed copy, or no valid answer about one of the three pictures." in capsys.readouterr().out


def test_budget_includes_earlier_batches_even_after_restart(tmp_path, monkeypatch):
    server = Anthropic(tokens=(2000, 10000), done_after=0)
    monkeypatch.setattr(run_attack, "make_attacker", lambda *a, **kw: server.attacker())
    files = _files(tmp_path, {f"p{i}": RED for i in range(10)}, split="tune")
    src = tmp_path / "s.jsonl"
    args = files + ["--split", "tune", "--screen", "-o", str(src), "--budget-usd"]
    assert run_attack.main([*args, "0.23"]) == 1
    assert sum(r["cost_usd"] for r in screen.attempts(src)) == pytest.approx(0.208)
    assert run_attack.main([*args, "0.23"]) == 1
    assert server.sizes == [2]
    assert run_attack.main([*args, "5"]) == 0
    assert server.sizes == [2, 8]
    assert len({r["photo_id"] for r in screen.attempts(src)}) == 10
    src.unlink()
    with pytest.raises(SystemExit, match="missing results"):
        run_attack.main([*args, "5"])
    assert server.sizes == [2, 8]


def test_a_mislabelled_locked_source_cannot_be_read_as_tuning_data(tmp_path):
    files = _files(tmp_path, {"p": BLUE}, split="tune")
    with open(files[1], "w") as f:
        f.write("photo_id,split,source\np,tune,doxbench\n")
    with pytest.raises(SystemExit, match="locked sources"):
        make_versions.main([files[1], "--split", "tune", "-o", str(tmp_path / "versions")])
    with pytest.raises(SystemExit, match="locked sources"):
        run_attack.main([*files, "--split", "tune", "--attackers", "fake", "--screen", "-o", str(tmp_path / "s")])
    with pytest.raises(SystemExit, match="locked sources"):
        fix_photos.main([*files[:2], "--split", "tune", "--dry-run"])


@pytest.mark.parametrize("split", [None, "", "TEST "])
def test_a_list_that_cannot_say_what_is_sealed_opens_nothing(tmp_path, monkeypatch, split):
    """Our own photos are in manifest.csv before make_splits has said which of them are sealed."""
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    files = _files(tmp_path, {"p": BLUE})
    row = {"photo_id": "p", "path": str(tmp_path / "p-original.jpg"), "lat": "10.0", "lon": "-140.3", "source": "ours"}
    row |= {} if split is None else {"split": split}
    with open(files[1], "w", newline="") as f:
        csv.DictWriter(f, row).writerows([dict(zip(row, row)), row])
    out = tmp_path / "out"
    for command, args in (
        (make_versions, [files[1], "-o", str(out)]),
        (run_attack, [*files, "--attackers", "fake", "-o", str(out / "r.jsonl")]),
        (run_check, [*files, "-o", str(out / "c.jsonl")]),
    ):
        with pytest.raises(SystemExit, match="sealed"):
            command.main(args)
    assert not out.exists()
