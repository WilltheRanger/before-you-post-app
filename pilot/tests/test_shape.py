"""No image edit is lost for a reason that has nothing to do with the photo: the shape of its crop, or a
service that is busy for a moment. Offline, with a stand-in for Google that knows its fourteen shapes only."""

import base64
import io
import json
import random
import re

import httpx
import numpy as np
import pytest
from byp.config import Settings
from byp.fix.edit_loop import EditLoop
from byp.fix.shape import SHAPES, Frame, shape_of
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.ask import ask
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.editor import NanoBananaEditor
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import EditStep, FakePlanner
from byp.providers.spotter import FakeSpotter
from PIL import Image, ImageDraw

from .conftest import make_jpeg
from .test_edit_loop import LAT, LON, SequenceAttacker

BLUE = (20, 20, 250)


class Google:
    """First answers with ``before``. Then it paints the boxes it is told about, and gives back a picture in
    the shape it is asked for, or else in the nearest one it knows."""

    def __init__(self, *before):
        self.before, self.calls, self.asked = list(before), 0, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.before:
            answer = self.before.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        body = json.loads(request.content)
        picture, words = body["contents"][0]["parts"]
        im = Image.open(io.BytesIO(base64.b64decode(picture["inline_data"]["data"])))
        w, h = im.size
        shape = body["generationConfig"].get("imageConfig", {}).get("aspectRatio")
        self.asked.append((shape, w / h))
        draw = ImageDraw.Draw(im)
        for box in re.findall(r"^\d+\. \[(\d+), (\d+), (\d+), (\d+)\]", words["text"], re.M):
            y0, x0, y1, x1 = (int(v) / 1000 for v in box)
            draw.rectangle((x0 * w, y0 * h, x1 * w, y1 * h), fill=BLUE)
        ratio = SHAPES[shape] if shape else min(SHAPES.values(), key=lambda r: max(w / h / r, h * r / w))
        wide = round((1024 * 1024 * ratio) ** 0.5)
        buf = io.BytesIO()
        im.resize((wide, round(wide / ratio))).save(buf, "JPEG", quality=95)
        part = {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [part]}}]})

    def editor(self) -> NanoBananaEditor:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self))
        return NanoBananaEditor(api_key="k", model="m", client=client)


def slope(w: int, h: int) -> np.ndarray:
    """A photo in which every place looks different from the next, and nothing has a hard edge."""
    x, y = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    return np.stack([60 + 120 * x, 60 + 120 * y, 160 - 60 * x], axis=2).astype(np.uint8)


# --- the shape of a crop ----------------------------------------------------


def crops(n: int):
    """Crops of any size anywhere in photos of any shape. Every third one is nearly all of its photo."""
    rng = random.Random(1)
    for i in range(n):
        w, h = rng.randint(400, 2048), rng.randint(400, 2048)
        room = 30 if i % 3 == 0 else 10**6
        x0, y0 = rng.randint(0, min(room, w - 200)), rng.randint(0, min(room, h - 200))
        yield (x0, y0, rng.randint(max(x0 + 200, w - room), w), rng.randint(max(y0 + 200, h - room), h)), w, h


def test_every_crop_gets_a_shape_the_model_can_return():
    for at, w, h in crops(2000):
        f = Frame.around(at, w, h)
        assert shape_of(f.x1 - f.x0, f.y1 - f.y0)
        x0, y0, x1, y1 = f.inside
        assert 0 <= x0 <= at[0] and 0 <= y0 <= at[1] and at[2] <= x1 <= w and at[3] <= y1 <= h


def test_a_crop_leaves_the_photo_only_when_no_shape_fits_in_it():
    seen = set()
    for at, w, h in crops(2000):
        f = Frame.around(at, w, h)
        sizes = [(max(at[2] - at[0], (at[3] - at[1]) * r), r) for r in SHAPES.values()]
        fits = any(wide <= w - 2 and wide / r <= h - 2 for wide, r in sizes)
        outside = f.inside != (f.x0, f.y0, f.x1, f.y1)
        assert not (fits and outside)
        seen.add(outside)
    assert seen == {True, False}


@pytest.mark.parametrize("size", [(1000, 750), (1000, 460), (460, 1000)])
def test_what_was_added_past_the_edge_is_cut_off_again(size):
    photo = slope(*size)
    f = Frame.around((0, 0, *size), *size)
    crop = f.cut(photo)
    assert shape_of(crop.shape[1], crop.shape[0]) and (crop.shape == photo.shape) == (size == (1000, 750))
    assert np.array_equal(f.trim(crop), photo) and f.inside == (0, 0, *size)


@pytest.mark.parametrize("size", [(1600, 1200), (1500, 700), (720, 1640)])
async def test_every_edit_comes_back_and_lands_on_its_clue(size):
    # A sign in each corner, one in the middle, and trees that take up most of the photo.
    spots = [Box(x, y, x + 0.09, y + 0.05) for x, y in [(0.02, 0.03), (0.88, 0.04), (0.45, 0.5), (0.03, 0.9), (0.87, 0.91)]]
    trees = Box(0.05, 0.15, 0.95, 0.42)
    clues = [ClueFinding("yard_sign", "SAMPLE", b) for b in spots] + [ClueFinding("vegetation", "", trees)]
    photo, google = slope(*size), Google()
    s = Settings(providers="fake", edit_grid=0, edit_max_area=0.6)
    check = CheckPipeline(settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(), osm=FakeOsm(set()))
    lp = EditLoop(settings=s, check=check, planner=FakePlanner(), editor=google.editor(), spotter=FakeSpotter(clues))
    buf = io.BytesIO()
    Image.fromarray(photo).save(buf, "JPEG", quality=98)
    out = await lp.run(buf.getvalue(), lat=LAT, lon=LON, level="strong")

    assert google.asked and all(shape and abs(ratio / SHAPES[shape] - 1) < 0.01 for shape, ratio in google.asked)
    assert out.made_plain == 0 and len(out.fixes) == len(clues)
    fixed = np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")).astype(int)
    h, w = fixed.shape[:2]
    far = np.ones((h, w), bool)
    for b in (*spots, trees):
        x0, y0, x1, y1 = b.to_pixels(w, h)
        assert np.abs(fixed[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4] - BLUE).mean() < 8
        far[max(0, y0 - 60) : y1 + 60, max(0, x0 - 60) : x1 + 60] = False
    assert np.abs(fixed - photo)[far].mean() < 2


# --- a busy service ------------------------------------------------------------

STEP = [EditStep("yard_sign", Box(0.4, 0.4, 0.6, 0.6), "blank", 1.0)]
QUOTA = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo"}]}}


def quota(delay: str) -> httpx.Response:
    body = json.loads(json.dumps(QUOTA))
    body["error"]["details"][0]["retryDelay"] = delay
    return httpx.Response(429, json=body)


@pytest.fixture
def waited(monkeypatch):
    waits: list[float] = []

    async def sleep(s):
        waits.append(s)

    monkeypatch.setattr("byp.providers.ask.asyncio.sleep", sleep)
    monkeypatch.setattr("byp.providers.ask.random.uniform", lambda a, b: a)
    return waits


@pytest.mark.parametrize(
    ("busy", "waits"),
    [
        ([httpx.Response(503)], [2]),
        ([httpx.ConnectError("x"), httpx.RemoteProtocolError("x")], [2, 5]),
        ([httpx.Response(503), httpx.Response(429), httpx.Response(500)], [2, 5, 12]),
        ([quota("8.5s"), quota("8.5s")], [8.5, 8.5]),
        ([quota("41s")], [20]),
        ([quota("soon"), httpx.Response(429, json={"error": "busy"}), httpx.Response(429, json=[1])], [2, 5, 12]),
    ],
)
async def test_an_edit_waits_while_google_is_busy(waited, busy, waits):
    google = Google(*busy)
    out = await google.editor().edit(slope(800, 600), STEP, None)
    assert out.status is Status.OK and google.calls == len(busy) + 1 and waited == waits


@pytest.mark.parametrize(
    ("answer", "calls", "detail"),
    [
        (lambda: httpx.Response(503), 4, "http_503"),
        (lambda: httpx.ConnectError("x"), 4, "ConnectError"),
        (lambda: quota("7200s"), 1, "http_429"),  # the limit per day
        (lambda: httpx.ReadTimeout("x"), 1, "ReadTimeout"),  # may have been billed, and took two minutes
        (lambda: httpx.Response(402), 1, "http_402"),
        (lambda: httpx.Response(400), 1, "http_400"),
    ],
)
async def test_an_edit_gives_up_when_waiting_does_not_help(waited, answer, calls, detail):
    google = Google(*(answer() for _ in range(9)))
    out = await google.editor().edit(slope(800, 600), STEP, None)
    assert (out.status, out.detail, google.calls) == (Status.ERROR, detail, calls)


async def test_a_lost_edit_leaves_its_reason_in_the_log(caplog):
    s = Settings(providers="fake")
    check = CheckPipeline(settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(), osm=FakeOsm(set()))
    clues = [ClueFinding("yard_sign", "PRIVATE WORDS", Box(0.4, 0.4, 0.6, 0.6))]
    google = Google(*(httpx.Response(400, json={"error": {"message": "PRIVATE WORDS"}}) for _ in range(9)))
    lp = EditLoop(settings=s, check=check, planner=FakePlanner(), editor=google.editor(), spotter=FakeSpotter(clues))
    with caplog.at_level("INFO", logger="byp"):
        out = await lp.run(make_jpeg(size=(800, 600)), lat=LAT, lon=LON)
    assert out.stopped == "editor_error" and "edit lost=http_400" in caplog.text and "PRIVATE" not in caplog.text


async def test_edits_turned_down_together_come_back_apart(monkeypatch):
    waits = []

    async def sleep(s):
        waits.append(s)

    monkeypatch.setattr("byp.providers.ask.asyncio.sleep", sleep)
    for _ in range(20):
        await Google(httpx.Response(429)).editor().edit(slope(80, 60), STEP, None)
    assert all(2 <= s <= 3 for s in waits) and max(waits) - min(waits) > 0.2


async def test_a_check_does_not_wait_for_a_limit_per_day(waited):
    google = Google(quota("7200s"))
    async with httpx.AsyncClient(transport=httpx.MockTransport(google)) as client:
        assert (await ask(client, "https://x.test", {}, "k")).status_code == 429
    assert google.calls == 1 and waited == []
