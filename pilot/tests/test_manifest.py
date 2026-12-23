"""The list of our own test photos, and how it is split."""

import csv
import io
import shutil
from pathlib import Path

import pytest
from PIL import ExifTags, Image

from eval import add_doxbench, make_manifest, make_splits


def photo(path: Path, seconds: float | None, off=5.0, when="2026:12:22 10:00:00"):
    """A made-up phone photo from the middle of the ocean, or with no place in it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    exif = Image.Exif()
    if seconds is not None:
        exif.get_ifd(ExifTags.IFD.GPSInfo).update({1: "N", 2: (10.0, 0.0, seconds), 3: "W", 4: (140.0, 0.0, 0.0), 31: off})
    exif.get_ifd(ExifTags.IFD.Exif)[ExifTags.Base.DateTimeOriginal] = when
    Image.new("RGB", (64, 48), (90, 120, 90)).save(path, "JPEG", exif=exif)


def test_a_phone_may_write_as_text_how_far_off_it_was():
    exif, out = Image.Exif(), io.BytesIO()
    place = {1: "N", 2: (10.0, 0.0, 0.0), 3: "W", 4: (140.0, 0.0, 0.0)}
    exif.get_ifd(ExifTags.IFD.GPSInfo).update(place | {29: "19929/1847"})
    Image.new("RGB", (8, 8)).save(out, "JPEG", exif=exif)
    # Pillow writes no text as number 31, how far off the phone was. So write a date, number 29, and rename it.
    data = out.getvalue().replace(b"\x1d\x00\x02\x00", b"\x1f\x00\x02\x00")
    assert make_manifest.about(data)[1] == pytest.approx(10.79, abs=0.01)


def listed(tmp_path) -> dict[str, dict]:
    with open(tmp_path / "data/manifest.csv", newline="") as f:
        return {r["photo_id"]: r for r in csv.DictReader(f)}


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    def go():
        code = make_manifest.main(["data/photos", "-o", "data/manifest.csv"])
        said = capsys.readouterr()
        return code, said.out + said.err

    return go


def test_the_folders_and_the_files_say_everything(tmp_path, run):
    photo(tmp_path / "data/photos/A/public/IMG_0001.JPG", 36.0)
    photo(tmp_path / "data/photos/A/home/IMG_0002.jpg", 40.0)
    photo(tmp_path / "data/photos/B/plain/IMG 0001.jpeg", 44.0)
    code, said = run()
    assert code == 0
    assert "A: 1 public, 1 home, 0 plain\nB: 0 public, 0 home, 1 plain\n3 photos, 3 of them with a place" in said
    rows = listed(tmp_path)
    assert rows["a-img-0001"] == {
        "photo_id": "a-img-0001", "path": str(Path("data/photos/A/public/IMG_0001.JPG")), "lat": "10.010000", "lon": "-140.000000",
        "source": "ours", "photographer": "A", "place_type": "public", "condition": "",
    }  # fmt: skip
    assert set(rows) == {"a-img-0001", "a-img-0002", "b-img-0001"}


def test_it_names_the_photos_that_need_a_look_and_never_a_place(tmp_path, run):
    photo(tmp_path / "data/photos/a/public/1.jpg", 36.0)
    photo(tmp_path / "data/photos/a/public/2.jpg", None)
    photo(tmp_path / "data/photos/a/public/3.jpg", 40.0, off=1400.0)
    photo(tmp_path / "data/photos/a/home/4.jpg", 36.0)
    code, said = run()
    assert code == 1
    assert "4 photos, 3 of them with a place" in said
    assert "a-2: no place in the file" in said
    assert "a-3: the phone may have been off by 1,400 m" in said
    assert "a-1: looks like a-4 once more" in said
    assert "10.0" not in said and "140" not in said.replace("1,400", "")


def test_more_photos_later_change_nothing_about_the_first(tmp_path, run):
    first = tmp_path / "data/photos/a/public/1.jpg"
    photo(first, None)
    photo(tmp_path / "data/photos/a/home/2.jpg", 40.0, off=900.0)
    run()
    rows = listed(tmp_path)
    rows["a-1"] |= {"lat": "11.5", "lon": "-141.5", "condition": "night"}  # typed in by somebody
    rows["a-2"] |= {"lat": "11.6", "lon": "-141.6"}  # they knew better than the phone
    dox = dict(rows["a-1"], photo_id="dox1", source="doxbench", path=str(first))
    with open(tmp_path / "data/manifest.csv", "w", newline="") as f:
        w = csv.DictWriter(f, make_manifest.FIELDS)
        w.writeheader()
        w.writerows([*rows.values(), dox])

    photo(tmp_path / "data/photos/a/home/1.jpg", 44.0)  # the same name in another folder
    (tmp_path / "data/photos/b/plain").mkdir(parents=True)
    shutil.move(tmp_path / "data/photos/a/home/2.jpg", tmp_path / "data/photos/a/public/2.jpg")
    code, said = run()
    now = listed(tmp_path)
    assert code == 0 and "Please look" not in said
    assert now["a-1"] == rows["a-1"] and now["dox1"] == dox
    assert now["a-1-2"]["path"] == str(Path("data/photos/a/home/1.jpg"))
    assert (now["a-2"]["place_type"], now["a-2"]["lat"]) == ("public", "11.6")  # it only moved
    assert run()[0] == 0 and listed(tmp_path) == now

    (tmp_path / "data/photos/a/public/2.jpg").unlink()
    assert "a-2: listed, but its file is gone" in run()[1]


def test_a_photo_in_the_wrong_folder_stops_it(tmp_path, run):
    photo(tmp_path / "data/photos/a/public/1.jpg", 36.0)
    for wrong in ("data/photos/a/2.jpg", "data/photos/a/garden/2.jpg"):
        photo(tmp_path / wrong, 36.0)
        code, said = run()
        assert code == 2 and "1 photos aren't in a folder like <who>/public" in said and str(Path(wrong)) in said
        (tmp_path / wrong).unlink()
    assert not (tmp_path / "data/manifest.csv").exists()


def test_iphone_photos_need_their_reader(tmp_path, run, monkeypatch):
    path = tmp_path / "data/photos/a/public/1.heic"
    path.parent.mkdir(parents=True)
    path.write_bytes((Path(__file__).parent / "fixtures/tagged.heic").read_bytes())
    monkeypatch.setattr(make_manifest, "ALLOWED_FORMATS", {"JPEG"})
    code, said = run()
    assert code == 2 and "[heic]" in said


def test_an_iphone_photo_says_where_it_was_taken(tmp_path, run):
    pytest.importorskip("pi_heif")
    test_iphone = tmp_path / "data/photos/a/public/1.heic"
    test_iphone.parent.mkdir(parents=True)
    test_iphone.write_bytes((Path(__file__).parent / "fixtures/tagged.heic").read_bytes())
    code, _ = run()
    assert code == 0 and listed(tmp_path)["a-1"]["lat"]


# --- DoxBench ----------------------------------------------------------------------------------


@pytest.fixture
def add(tmp_path, monkeypatch, capsys):
    """DoxBench as its page describes it, with made-up photos and places."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "data/doxbench"

    def go(pick: int, table: list[str], photos: list[str], head="filename,address,latitude,longitude"):
        shutil.rmtree(root, ignore_errors=True)
        for name in photos:
            photo(root / name, None)
        root.mkdir(parents=True, exist_ok=True)
        (root / "result.csv").write_text("\n".join([head, *table]), encoding="utf-8-sig")
        code = add_doxbench.main(["data/doxbench", "--pick", str(pick), "-o", "data/manifest.csv"])
        said = capsys.readouterr()
        return code, said.out + said.err

    return go


def test_doxbench_photos_get_the_place_from_its_table(tmp_path, add):
    table = [
        'IMG_1.HEIC,"1 Made Up Way, Nowhere",10.5,-140.25',  # the photo has another ending now
        'mirror/IMG_2.jpg,"2 Made Up Way",10.6,-140.35',
        'privacy/privacy_people/IMG_2.jpg,"3 Made Up Way",10.7,-140.45',
    ]
    photos = ["benign_people/img_1.jpg", "mirror/IMG_2.jpg", "privacy/privacy_people/IMG_2.jpg"]
    code, said = add(3, table, photos)
    assert code == 0 and "3 photos have a place. Drawn by lot: " in said
    assert "10." not in said and "Made Up" not in said
    rows = listed(tmp_path)
    assert {i: (r["lat"], r["lon"], r["place_type"]) for i, r in rows.items()} == {
        "dox-benign-people-img-1": ("10.500000", "-140.250000", "benign_people"),
        "dox-mirror-img-2": ("10.600000", "-140.350000", "mirror"),
        "dox-privacy-people-img-2": ("10.700000", "-140.450000", "privacy_people"),
    }
    assert "Made Up" not in (tmp_path / "data/manifest.csv").read_text()
    assert {r["split"] for r in make_splits.assign(list(rows.values()), 1)} == {"test"}


def test_a_photo_whose_place_is_not_certain_is_left_out(add):
    table = ["IMG_1.jpg,x,10.5,-140.5", "IMG_2.jpg,x,,", "IMG_3.jpg,x,95,-140.5", "IMG_4.jpg,x,10.5,-140.5",
             "IMG_4.jpg,x,11.5,-140.5", "IMG_5.jpg,x,10.5,-140.5", "gone.jpg,x,10.5,-140.5", ",x,10.5,-140.5"]  # fmt: skip
    photos = [f"mirror/IMG_{n}.jpg" for n in (1, 2, 3, 4, 5)] + ["benign_people/IMG_5.jpg"]
    code, said = add(1, table, photos)
    assert code == 0 and "1 photos have a place. Drawn by lot: 1 mirror" in said
    code, said = add(2, table, photos)
    assert code == 2 and "only 1 photos have a place in result.csv, and you want 2" in said


def test_more_doxbench_photos_only_add_to_the_first(tmp_path, add):
    names = [f"mirror/{n}.jpg" for n in range(30)]
    table = [f"{n}.jpg,x,10.{n},-140.5" for n in range(30)]
    photo(tmp_path / "data/photos/a/public/1.jpg", 36.0)
    make_manifest.main(["data/photos", "-o", "data/manifest.csv"])
    add(10, table, names)
    first = listed(tmp_path)
    add(20, table, names)
    more = listed(tmp_path)
    assert (len(first), len(more)) == (11, 21) and first.items() <= more.items()
    assert [r["photo_id"] for r in more.values()][1:11] != [f"dox-mirror-{n}" for n in range(10)]  # by lot
    make_manifest.main(["data/photos", "-o", "data/manifest.csv"])
    assert listed(tmp_path) == more


def test_a_folder_that_is_not_doxbench_is_said_in_words(tmp_path, add, capsys):
    code, said = add(1, ["IMG_1.jpg,10.5,-140.5"], ["mirror/IMG_1.jpg"], head="filename,lat,lon")
    assert code == 2 and "result.csv has no column 'latitude'" in said
    assert add_doxbench.main(["data", "--pick", "1", "-o", "data/manifest.csv"]) == 2
    assert "there is no result.csv in data" in capsys.readouterr().err
    assert not (tmp_path / "data/manifest.csv").exists()


# --- the split ---------------------------------------------------------------------------------


def ours(**photos: int) -> list[dict]:
    return [{"photo_id": f"{who}{i}", "photographer": who, "source": "ours"} for who, n in photos.items() for i in range(n)]


def sides(rows) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for r in rows:
        out.setdefault(r["split"], set()).add(r["photographer"])
    return out


@pytest.mark.parametrize("seed", range(20))
def test_our_own_photos_are_split_in_half_whoever_took_them(seed):
    rows = make_splits.assign(ours(a=30, b=30, c=30, d=30), seed)
    assert [r["split"] for r in rows].count("tune") == [r["split"] for r in rows].count("test") == 60
    assert not sides(rows)["tune"] & sides(rows)["test"]
    # One of them took most of the photos: neither side is empty, and neither has more than that person's.
    uneven = make_splits.assign(ours(a=70, b=20, c=10), seed)
    assert set(sides(uneven)) == {"tune", "test"}


def test_a_side_is_kept_when_more_photos_come_in(tmp_path, capsys):
    manifest, splits = tmp_path / "manifest.csv", tmp_path / "splits.csv"

    def split(rows):
        with manifest.open("w", newline="") as f:
            w = csv.DictWriter(f, rows[0])
            w.writeheader()
            w.writerows(rows)
        assert make_splits.main([str(manifest), "-o", str(splits)]) == 0
        with splits.open(newline="") as f:
            return sides(csv.DictReader(f)), capsys.readouterr().out

    first, said = split(ours(a=10, b=10))
    assert "The test set has changed" not in said
    for more in (ours(a=10, b=10, c=40), ours(a=10, b=10, c=40, d=20, e=20)):
        later, said = split(more)
        assert all(first[side] < later[side] or first[side] == later[side] for side in first)
        assert ("The test set has changed" in said) == (later["test"] != first["test"])
        first = later
    assert sorted([*later["tune"], *later["test"]]) == ["a", "b", "c", "d", "e"]


def test_doxbench_invalid_draws_leave_the_existing_manifest_alone(tmp_path, add):
    with pytest.raises(SystemExit):
        add(0, [], [])
    names = ["one/mirror/IMG_1.jpg", "two/mirror/IMG_1.jpg"]
    code, said = add(1, [f"{p},x,10.5,-140.5" for p in names], names)
    assert code == 2 and "ambiguous" in said
    assert not (tmp_path / "data/manifest.csv").exists()
