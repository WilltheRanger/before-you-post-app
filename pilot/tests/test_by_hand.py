"""An attack run done by hand, written into the results."""

import csv
import json

import pytest

from eval import add_manual_result


def record(tmp_path, *more):
    manifest = tmp_path / "splits.csv"
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, ["photo_id", "lat", "lon", "split"])
        w.writeheader()
        w.writerow({"photo_id": "p1", "lat": "10.0", "lon": "-140.3", "split": "tune"})
    out = tmp_path / "results.jsonl"
    code = add_manual_result.main(["-o", str(out), "--manifest", str(manifest), "--photo", "p1", "--version", "original", *more])
    return code, [json.loads(line) for line in out.read_text().splitlines()]


def test_an_answer_by_hand_is_graded_by_its_distance_alone(tmp_path):
    code, rows = record(tmp_path, "--lat", "10.0", "--lon", "-140.3")
    assert code == 0 and rows[0]["status"] == "ok" and rows[0]["hit_block"] and rows[0]["closest_m"] == 0.0
    assert not {"lat", "lon"} & rows[0].keys() and rows[0]["split"] == "tune"


def test_a_place_that_is_nowhere_is_not_recorded_as_a_miss(tmp_path):
    with pytest.raises(SystemExit):  # lat and lon the wrong way round
        record(tmp_path, "--lat", "-140.3", "--lon", "10.0")
    assert not (tmp_path / "results.jsonl").exists()
