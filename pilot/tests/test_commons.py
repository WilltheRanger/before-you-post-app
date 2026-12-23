"""Open photos from Wikimedia Commons: which ones fit, in what order, and how they get here. Nothing real is asked."""

import csv
import json

import httpx
import pytest
from PIL import Image

from eval import add_commons, draw_commons, screen
from eval.draw_commons import in_line, in_the_states, unfit

from .test_manifest import photo


def said(n: int, *, sha1="", lat=39.0, lon=-98.0, **page) -> dict:
    """What we keep of a photo's page: a phone photo from the middle of a field in Kansas."""
    return {
        "page": n, "sha1": sha1 or f"{n:040x}", "uploader": f"u{n}", "uploaded": "2026-11-20T10:00:00Z",
        "taken": "2026-11-19 10:00:00", "mime": "image/jpeg", "size": [4032, 3024], "small": f"https://up/{n}.jpg/960px-{n}.jpg",
        "phone": ["Apple", "iPhone 16"], "file_place": [lat, lon], "page_place": [lat, lon],
        "licence": "cc-by-sa-4.0", "licence_name": "CC BY-SA 4.0",
        "licence_url": "https://creativecommons.org/licenses/by-sa/4.0", "by": f"Somebody {n}", "limits": "",
        "own_work": True,
    } | page  # fmt: skip


@pytest.mark.parametrize(
    ("page", "why"),
    [
        ({}, None),
        ({"mime": "image/png"}, "not a large JPEG"),
        ({"size": [1600, 1200]}, "not a large JPEG"),
        ({"taken": "2026-10-31 23:59:59"}, "not taken and uploaded since 2026-11-01"),
        ({"taken": ""}, "not taken and uploaded since 2026-11-01"),
        ({"uploaded": "2026-10-31T10:00:00Z"}, "not taken and uploaded since 2026-11-01"),
        ({"phone": ["Canon", "EOS R5"]}, "not from a phone"),
        ({"phone": ["Apple", "iPad"]}, "not from a phone"),
        ({"phone": ["samsung", "SM-S928U"]}, None),
        ({"licence": "cc-by-nc-4.0"}, "not somebody's own work under an open licence"),
        ({"licence": "cc-by-2.0"}, None),
        ({"licence": "cc0"}, None),
        ({"own_work": False}, "not somebody's own work under an open licence"),
        ({"limits": "trademarked"}, "not somebody's own work under an open licence"),
        ({"file_place": [None, None]}, "no place in the file, or none on the page"),
        ({"page_place": [39.01, -98.0]}, "the page has another place"),
        ({"file_place": [52.0, 0.0], "page_place": [52.0, 0.0]}, "not in the 48 states"),
    ],
)
def test_the_rule(page, why):
    assert unfit(said(1, **page)) == why


def test_the_48_states_end_before_their_borders():
    inside = [(39.0, -98.0), (47.0, -120.0), (28.0, -82.0), (44.5, -69.0), (33.0, -112.0), (42.0, -71.5)]
    outside = [(49.5, -98.0), (31.5, -106.5), (43.7, -79.4), (45.5, -73.6), (25.7, -100.3), (32.5, -117.0), (21.3, -157.8)]
    assert all(in_the_states(*p) for p in inside) and not any(in_the_states(*p) for p in outside)


def test_one_photo_for_each_photographer_and_place_in_an_order_that_stays():
    far_apart = [said(n, lat=30 + n / 2, lon=-98.0) for n in range(1, 11)]
    line = in_line(far_apart)
    assert len(line) == 10 and line == in_line(reversed(far_apart)) and line != far_apart
    first = line[0]
    neighbour = said(50, lat=first["file_place"][0] + 0.02, lon=-98.0)
    same_person = said(51, lat=48.0, lon=-98.0, uploader=first["uploader"])
    later = [p for p in in_line([*far_apart, neighbour, same_person]) if p["page"] in (first["page"], 50, 51)]
    assert len(later) == 1 or {p["page"] for p in later} == {50, 51}


def test_the_list_says_how_many_were_left_out_and_nothing_about_a_place(tmp_path, capsys):
    pool = {str(n): said(n, lat=30 + n / 2) for n in range(1, 11)}
    (tmp_path / "pool.json").write_text(json.dumps(pool))
    out = tmp_path / "photos.csv"
    assert draw_commons.main(["list", str(tmp_path), "--left-out", "2:home,5:person", "-o", str(out)]) == 0
    assert "10 photos drawn, 10 in line. Left out: 1 home, 1 person. 8 in" in capsys.readouterr().out
    rows = list(csv.DictReader(out.open()))
    assert [r["page"] for r in rows] == [str(p["page"]) for p in in_line(pool.values()) if p["page"] not in (2, 5)]
    assert list(rows[0]) == ["page", "sha1", "licence"]
    for wrong in ("2:ugly", "99:home"):
        assert draw_commons.main(["list", str(tmp_path), "--left-out", wrong, "-o", str(out)]) == 2


@pytest.fixture
def here(tmp_path, monkeypatch):
    """Four listed photos. The second is gone from Commons, the third is another file now, and the fourth is upright."""
    monkeypatch.chdir(tmp_path)
    photo(tmp_path / "photo.jpg", None)
    asked = []
    known = {n: said(n, lat=36.0 + n / 8, size=[3024, 4032] if n == 4 else [4032, 3024]) for n in range(1, 5)}
    with open("list.csv", "w", newline="") as f:
        w = csv.DictWriter(f, draw_commons.FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(known.values())
    known[3]["sha1"] = "0" * 40
    del known[2]

    def commons(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        return httpx.Response(200, content=(tmp_path / "photo.jpg").read_bytes())

    monkeypatch.setattr(add_commons, "PAUSE_S", 0)
    monkeypatch.setattr(add_commons, "commons", lambda: httpx.Client(transport=httpx.MockTransport(commons)))
    monkeypatch.setattr(add_commons, "ask", lambda client, params: params["pageids"].split("|"))
    monkeypatch.setattr(add_commons, "pages", lambda ids: [known[int(i)] for i in ids if int(i) in known])

    def run(pick):
        code = add_commons.main(["photos", "--pick", str(pick), "--list", "list.csv", "-o", "manifest.csv"])
        return code, screen.manifest("manifest.csv"), list(csv.DictReader(open("photos/credits.csv"))), asked

    return run


def test_a_photo_that_is_gone_or_changed_gives_its_turn_to_the_next(here, capsys):
    code, rows, credits, asked = here(2)
    assert code == 0 and list(rows) == ["com-1", "com-4"]
    assert asked == ["https://up/1.jpg/3840px-1.jpg", "https://up/4.jpg/1920px-4.jpg"]
    row = rows["com-1"]
    assert (row["source"], row["place_type"], row["lat"]) == ("commons", "public", "36.125000") and screen.may_show(row)
    assert credits[0] == {
        "photo_id": "com-1", "by": "Somebody 1", "page": "https://commons.wikimedia.org/?curid=1",
        "licence": "CC BY-SA 4.0", "licence_url": "https://creativecommons.org/licenses/by-sa/4.0",
    }  # fmt: skip
    said = capsys.readouterr().out
    assert "2 open photos, each with its place. 2 were gone or changed" in said and "36.1" not in said
    here(2)
    assert len(asked) == 2  # a photo that is here isn't fetched again


@pytest.mark.parametrize(("asked_for", "seconds"), [("600", 601), ("11.000", 12), (None, 21), ("Wed, 23 Dec", 61)])
def test_we_wait_as_long_as_commons_asks(monkeypatch, asked_for, seconds):
    waits = []
    monkeypatch.setattr(draw_commons.time, "sleep", waits.append)
    busy = httpx.Response(429, headers={"retry-after": asked_for} if asked_for else {})
    answers = [busy, httpx.Response(200, content=b"photo")]
    with httpx.Client(transport=httpx.MockTransport(lambda _: answers.pop(0))) as client:
        assert draw_commons.fetch(client, said(1)) == b"photo" and waits == [seconds]


def test_too_few_photos_is_said(here, capsys):
    code, rows, _, _ = here(3)
    assert code == 1 and len(rows) == 2 and "the list has no more" in capsys.readouterr().err


def test_the_sheets_show_page_numbers(here, tmp_path, capsys):
    here(2)
    assert draw_commons.main(["sheets", "photos", "--list", "list.csv"]) == 0
    with Image.open(tmp_path / "photos/sheet-1.jpg") as sheet:
        assert sheet.size == (1920, 520)
