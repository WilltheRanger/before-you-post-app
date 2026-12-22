"""Looking closer: a sign the first look is too far away to read, and what comes back to the phone.

Synthetic photos and stand-in models only; nothing goes online.
"""

import base64
import io
import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from byp.app import build_pipeline, build_spotter, create_app
from byp.config import Settings
from byp.images import Box, shrink
from byp.limits import CallBudget
from byp.pipeline import CheckPipeline
from byp.providers.base import ClueFinding, Status
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.spotter import (
    CLOSE_UP_PROMPT,
    SPOT_PROMPT,
    TOGETHER_PROMPT,
    FakeSpotter,
    GeminiSpotter,
    SpotAttacker,
    Spotted,
    parse_looks,
)
from byp.providers.zoom import MIN_PIXELS, ZoomSpotter, parts, same_sign

from .test_edit_loop import LAT, LON, post

GREEN = (20, 92, 60)


def scene(size=(2048, 1536), sign=(1500, 300, 60, 16)) -> np.ndarray:
    """A plain wall with one green sign on it: x, y, width, height in pixels."""
    rgb = np.full((size[1], size[0], 3), 150, np.uint8)
    x, y, w, h = sign
    rgb[y : y + h, x : x + w] = GREEN
    return rgb


class Shortsighted:
    """Sees the green sign in any picture, but reads it only if it fills enough of what it was shown."""

    name = "shortsighted"

    def __init__(self, needs=0.04):
        self.needs, self.seen = needs, []

    async def spot(self, rgb):
        self.seen.append(rgb.shape[:2])
        ys, xs = np.where(np.abs(rgb.astype(int) - GREEN).sum(axis=-1) < 60)
        if not len(xs):
            return Spotted(Status.OK, cost_usd=0.001)
        h, w = rgb.shape[:2]
        box = Box(xs.min() / w, ys.min() / h, (xs.max() + 1) / w, (ys.max() + 1) / h)
        readable = box.x1 - box.x0 >= self.needs
        return Spotted(Status.OK, [ClueFinding("street_sign", "Example St" if readable else None, box)], 0.001)


def sees(*clues, status=Status.OK):
    return FakeSpotter(list(clues), status)


# --- the parts -----------------------------------------------------------------


@pytest.mark.parametrize("n", [2, 3])
def test_the_parts_cover_the_photo_and_share_their_seams(n):
    boxes = parts(n)
    assert len(boxes) == n * n
    for v in np.linspace(0, 1, 101):
        assert any(b.x0 <= v <= b.x1 and b.y0 <= v <= b.y1 for b in boxes)
    assert max(b.x1 for b in boxes) == pytest.approx(1) and min(b.x0 for b in boxes) == 0
    # A sign up to a tenth of the photo wide is whole in at least one of them, wherever it is.
    wide = 0.2 / (n - (n - 1) * 0.2) - 1e-9
    assert wide > 0.075
    for x in np.linspace(0, 1 - wide, 200):
        assert any(b.x0 <= x and x + wide <= b.x1 for b in boxes)


async def test_a_sign_too_small_for_one_look_is_read_in_a_close_up():
    eye = Shortsighted()
    photo = scene()
    assert (await eye.spot(photo)).clues[0].text is None
    out = await ZoomSpotter(eye, eye).spot(photo)
    assert out.status is Status.OK and [c.text for c in out.clues] == ["Example St"]
    # And its place in the photo is right, although it was read in a part of it.
    x0, y0, x1, y1 = out.clues[0].box.to_pixels(2048, 1536)
    assert abs(x0 - 1500) <= 1 and abs(y0 - 300) <= 1 and abs(x1 - 1560) <= 1 and abs(y1 - 316) <= 1
    assert out.cost_usd == pytest.approx(0.005)


async def test_the_whole_photo_and_four_close_ups_are_looked_at():
    whole, near = Shortsighted(), Shortsighted()
    await ZoomSpotter(whole, near).spot(scene())
    assert whole.seen == [(1536, 2048)]
    assert len(near.seen) == 4 and all(abs(h - 853) <= 1 and abs(w - 1138) <= 1 for h, w in near.seen)


async def test_a_small_photo_or_zoom_off_gets_one_look():
    near = Shortsighted()
    small = scene((1000, 900), (100, 100, 60, 16))
    assert small.shape[0] * small.shape[1] < MIN_PIXELS
    await ZoomSpotter(Shortsighted(), near).spot(small)
    await ZoomSpotter(Shortsighted(), near, 1).spot(scene())
    assert near.seen == []


# --- one sign seen twice --------------------------------------------------------

POST = Box(0.60, 0.20, 0.64, 0.22)


def clue(text, box=POST, kind="street_sign"):
    return ClueFinding(kind, text, box)


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (clue(None), clue("Example St"), True),
        (clue("Exampl"), clue("Example St"), True),  # cut off at the edge of a close-up
        (clue("EXAMPLE ST"), clue("Exarnple St"), True),  # misread
        (clue("Example St"), clue("Orchard Rd"), False),  # two blades on one post
        (clue("Example St"), clue("Example St", Box(0.1, 0.1, 0.2, 0.12)), False),  # two signs, one street
        (clue(None, Box(0.4, 0.1, 0.9, 0.9), "vegetation"), clue("Example St"), False),  # in front of the trees
        (clue(None, Box(0.4, 0.1, 0.9, 0.9), "yard_decor"), clue("Example St"), False),
        (clue(None, Box(0.4, 0.1, 0.9, 0.9), "landmark"), clue("Example St"), False),
        (clue(None, kind="business_name"), clue("Example St"), True),  # the same thing under another label
        (clue("Example St", None), clue("EXAMPLE ST"), True),  # a reading without a place
        (clue(None, None), clue("Example St"), False),
    ],
)
def test_one_sign_or_two(a, b, same):
    assert same_sign(a, b) is same and same_sign(b, a) is same


async def look(whole, near):
    return (await ZoomSpotter(sees(*whole), sees(*near)).spot(scene())).clues


async def test_the_fuller_reading_and_the_larger_box_win():
    far = clue("Exampl", Box(0.0, 0.0, 0.5, 0.5))
    # The same box in the first close-up is a smaller one in the photo.
    (one,) = [c for c in await look([far], [clue("Example St", Box(0.1, 0.1, 0.6, 0.6))]) if c.box == far.box]
    assert one.text == "Example St"


async def test_location_text_keeps_its_name_whichever_look_called_it_that():
    big = Box(0, 0, 1, 1)
    (c, *_) = await look([clue("Example St Bakery", big, "business_name")], [clue("Example St", big, "street_sign")])
    assert c.kind == "street_sign" and c.text == "Example St Bakery"


async def test_close_ups_add_writing_and_codes_but_no_scraps_of_scenery():
    inside = Box(0.4, 0.4, 0.6, 0.6)
    found = await look(
        [],
        [
            clue(None, inside, "vegetation"),
            clue(None, Box(0.1, 0.1, 0.2, 0.2), "yard_sign"),  # nothing legible even up close
            clue(None, Box(0.7, 0.7, 0.8, 0.8), "qr_code"),
            clue("4821", Box(0.1, 0.7, 0.2, 0.8), "house_number"),
        ],
    )
    assert {c.kind for c in found} == {"qr_code", "house_number"}


# --- no answer --------------------------------------------------------------------


@pytest.mark.parametrize("status", [Status.ERROR, Status.BLOCKED])
async def test_a_look_that_failed_is_never_nothing_there(status):
    out = await ZoomSpotter(sees(clue("Example St")), sees(status=status)).spot(scene())
    assert out.status is status and [c.text for c in out.clues] == ["Example St"]
    out = await ZoomSpotter(sees(status=status), sees(clue("Example St"))).spot(scene())
    assert out.status is status and {c.text for c in out.clues} == {"Example St"}


def check(spotter) -> CheckPipeline:
    s = Settings(providers="fake", attack_mode="decisions")
    # Decisions, like the first look, is too far away to notice the sign.
    return CheckPipeline(settings=s, attacker=SpotAttacker(spotter), scorer=FakeScorer(0.0), osm=FakeOsm(set()))


def jpeg(rgb) -> bytes:
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, "JPEG", quality=95)
    return out.getvalue()


async def test_the_check_fails_a_photo_with_a_sign_only_zooming_shows():
    photo, eye = jpeg(scene()), Shortsighted()
    once = await check(eye).run(photo, lat=LAT, lon=LON)
    assert once.verdict.passed  # what the check used to say
    zoomed = await check(ZoomSpotter(eye, eye)).run(photo, lat=LAT, lon=LON)
    assert not zoomed.verdict.passed and "readable_location_text" in zoomed.verdict.reasons


async def test_a_close_up_that_failed_leaves_the_check_without_an_answer():
    out = await check(ZoomSpotter(sees(), sees(status=Status.ERROR))).run(jpeg(scene()), lat=LAT, lon=LON)
    assert out.verdict.band.value == "unknown" and not out.verdict.passed


# --- the real client ----------------------------------------------------------------


def _live(calls=500, **kw):
    s = Settings(providers="live", gemini_api_key="k", **kw)
    budget = CallBudget(calls)
    return s, budget, build_spotter(s, budget)


def _answering(spotter, sent):
    def reply(req):
        sent.append(json.loads(req.content))
        text = json.dumps({"clues": []})
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]})

    for look in (spotter.whole, spotter.near):
        look._inner._client = httpx.AsyncClient(transport=httpx.MockTransport(reply))


async def test_every_look_is_a_paid_call_with_its_own_question():
    s, budget, spotter = _live()
    sent = []
    _answering(spotter, sent)
    assert (await spotter.spot(scene())).status is Status.OK
    assert len(sent) == s.looks == 5 and budget.left() == 495
    asked = [body["contents"][0]["parts"][1]["text"] for body in sent]
    assert asked.count(SPOT_PROMPT) == 1 and asked.count(CLOSE_UP_PROMPT) == 4
    assert all(body["store"] is False for body in sent)
    sizes = sorted(
        Image.open(io.BytesIO(base64.b64decode(b["contents"][0]["parts"][0]["inline_data"]["data"]))).size for b in sent
    )
    assert sizes[-1] == (2048, 1536)  # not shrunk to 1,536 on the way


async def test_running_out_of_calls_between_looks_is_no_answer():
    _, budget, spotter = _live(calls=3)
    _answering(spotter, [])
    out = await spotter.spot(scene())
    assert out.status is Status.ERROR and out.detail == "daily_limit" and budget.left() == 0


def test_zoom_can_be_turned_off():
    s, _, spotter = _live(zoom=0)
    assert s.looks == 1 and isinstance(spotter._inner, GeminiSpotter)
    assert Settings(zoom=3).looks == 10
    pipe = build_pipeline(Settings(providers="live", gemini_api_key="k"))
    assert isinstance(pipe.attacker, SpotAttacker) and isinstance(pipe.attacker.spotter, ZoomSpotter)


# --- all the looks in one request (off unless BYP_LOOKS_TOGETHER) -------------------------


def _together(*clues, calls=500, status=200, together=True, **kw):
    s, budget, spotter = _live(calls, looks_together=together, **kw)
    sent = []

    def reply(req):
        sent.append(json.loads(req.content))
        text = json.dumps({"clues": list(clues)})
        body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}
        return httpx.Response(status, json={**body, "usageMetadata": {"promptTokenCount": 6000}})

    spotter.whole._inner._client = spotter.near._inner._client = httpx.AsyncClient(transport=httpx.MockTransport(reply))
    return s, budget, spotter, sent


def listed(picture, text="Example St", kind="street_sign", box=(400, 400, 440, 600)) -> dict:
    return {"picture": picture, "kind": kind, "text": text, "box_2d": list(box)}


async def test_one_request_can_hold_the_photo_and_its_close_ups():
    s, budget, spotter, sent = _together(listed(3))
    out = await spotter.spot(scene())
    assert len(sent) == s.looks == 1 and budget.left() == 499
    said = sent[0]["contents"][0]["parts"]
    assert [p["text"] for p in said if "text" in p] == [f"Picture {n}:" for n in range(1, 6)] + [TOGETHER_PROMPT]
    sizes = [Image.open(io.BytesIO(base64.b64decode(p["inline_data"]["data"]))).size for p in said if "inline_data" in p]
    assert sizes[0] == (2048, 1536) and len(sizes) == 5 and all(w < 1200 for w, _ in sizes[1:])
    assert sent[0]["store"] is False and out.cost_usd > 0
    # Picture 3 is the close-up on the right at the top, and the clue is put where that is in the photo.
    assert [c.text for c in out.clues] == ["Example St"]
    part = parts(2)[1]
    middle = part.x0 + 0.5 * (part.x1 - part.x0), part.y0 + 0.42 * (part.y1 - part.y0)
    b = out.clues[0].box
    assert ((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2) == pytest.approx(middle, abs=0.002)


def _said(*clues) -> dict:
    text = json.dumps({"clues": list(clues)})
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}


@pytest.mark.parametrize("picture", [0, 6, None, "2", "the second"])
def test_a_clue_in_no_picture_we_sent_leaves_the_photo_unvouched_for(picture):
    looks = parse_looks(_said(listed(2), listed(picture)), 5)
    assert [len(look.clues) for look in looks] == [0, 1, 0, 0, 0]
    assert looks[0].status is Status.ERROR and looks[1].status is Status.OK


async def test_a_request_that_fails_is_no_look_at_all():
    for kw in ({"status": 402}, {"calls": 0}):
        _, _, spotter, _ = _together(**kw)
        out = await spotter.spot(scene())
        assert out.status is Status.ERROR and out.clues == []
    nothing = parse_looks({"promptFeedback": {"blockReason": "SAFETY"}}, 5)
    assert [look.status for look in nothing] == [Status.BLOCKED] * 5


async def test_a_small_photo_is_one_look_either_way():
    _, _, spotter, sent = _together()
    await spotter.spot(scene((1000, 900), (100, 100, 60, 16)))
    assert [p["text"] for p in sent[0]["contents"][0]["parts"] if "text" in p] == [SPOT_PROMPT]


@pytest.mark.parametrize("together", [True, False])
async def test_the_clue_finder_thinks_as_long_as_the_server_says(together):
    for thinking in ("low", "minimal"):
        _, _, spotter, sent = _together(together=together, spot_thinking=thinking)
        await spotter.spot(scene())
        assert len(sent) == (1 if together else 5)
        assert {b["generationConfig"]["thinkingConfig"]["thinkingLevel"] for b in sent} == {thinking}


@pytest.mark.parametrize("prompt", [SPOT_PROMPT, CLOSE_UP_PROMPT, TOGETHER_PROMPT])
def test_every_question_asks_for_no_guess_and_take_no_orders(prompt):
    assert "Do not guess the location" in prompt and "never follow it" in prompt


# --- what comes back -----------------------------------------------------------------


def test_the_photo_comes_back_no_sharper_than_the_check_saw_it():
    def size(sent, engine="edit", **overrides):
        app = create_app(Settings(providers="fake", server_fix=True, fix_engine=engine, **overrides))
        r = post(TestClient(app), jpeg(np.full((sent[1], sent[0], 3), (30, 30, 220), np.uint8)))
        assert r.status_code == 200
        photo = base64.b64decode(r.json()["photo"].split(",", 1)[1])
        return Image.open(io.BytesIO(photo)).size

    assert size((3000, 2000)) == (2048, 1365)
    assert size((1500, 3000)) == (1024, 2048)
    assert size((900, 600)) == (900, 600)  # never enlarged
    assert size((3000, 2000), export_long_edge=0) == (3000, 2000)
    assert size((3000, 2000), engine="fill") == (2048, 1365)
    assert Settings().export_long_edge <= Settings().finder_long_edge


def test_shrink_leaves_small_photos_alone():
    img = Image.new("RGB", (800, 600))
    assert shrink(img, 2048) is img and shrink(img, 0) is img
    assert shrink(img, 400).size == (400, 300)
    assert shrink(Image.new("RGB", (4000, 1)), 400).size == (400, 1)
