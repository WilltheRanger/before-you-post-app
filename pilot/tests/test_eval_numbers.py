"""The benchmark's numbers: money stops when it should, and both sides of a comparison get the same chances."""

import argparse
import asyncio
import csv
import io
import itertools
import json
import struct

import numpy as np
import pytest
from PIL import Image, ImageCms

from byp.images import decode_safely, encode_jpeg
from byp.providers.base import AttackResult, Guess, Status
from eval import make_splits, report, run_attack, run_check
from eval.make_versions import load_rgb
from eval.metrics import pixels_changed

from .conftest import make_jpeg


def _files(tmp_path, photos, versions=("original",), split="tune"):
    with (tmp_path / "m.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["photo_id", "lat", "lon", "split"])
        w.writerows([p, "10.0", "-140.31", split] for p in photos)
    with (tmp_path / "v.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["photo_id", "version", "path"])
        for p, color in photos.items():
            for v in versions:
                path = tmp_path / f"{p}-{v}.jpg"
                path.write_bytes(make_jpeg(color, seed=sum(map(ord, p))))
                w.writerow([p, v, str(path)])
    return ["--manifest", str(tmp_path / "m.csv"), "--versions", str(tmp_path / "v.csv")]


BLUE, RED = (30, 30, 220), (220, 30, 30)


class Pricey:
    """An attacker that costs a dollar a go and remembers what it was shown."""

    name = "pricey"

    def __init__(self):
        self.sizes = []

    async def attack(self, image_jpeg, *, ocr_texts):
        self.sizes.append(Image.open(io.BytesIO(image_jpeg)).size)
        await asyncio.sleep(0)
        return AttackResult(Status.OK, guesses=[Guess(1.0, 1.0)] * 3, cost_usd=1.0)


def test_the_budget_stops_the_run(tmp_path, monkeypatch, capsys):
    attacker = Pricey()
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: attacker)
    args = _files(tmp_path, {f"p{i}": BLUE for i in range(10)})
    args += ["--attackers", "x", "--runs", "4", "--concurrency", "2", "--budget-usd", "3", "-o", str(tmp_path / "r.jsonl")]
    run_attack.main(args)
    # The three that fit, and at most one more that was already on its way.
    assert 3 <= len(attacker.sizes) <= 4
    said = capsys.readouterr().out
    assert f"{40 - len(attacker.sizes)} attempts left" in said
    before = len(attacker.sizes)
    run_attack.main(args)  # goes on where it stopped
    assert before < len(attacker.sizes) <= 2 * before + 1


def test_no_budget_runs_everything(tmp_path, monkeypatch):
    attacker = Pricey()
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: attacker)
    run_attack.main(_files(tmp_path, {"p0": BLUE, "p1": BLUE}) + ["--runs", "2", "-o", str(tmp_path / "r.jsonl")])
    assert len(attacker.sizes) == 4


def test_an_answer_never_lands_on_half_a_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: Pricey())
    out = tmp_path / "r.jsonl"
    args = _files(tmp_path, {"p": BLUE, "q": RED}) + ["--attackers", "pricey", "--runs", "1", "-o", str(out)]
    assert run_attack.main(args) == 0 and "2 attempts to run" in capsys.readouterr().out
    whole = out.read_bytes()
    out.write_bytes(whole[:-60])  # a run that was cut off while it wrote its last line
    assert run_attack.main(args) == 0 and "1 attempts to run (1 already done)" in capsys.readouterr().out
    assert run_attack.main(args) == 0 and "0 attempts to run (2 already done)" in capsys.readouterr().out

    out.write_bytes(whole.rstrip())  # an editor that leaves no line end is no reason to ask again
    assert run_attack.main(args) == 0 and "0 attempts to run (2 already done)" in capsys.readouterr().out


def test_a_line_that_is_cut_off_is_named_and_not_shown(tmp_path):
    row = {"photo_id": "p-secret", "version": "original", "attacker": "a", "run": 0, "status": "ok", "closest_m": 9.0,
           "hit_block": True, "hit_1km": True, "hit_town": True}
    good, cut = tmp_path / "good.jsonl", tmp_path / "cut.jsonl"
    good.write_text(json.dumps(row) + "\n")
    cut.write_text(json.dumps(row) + "\n\n" + json.dumps(row)[:-60])
    assert report.main([str(good)]) == 0
    for args in ([str(cut)], [str(good), "--check", str(cut)]):
        with pytest.raises(SystemExit) as stop:
            report.main(args)
        assert f"line 3 of {cut}" in str(stop.value) and "secret" not in str(stop.value)


def test_an_attacker_can_be_given_a_sharper_copy(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(run_attack, "make_attacker", lambda spec, **_: seen.setdefault(spec, Pricey()))
    args = _files(tmp_path, {"p0": BLUE})
    Image.new("RGB", (3000, 2000), BLUE).save(tmp_path / "p0-original.jpg")
    out = tmp_path / "r.jsonl"
    run_attack.main(args + ["--attackers", "opus,opus@2048", "--runs", "1", "-o", str(out)])
    assert seen["opus"].sizes == [(1080, 720)] and seen["opus@2048"].sizes == [(2048, 1365)]
    assert {json.loads(line)["attacker"] for line in out.read_text().splitlines()} == {"opus", "opus@2048"}


def test_the_size_is_not_part_of_the_model_name():
    assert run_attack.split_size("gemini:gemini-3.1-pro@2048") == ("gemini:gemini-3.1-pro", 2048)
    assert run_attack.split_size("flash") == ("flash", 1080)
    assert run_attack.make_attacker("fake@2048").name == run_attack.make_attacker("fake").name


def test_opening_the_test_split_requires_both_flags(tmp_path):
    files = _files(tmp_path, {"p0": BLUE}, split="test")

    def ask(split, lock_run=False):
        return run_attack.load_versions(
            argparse.Namespace(manifest=files[1], versions=files[3], only_versions=None, split=split, lock_run=lock_run)
        )

    for split, lock in ((None, False), (None, True), ("test", False)):
        with pytest.raises(SystemExit, match="--lock-run"):
            ask(split, lock)
    assert len(ask("test", True)[0]) == 1
    assert ask("tune")[0] == []


def _row(photo, version, hit, run=0, status="ok", attacker="opus"):
    return {
        "photo_id": photo, "version": version, "attacker": attacker, "run": run, "status": status, "cost_usd": 0.0,
        "closest_m": (100.0 if hit else 9e6) if status == "ok" else None,
        "hit_block": hit, "hit_1km": hit, "hit_town": hit,
    }  # fmt: skip


def _go(rows, tmp_path, fixed):
    v = tmp_path / "v.csv"
    v.write_text("photo_id,version,path,pixels_changed,ssim,psnr\n" + "".join(f"{p},fix,x,0.01,0.99,40\n" for p in fixed))
    return report.build_report(rows, str(v), "fix", ["opus"]).split("## Pilot go / no-go")[1]


def test_a_fix_tried_on_a_few_photos_is_not_a_go(tmp_path):
    originals = [_row(f"p{i}", "original", i < 8) for i in range(12)]
    # Still placed on every photo it was tried on.
    said = _go(originals + [_row(f"p{i}", "fix", True) for i in range(3)], tmp_path, ["p0", "p1", "p2"])
    assert "**GO**" not in said and "9 of the 12 originals have no answer" in said
    assert "placed 3 originals and 3 of `fix`" in said
    # Hidden on all it was tried on, which still says nothing about the other nine.
    said = _go(originals + [_row(f"p{i}", "fix", False) for i in range(3)], tmp_path, ["p0", "p1", "p2"])
    assert "**GO**" not in said


@pytest.mark.parametrize("still, go", [(4, True), (5, False)])
def test_go_needs_every_photo_and_half_as_many_placed(tmp_path, still, go):
    rows = [_row(f"p{i}", "original", i < 8) for i in range(12)] + [_row(f"p{i}", "fix", i < still) for i in range(12)]
    assert ("**GO**" in _go(rows, tmp_path, [f"p{i}" for i in range(12)])) is go


def test_a_sharper_copy_counts_as_the_same_strong_attacker(tmp_path):
    rows = [_row(f"p{i}", v, v == "original", attacker="opus@2048") for i in range(8) for v in ("original", "fix")]
    assert "**GO**" in _go(rows, tmp_path, [f"p{i}" for i in range(8)])


def test_timeouts_do_not_look_like_a_fix_that_works():
    # The attacker finds the place on its third try, and two of its three tries at the "fix" timed out.
    rows = [_row(f"p{i}", "original", run == 2, run) for i in range(9) for run in range(3)]
    rows += [_row(f"p{i}", "fix", False, 0) for i in range(9)]
    rows += [_row(f"p{i}", "fix", False, run, "error") for i in range(9) for run in (1, 2)]
    text = report.build_report(rows, None, "fix", ["opus"])
    paired = text.split("## Paired tests")[1].split("\n## ")[0]
    assert "| opus | fix | 9 | 0 | 0 | 0 | 0 | 1 |" in paired
    assert "Uneven tries: `opus` answered this often per photo: 3.0 on `original`, 1.0 on `fix`" in text


def test_even_tries_get_no_warning_and_count_in_full():
    rows = [_row(f"p{i}", v, v == "original" and run == 2, run) for i in range(9) for run in range(3) for v in ("original", "fix")]
    text = report.build_report(rows, None, "fix", ["opus"])
    assert "Uneven tries" not in text
    assert "| opus | fix | 9 | 9 | 0 | 9 | 0 | 0.00391 |" in text


def _placed_table(rows):
    return report.build_report(rows, None, "fix", ["opus"]).split("## Attack success on photos")[1].split("\n## ")[0]


def test_an_untouched_photo_gets_no_credit_for_luck():
    # The "fix" is the same photo again. Each mix of two goes at the one and two at the other comes up once.
    rows = []
    for i, hits in enumerate(itertools.product((True, False), repeat=4)):
        for version, goes in (("original", hits[:2]), ("fix", hits[2:])):
            rows += [_row(f"p{i}", version, hit, run) for run, hit in enumerate(goes)]
    said = _placed_table(rows)
    assert "| opus | original | 8 | 4/8 (50.0%" in said and "| opus | fix | 8 | 4/8 (50.0%" in said


def test_the_guess_that_picks_a_photo_does_not_score_it():
    once = [_row(f"p{i}", v, i < 5) for i in range(9) for v in ("original", "fix")]
    said = _placed_table(once)
    assert "Left out for `opus`" in said and "| Attacker |" not in said
    twice = [_row(f"p{i}", v, i < 5, run, attacker="flash") for i in range(9) for v in ("original", "fix") for run in (0, 1)]
    said = _placed_table(once + twice)
    assert "Left out for `opus`" in said and "| opus |" not in said and "| flash | fix | 5 | 5/5 (100.0%" in said


def test_one_set_of_photos_can_be_counted_on_its_own(tmp_path, capsys):
    rows = [_row(f"dox-{i}", v, v == "original") for i in range(8) for v in ("original", "fix")]
    rows += [_row(f"a-{i}", v, True) for i in range(4) for v in ("original", "fix")]
    results, versions = tmp_path / "r.jsonl", tmp_path / "v.csv"
    results.write_text("".join(json.dumps(r) + "\n" for r in rows))
    changed = [("dox-0", 0.02), ("dox-1", 0.02), ("a-0", 0.4), ("a-1", 0.4), ("a-2", 0.4)]
    versions.write_text("photo_id,version,path,pixels_changed,ssim,psnr\n" + "".join(f"{p},fix,x,{c},0.99,40\n" for p, c in changed))
    files = [str(results), "--versions", str(versions), "--strong", "opus"]
    assert report.main([*files, "--photos", "dox-"]) == 0
    said = capsys.readouterr().out
    assert "| opus | fix | 8 | 8 | 0 | 8 | 0 | 0.00781 |" in said and "| 2.00% |" in said and "**GO**" in said
    assert report.main(files) == 0
    assert "| opus | fix | 12 | 12 | 4 | 8 | 0 | 0.00781 |" in capsys.readouterr().out
    assert report.main([*files, "--photos", "c-"]) == 1
    assert "no results for photos that start with 'c-'" in capsys.readouterr().err


def test_two_splits_in_one_file_are_never_added_up(tmp_path, capsys):
    out = tmp_path / "r.jsonl"
    for photo, color, split, more in (("a", RED, "tune", []), ("b", BLUE, "test", ["--split", "test", "--lock-run"])):
        run_attack.main([*_files(tmp_path, {photo: color}, split=split), *more, "--attackers", "fake", "--runs", "1", "-o", str(out)])
    assert [json.loads(line)["split"] for line in out.read_text().splitlines()] == ["tune", "test"]
    with pytest.raises(SystemExit, match="test and tune are never added up"):
        report.main([str(out)])
    capsys.readouterr()
    assert report.main([str(out), "--split", "tune"]) == 0
    assert "| fake | original | 1/1 (100.0%" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="--lock-run"):
        report.main([str(out), "--split", "test"])
    assert report.main([str(out), "--split", "test", "--lock-run"]) == 0
    assert "| fake | original | 0/1 (0.0%" in capsys.readouterr().out


def test_rows_that_do_not_say_their_split_are_counted_as_before_or_looked_up(tmp_path, capsys):
    out, splits = tmp_path / "r.jsonl", tmp_path / "splits.csv"
    old = [_row(p, "original", p == "a") for p in "ab"]
    out.write_text("".join(json.dumps(r) + "\n" for r in old))
    assert report.main([str(out)]) == 0
    assert "| opus | original | 1/2 (50.0%" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="--manifest"):
        report.main([str(out), "--split", "tune"])
    splits.write_text("photo_id,split\na,tune\nb,calib\nc,tune\n")
    with pytest.raises(SystemExit, match="calib and tune are never added up"):
        report.main([str(out), "--manifest", str(splits)])
    assert report.main([str(out), "--manifest", str(splits), "--split", "tune"]) == 0
    assert "| opus | original | 1/1 (100.0%" in capsys.readouterr().out
    # The same file, after the run went on with the code that writes the split down.
    out.write_text("".join(json.dumps(r) + "\n" for r in [*old, _row("c", "original", True) | {"split": "tune"}]))
    with pytest.raises(SystemExit, match="--manifest"):
        report.main([str(out)])
    assert report.main([str(out), "--manifest", str(splits), "--split", "tune"]) == 0
    assert "| opus | original | 2/2 (100.0%" in capsys.readouterr().out


def _p3_profile() -> bytes:
    """sRGB's profile with the wide Display P3 primaries, as iPhones save."""
    b = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    primaries = {b"rXYZ": (0.51512, 0.24120, -0.00105), b"gXYZ": (0.29198, 0.69225, 0.04189), b"bXYZ": (0.15710, 0.06657, 0.78407)}
    for i in range(struct.unpack(">I", b[128:132])[0]):
        tag, offset, _ = struct.unpack(">4sII", b[132 + 12 * i : 144 + 12 * i])
        for k, v in enumerate(primaries.get(tag, ())):
            b[offset + 8 + 4 * k : offset + 12 + 4 * k] = struct.pack(">i", round(v * 65536))
    return bytes(b)


def test_an_untouched_iphone_photo_counts_as_untouched(tmp_path):
    ramp = np.linspace(0, 255, 256).astype(np.uint8)
    photo = np.stack([np.tile(ramp, (256, 1)), np.tile(ramp[:, None], (1, 256)), np.full((256, 256), 60, np.uint8)], axis=-1)
    path = tmp_path / "phone.jpg"
    Image.fromarray(photo).save(path, quality=95, subsampling=0, icc_profile=_p3_profile())
    back = tmp_path / "back.jpg"  # what the server hands back when there is nothing to fix
    back.write_bytes(encode_jpeg(decode_safely(path.read_bytes(), max_bytes=10**8, max_pixels=10**8), 95))
    assert pixels_changed(np.asarray(load_rgb(str(path))), np.asarray(load_rgb(str(back)))) < 0.01


def test_photographers_on_both_sides_are_named_as_a_number(tmp_path, capsys):
    rows = [{"photo_id": "a", "source": "pilot", "photographer": "ann"}]
    rows += [{"photo_id": f"b{i}", "source": "team", "photographer": who} for i, who in enumerate(["ann", "bo"])]
    rows = make_splits.assign(rows, 1)
    outside = [r for r in rows if r["photographer"] == "ann" and r["split"] != "test"]
    assert make_splits.in_both(rows) == ({"ann"} if outside else set())
    assert make_splits.in_both([{"photographer": "", "split": s} for s in ("test", "train")]) == set()


def test_the_check_is_measured_against_the_attackers(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    # The fake check fails red photos and passes blue ones.
    photos = {"seen": BLUE, "hidden": BLUE, "alarm": RED, "caught": RED}
    args = _files(tmp_path, photos) + ["-o", str(tmp_path / "check.jsonl")]
    assert run_check.main(args) == 0
    checked = report.load_checked(tmp_path / "check.jsonl")
    assert {p for (p, _), r in checked.items() if r["passed"]} == {"seen", "hidden"}
    assert set(checked[("seen", "original")]) == {
        "photo_id", "version", "band", "passed", "reasons", "checklist_hits", "cost_usd", "ms"
    }  # fmt: skip
    run_check.main(args)
    assert "0 checks to run (4 already done)" in capsys.readouterr().out

    rows = [_row(p, "original", p in ("seen", "caught")) for p in photos]
    text = report.build_report(rows, None, "fix", ["opus"], checked=checked)
    line = next(x for x in text.split("## What a pass is worth")[1].splitlines() if x.startswith("| original"))
    # Two passes, one of them placed; one false alarm among the two nobody placed.
    assert line.startswith("| original | 4 | 2 | 1/2 (50.0%") and line.count("1/2 (50.0%") == 3 and line.endswith("| 0 |")


def test_a_check_without_an_answer_is_neither_a_pass_nor_a_false_alarm(tmp_path, monkeypatch):
    checked = {("p", "original"): {"passed": False, "band": "unknown"}}
    text = report.build_report([_row("p", "original", False)], None, "fix", ["opus"], checked=checked)
    assert "| original | 1 | 0 | n/a | n/a | n/a | 1 |" in text
    # It is asked again next time, and a file that is no photo doesn't stop the others.
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    args = _files(tmp_path, {"p": BLUE, "q": BLUE})
    (tmp_path / "p-original.jpg").write_bytes(b"not a photo")
    out = tmp_path / "check.jsonl"
    run_check.main(args + ["-o", str(out)])
    assert report.load_checked(out)[("p", "original")]["band"] == "unknown"
    assert report.load_checked(out)[("q", "original")]["band"] == "far"
    (tmp_path / "p-original.jpg").write_bytes(make_jpeg(BLUE))
    run_check.main(args + ["-o", str(out)])
    assert report.load_checked(out)[("p", "original")]["band"] == "far"
