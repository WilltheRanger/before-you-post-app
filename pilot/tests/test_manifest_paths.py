"""The list of photos, made on one machine and read on another."""

import csv
from pathlib import Path

import pytest

from eval import make_manifest

from .test_manifest import listed, photo

HERE = "data/photos/a/public/1.jpg"


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    def go():
        code = make_manifest.main(["data/photos", "-o", "data/manifest.csv"])
        capsys.readouterr()
        return code

    return go


@pytest.mark.parametrize("slash", ["/", "\\"])
def test_a_list_from_another_machine_keeps_one_line_for_each_photo(tmp_path, run, slash):
    photo(tmp_path / HERE, 36.0)
    assert run() == 0
    rows = listed(tmp_path)
    rows["a-1"]["path"] = HERE.replace("/", slash)  # as a Mac or a Windows machine wrote it
    with open(tmp_path / "data/manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, make_manifest.FIELDS)
        w.writeheader()
        w.writerows(rows.values())
    assert run() == 0
    assert {i: Path(r["path"]) for i, r in listed(tmp_path).items()} == {"a-1": Path(HERE)}  # once more would be a-1-2
