"""The split that is written down stays, whatever happens to a later run."""

import csv

import pytest

from eval import make_splits


def test_a_split_that_stops_halfway_leaves_the_sides_as_they_were(tmp_path):
    manifest, splits = tmp_path / "manifest.csv", tmp_path / "splits.csv"
    rows = [{"photo_id": f"{who}{i}", "photographer": who, "source": "ours"} for who in "abcd" for i in range(3)]
    with manifest.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    assert make_splits.main([str(manifest), "-o", str(splits)]) == 0
    first = splits.read_bytes()
    assert first.count(b"tune") == first.count(b"test") == 6

    # A comma too many in a line that somebody typed, so the list can't be written.
    manifest.write_bytes(manifest.read_bytes().replace(b"d2,d,ours", b"d2,d,ours,oops"))
    with pytest.raises(ValueError):
        make_splits.main([str(manifest), "-o", str(splits)])
    assert splits.read_bytes() == first  # half a list would let the next run draw the others' sides again
    assert sorted(p.name for p in tmp_path.iterdir()) == ["manifest.csv", "splits.csv"]
