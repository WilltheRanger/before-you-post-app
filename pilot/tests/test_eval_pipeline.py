"""Smoke test: manifest -> splits -> versions -> fake attacks -> report."""

import csv
import json

from eval import make_splits, make_versions, report, run_attack

from .conftest import make_jpeg


def test_eval_pipeline_end_to_end(tmp_path, capsys):
    photos = tmp_path / "photos"
    fixed = tmp_path / "fixed"
    photos.mkdir()
    fixed.mkdir()
    rows = []
    boxes = {}
    for i in range(6):
        red = i < 4
        color = (220, 30, 30) if red else (30, 30, 220)
        (photos / f"p{i}.jpg").write_bytes(make_jpeg(color, seed=i))
        # Our "fix" for the red photos turns them blue, which the fake attacker can't place.
        (fixed / f"p{i}.jpg").write_bytes(make_jpeg((30, 30, 220), seed=i))
        rows.append(
            {
                "photo_id": f"p{i}",
                "path": str(photos / f"p{i}.jpg"),
                "lat": "10.0",
                "lon": "-140.31",
                "source": "pilot",
                "photographer": f"ph{i % 2}",
                "place_type": "public",
                "condition": "day",
            }
        )
        boxes[f"p{i}"] = [{"kind": "street_sign", "box": [0.1, 0.1, 0.2, 0.2]}]
    manifest = tmp_path / "manifest.csv"
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (tmp_path / "boxes.json").write_text(json.dumps(boxes))

    splits = tmp_path / "splits.csv"
    assert make_splits.main([str(manifest), "-o", str(splits)]) == 0
    vdir = tmp_path / "versions"
    assert make_versions.main(
        [str(splits), "--split", "test", "--lock-run", "--boxes", str(tmp_path / "boxes.json"), "-o", str(vdir), "--extra", f"fix={fixed}"]
    ) == 0
    results = tmp_path / "results.jsonl"
    args = ["--manifest", str(splits), "--versions", str(vdir / "versions.csv"), "--attackers", "fake", "--runs", "2", "-o", str(results)]
    args += ["--split", "test", "--lock-run"]
    assert run_attack.main(args) == 0
    n_lines = len(results.read_text().splitlines())
    assert run_attack.main(args) == 0  # resumable: nothing re-run
    assert len(results.read_text().splitlines()) == n_lines

    text = report.build_report(report.load_results(str(results)), str(vdir / "versions.csv"), "fix", ["fake"])
    print(text)
    assert "## Accuracy by distance" in text
    assert "## Attack success on photos the attacker could place" in text and "PSNR dB" in text
    assert "4/6" in text  # 4 red originals placed within the block band
    assert "NO-GO" in text  # fix changes far more than 5% of pixels in this synthetic set
