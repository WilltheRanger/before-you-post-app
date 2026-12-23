"""Several signs on one picture: where they go, how they come back, and who pays (providers/sheet.py).

Made-up signs and replies only; nothing goes online."""

import base64
import io
import json
import random

import httpx
import numpy as np
import pytest
from PIL import Image

from byp.config import Settings
from byp.fix import edit_loop
from byp.fix.edit_loop import EditLoop, crop_jobs
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import EditResult, FakeEditor, NanoBananaEditor, Write
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import FakePlanner
from byp.providers.prices import IMAGE_TOKENS_1K, IMAGE_TOKENS_2K
from byp.providers.sheet import LARGE, MAX_CELLS, SMALL, cut_out, lay_out, on_sheet
from byp.providers.spotter import FakeSpotter

from .conftest import make_jpeg
from .test_edit_loop import LAT, LON, SequenceAttacker

MIDDLE = Box(0.4, 0.4, 0.6, 0.6)


def part(width, height, colour) -> np.ndarray:
    return np.full((height, width, 3), colour, np.uint8)


# --- the sheet ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sizes", "side"),
    [
        ([(400, 300)], SMALL),
        ([(450, 384)] * 4, SMALL),
        ([(900, 400)] * 2, SMALL),  # wide ones go above each other
        ([(400, 900)] * 2, SMALL),  # and tall ones side by side
        ([(900, 400)] * 4, LARGE),  # would be shrunk too much
        ([(450, 384)] * 3 + [(1600, 900)], LARGE),
    ],
)
def test_every_part_has_a_place_of_its_own_and_stays_sharp(sizes, side):
    parts = [part(w, h, (40 + 50 * i, 90, 200 - 40 * i)) for i, (w, h) in enumerate(sizes)]
    sheet, places = lay_out(parts)
    assert sheet.shape == (side, side, 3) and len(places) == len(parts)
    covered = np.zeros((side, side), int)
    for (x0, y0, x1, y1), (w, h) in zip(places, sizes):
        assert 0 < x0 < x1 < side and 0 < y0 < y1 < side
        assert (x1 - x0) / (y1 - y0) == pytest.approx(w / h, rel=0.01)  # never stretched
        covered[y0:y1, x0:x1] += 1
    assert covered.max() == 1
    assert (sheet[covered == 0] == 128).all()  # plain grey between them
    if side == SMALL:
        assert all((x1 - x0) >= 0.84 * w for (x0, _, x1, _), (w, _) in zip(places, sizes))


@pytest.mark.parametrize("n", [0, MAX_CELLS + 1])
def test_a_sheet_holds_one_to_four(n):
    with pytest.raises(ValueError):
        lay_out([part(100, 100, (9, 9, 9))] * n)


def test_a_part_comes_back_at_its_own_size_and_place():
    parts = [part(450, 384, (200, 30, 30)), part(300, 500, (30, 200, 30)), part(384, 384, (30, 30, 200))]
    sheet, places = lay_out(parts)
    sheet = sheet.copy()
    for p, at in zip(parts, places):
        x0, y0, x1, y1 = on_sheet(MIDDLE, at, sheet.shape[0]).to_pixels(sheet.shape[1], sheet.shape[0])
        sheet[y0:y1, x0:x1] = 250
    for p, at in zip(parts, places):
        back = cut_out(sheet, at, p)
        assert back.shape == p.shape
        x0, y0, x1, y1 = MIDDLE.to_pixels(p.shape[1], p.shape[0])
        assert (back[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4] > 240).all()
        assert np.abs(back[:20].astype(int) - p[:20]).max() <= 2


# --- which signs share a cell ----------------------------------------------------------


def test_each_sign_gets_a_cell_unless_it_touches_another():
    # Two blades on one post, and a number close by. Cut out with some wall around them, all three overlap.
    blades, number = [Box(0.40, 0.20, 0.50, 0.24), Box(0.45, 0.235, 0.53, 0.28)], Box(0.56, 0.21, 0.60, 0.24)
    assert len(crop_jobs(2048, 1536, [*blades, number])) == 1
    jobs = crop_jobs(2048, 1536, [*blades, number], max_calls=MAX_CELLS, apart=True)
    assert [boxes for _, boxes in jobs] == [blades, [number]]
    six = [Box(0.1 + 0.15 * i, 0.5, 0.15 + 0.15 * i, 0.53) for i in range(6)]
    jobs = crop_jobs(2048, 1536, six, max_calls=MAX_CELLS, apart=True)
    assert len(jobs) == MAX_CELLS and sorted(b.x0 for _, bs in jobs for b in bs) == [b.x0 for b in six]


def test_a_map_full_of_signs_holds_nobody_up(monkeypatch):
    """The server does nothing else meanwhile, and all pairs were compared again after each step: 5 seconds for 200."""
    asked, real = [], edit_loop._crop_for
    monkeypatch.setattr(edit_loop, "_crop_for", lambda *a: asked.append(a) or real(*a))
    signs = [Box(x / 10, y / 10, x / 10 + 0.03, y / 10 + 0.01) for x in range(10) for y in range(10)]
    assert len(crop_jobs(2048, 1536, signs, max_calls=MAX_CELLS, apart=True)) == MAX_CELLS
    assert len(asked) < 2 * len(signs) ** 2


# --- the request ------------------------------------------------------------------------


class Google:
    """Gives back the picture it is sent, or answers with ``instead``."""

    def __init__(self, instead: httpx.Response | None = None):
        self.instead, self.asked = instead, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.asked.append(body)
        if self.instead:
            return self.instead
        sent = body["contents"][0]["parts"][0]["inline_data"]["data"]
        img = Image.open(io.BytesIO(base64.b64decode(sent)))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=95)
        big = body["generationConfig"].get("imageConfig", {}).get("imageSize") == "2K"
        made = IMAGE_TOKENS_2K if big else IMAGE_TOKENS_1K
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"inlineData": {"data": base64.b64encode(buf.getvalue()).decode()}}]},
                    }
                ],
                "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": made},
            },
        )

    def editor(self, **kw) -> NanoBananaEditor:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self))
        return NanoBananaEditor(api_key="k", model="gemini-nano-banana-3", client=client, **kw)


SIGNS = [
    (part(450, 384, (200, 30, 30)), [Write("house_number", MIDDLE, "4821")]),
    (part(384, 450, (30, 200, 30)), [Write("street_sign", MIDDLE, "SAMPLE ST", "EXAMPLE AVE")]),
    (part(400, 400, (30, 30, 200)), [Write("yard_sign", MIDDLE, "", generic=True)]),
]


@pytest.mark.parametrize(("scale", "size", "usd"), [(1, "1K", 0.0336), (2, "2K", 0.0504)])
async def test_one_picture_is_paid_for_and_every_sign_named_where_it_is_on_it(scale, size, usd):
    signs = [(np.repeat(np.repeat(rgb, scale, 0), scale, 1), letters) for rgb, letters in SIGNS]
    google = Google()
    results = await google.editor().edit_sheet(signs, None)
    assert [r.status for r in results] == [Status.OK] * 3 and len(google.asked) == 1
    assert [r.rgb.shape for r in results] == [rgb.shape for rgb, _ in signs]
    for r, (rgb, _) in zip(results, signs):
        assert np.abs(r.rgb.astype(int) - rgb).mean() < 3  # nobody gets a neighbour's sign
    assert sum(r.cost_usd for r in results) == pytest.approx(usd, abs=1e-5)
    body = google.asked[0]
    assert body["generationConfig"]["imageConfig"] == {"aspectRatio": "1:1", "imageSize": size}
    assert body["store"] is False
    words = body["contents"][0]["parts"][1]["text"]
    assert "3 separate photos" in words and '"4821"' in words and "SAMPLE ST" in words
    _, places = lay_out([rgb for rgb, _ in signs])
    side = 1024 * scale
    for at in places:
        b = on_sheet(MIDDLE, at, side)
        where = [round(v * 1000) for v in (b.y0, b.x0, b.y1, b.x1)]
        assert f"[{', '.join(map(str, where))}]" in words


async def test_a_sheet_that_is_turned_down_is_turned_down_for_each_sign():
    results = await Google(httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})).editor().edit_sheet(SIGNS, None)
    assert [r.status for r in results] == [Status.BLOCKED] * 3 and all(r.rgb is None for r in results)


async def test_how_long_it_thinks_is_only_said_when_we_choose():
    for thinking, config in (("", None), ("minimal", {"thinkingLevel": "minimal"})):
        google = Google()
        await google.editor(thinking=thinking).edit(*SIGNS[0][:1], [], None, SIGNS[0][1])
        assert google.asked[0]["generationConfig"].get("thinkingConfig") == config
        assert "imageSize" not in google.asked[0]["generationConfig"].get("imageConfig", {})  # Google's own: 1K


# --- in a fix ---------------------------------------------------------------------------

CORNERS = [Box(x, y, x + 0.1, y + 0.05) for y in (0.1, 0.8) for x in (0.1, 0.8)]
CLUES = [ClueFinding("house_number", str(310 + i), b) for i, b in enumerate(CORNERS)]


class Printer(FakeEditor):
    """Letters what it is asked to, but loses the first ``losing`` sheets."""

    def __init__(self, losing=0):
        super().__init__()
        self.losing, self.sheets, self.single = losing, [], []

    async def edit(self, rgb, edits, decoy, letters=()):
        self.single.append(len(letters))
        return await super().edit(rgb, edits, decoy, letters)

    async def edit_sheet(self, parts, decoy):
        self.sheets.append(len(parts))
        if len(self.sheets) <= self.losing:
            return [EditResult(Status.REFUSED, cost_usd=0.01)] * len(parts)
        return [await FakeEditor.edit(self, rgb, [], decoy, letters) for rgb, letters in parts]


async def fix(editor, clues=CLUES, **overrides):
    s = Settings(providers="fake", **overrides)
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=FakeOsm(set())
    )
    lp = EditLoop(
        settings=s, check=check, planner=FakePlanner(), editor=editor, spotter=FakeSpotter(list(clues)), rng=random.Random(4)
    )
    return await lp.run(make_jpeg(seed=50, size=(1600, 1200)), lat=LAT, lon=LON)


async def test_four_signs_far_apart_share_one_picture():
    ed = Printer()
    out = await fix(ed)
    assert (ed.sheets, ed.single) == ([4], []) and out.after.verdict.passed
    assert len(out.fixes) == 4 and out.made_plain == 0
    ed = Printer()
    await fix(ed, edit_sheet=False)
    assert (ed.sheets, ed.single) == ([], [1] * 4)


async def test_signs_that_fit_on_one_picture_need_no_sheet():
    beside = ClueFinding("street_sign", "EXAMPLE ST", Box(0.24, 0.1, 0.36, 0.14))
    for clues in (CLUES[:1], [CLUES[0], beside]):
        ed = Printer()
        await fix(ed, clues=clues)
        assert (ed.sheets, ed.single) == ([], [len(clues)])


async def test_signs_of_a_lost_sheet_are_lettered_one_by_one():
    ed = Printer(losing=1)
    out = await fix(ed)
    assert (ed.sheets, ed.single) == ([4], [1] * 4) and out.after.verdict.passed
    assert {f.action for f in out.fixes} == {"swapped"} and out.made_plain == 0
