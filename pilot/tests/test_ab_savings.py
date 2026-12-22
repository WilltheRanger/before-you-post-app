"""The comparison of the switched-off savings, for free: drawings, and a Gemini that is made up as well."""

import io

import pytest
from PIL import Image

from scripts.ab_savings import EDITS, LOOKS, PORCH_WORDS, main, to_fix, to_look_at


@pytest.fixture(autouse=True)
def nowhere_near_the_real_replies(monkeypatch, tmp_path):
    monkeypatch.setenv("BYP_REPLAY_DIR", str(tmp_path / "replies"))
    yield
    assert not (tmp_path / "replies").exists()  # made-up ones never end up among them


async def test_it_compares_every_setting(tmp_path):
    assert await main(["--pretend", "--out", str(tmp_path)]) == 0
    page = (tmp_path / "summary.md").read_text()
    assert all(f"| {name} |" in page for name in (*EDITS, *LOOKS)) and "Not finished" not in page
    assert page.count("| passed |") == len(EDITS) and page.count("4 of 4") == len(LOOKS)
    # One column for the photo as it was and one per setting, one row per part that was changed.
    side = Image.open(tmp_path / "front-porch.jpg")
    assert side.width == (1 + len(EDITS)) * 428 and side.height > 5 * 428


async def test_it_stops_when_the_money_is_gone_and_keeps_what_it_has(tmp_path):
    assert await main(["--pretend", "--only", "edits", "--budget-usd", "0.3", "--out", str(tmp_path)]) == 0
    page = (tmp_path / "summary.md").read_text()
    assert "**Not finished:** stopped at the $0.30 budget" in page and "| front-porch | today |" in page
    assert (tmp_path / "front-porch.jpg").exists()


def test_the_photos_it_buys_answers_about_are_made_up():
    yard, porch = to_fix(pretend=False)
    assert yard.photo != porch.photo and Image.open(io.BytesIO(yard.photo)).size == (1650, 2048)
    first, *signs = to_look_at(pretend=False, pictures=1)
    assert first.photo == porch.photo and first.words == PORCH_WORDS
    assert [len(s.words) for s in signs] == [12, 12, 12]
