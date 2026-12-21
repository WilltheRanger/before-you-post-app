"""The fix step: find, fill, attack again. Synthetic images and fakes only."""

import base64
import importlib.util
import io
import json
import logging
import random

import numpy as np
import pytest
from byp.app import create_app
from byp.config import Settings
from byp.fix.fill import AutoFiller, PlainFiller, add_grain, box_mask, default_filler
from byp.fix.flow import FixPipeline
from byp.fix.onnx_fill import LamaFiller, MiganFiller
from byp.fix.regions import Region, classify_text, merge
from byp.fix.standins import fake_house_number, fake_street_name, text_colour
from byp.images import Box
from byp.metadata import scan_hidden_data
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Guess, Status
from byp.providers.fake import FakeOsm, FakeScorer
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from .conftest import make_jpeg
from .test_metadata import tagged_photo

LAT, LON = 10.0001, -140.3102
FORM = {"lat": str(LAT), "lon": str(LON), "consent": "true", "consent_original": "true", "age_18_plus": "true"}
FAR = [Guess(LAT + 5, LON)]
SIGN, NUMBER = Box(0.1, 0.1, 0.4, 0.2), Box(0.6, 0.5, 0.7, 0.6)


def client(**overrides) -> TestClient:
    return TestClient(create_app(Settings(providers="fake", server_fix=True, fix_engine="fill", **overrides)))


def post(c, img: bytes, **form):
    return c.post("/v1/fix", files={"image": ("p.jpg", img, "image/jpeg")}, data={**FORM, **form})


def photo_of(body) -> bytes:
    head, data = body["photo"].split(",", 1)
    assert head == "data:image/jpeg;base64"
    return base64.b64decode(data)


class ListFinder:
    """Reports each region until its spot has been filled."""

    name = "list"

    def __init__(self, regions):
        self.regions = regions

    def find(self, rgb):
        h, w = rgb.shape[:2]
        out = []
        for r in self.regions:
            x0, y0, x1, y1 = r.box.to_pixels(w, h)
            if rgb[y0:y1, x0:x1].std() > 20:
                out.append(r)
        return out


class SequenceAttacker:
    name = "sequence"

    def __init__(self, results):
        self.results, self.calls = results, 0

    async def attack(self, image_jpeg, *, ocr_texts):
        self.calls += 1
        return self.results[min(self.calls, len(self.results)) - 1]


def busy_photo(boxes, size=(640, 480)) -> bytes:
    """A flat grey photo with a noisy patch in each box."""
    a = np.full((size[1], size[0], 3), 128, np.uint8)
    rng = np.random.default_rng(0)
    for b in boxes:
        x0, y0, x1, y1 = b.to_pixels(*size)
        a[y0:y1, x0:x1] = rng.integers(0, 2, (y1 - y0, x1 - x0, 1)) * 255
    out = io.BytesIO()
    Image.fromarray(a).save(out, "PNG")
    return out.getvalue()


def fixer(regions, attacks, osm=None, **overrides) -> FixPipeline:
    # The fix mechanics are driven by scripted location guesses, which only the old "flash" mode reads.
    overrides.setdefault("attack_mode", "flash")
    s = Settings(providers="fake", **overrides)
    check = CheckPipeline(settings=s, attacker=SequenceAttacker(attacks), scorer=FakeScorer(0.0), osm=osm or FakeOsm())
    return FixPipeline(
        settings=s, check=check, finders=[ListFinder(regions)], filler=PlainFiller(), rng=random.Random(1)
    )


# --- endpoint ------------------------------------------------------------


def test_one_photo_end_to_end():
    body = post(client(), tagged_photo(color=(220, 30, 30)), compare="true").json()
    assert body["before"] == {"band": "block"}
    assert body["after"]["band"] == "far" and body["after"]["passed"] is True
    assert [f["kind"] for f in body["fixes"]] == ["house_number", "street_sign"]
    assert {h["kind"] for h in body["hidden_data"]} >= {"gps", "device"}
    fixed = photo_of(body)
    assert scan_hidden_data(fixed) == [] and body["after"]["hidden_data"] == []
    with Image.open(io.BytesIO(fixed)) as img:
        assert img.size == (640, 480) and not img.info.get("exif")


def test_response_never_contains_guess_location_or_clue_text():
    body = post(client(), make_jpeg((220, 30, 30), seed=1), compare="true").json()
    assert set(body) == {
        "request_id", "photo", "hidden_data", "fixes", "not_fixed", "before", "after", "timings_ms",
    }
    assert set(body["after"]) == {
        "band", "passed", "reasons", "clues", "checklist_hits", "hidden_data", "near_chance", "tested_against",
        "timings_ms",
    }
    body.pop("photo")
    blob = json.dumps(body)
    for needle in ("Test Street", "1234", "10.0", "-140.3", "closest"):
        assert needle not in blob


def test_can_be_turned_off():
    assert Settings().server_fix is True  # the owner chose server-side fixing (Dec 20)
    off = Settings(providers="fake", server_fix=False)
    assert post(TestClient(create_app(off)), make_jpeg()).status_code == 404


@pytest.mark.parametrize(
    "form,code", [({"consent": "false"}, 400), ({"consent_original": "false"}, 400), ({"age_18_plus": "false"}, 403)]
)
def test_consent_and_age_are_required(form, code):
    assert post(client(), make_jpeg(seed=2), **form).status_code == code


def test_fix_shares_the_weekly_photo_limit_with_check():
    c = client()
    img = make_jpeg((30, 30, 220), seed=3)
    assert post(c, img, compare="true").status_code == 200  # a before and after are one result
    checks = [c.post("/v1/check", files={"image": ("p.jpg", img, "image/jpeg")}, data=FORM) for _ in range(2)]
    assert [r.status_code for r in checks] == [200, 429]


def test_spend_limit_counts_every_possible_round():
    assert post(client(daily_spend_limit_usd=0.025), make_jpeg(seed=4)).status_code == 503


def test_fix_logs_nothing_private(caplog):
    caplog.set_level(logging.DEBUG)
    assert post(client(), make_jpeg((220, 30, 30), seed=5)).status_code == 200
    assert "fix rid=" in caplog.text
    for needle in (f"{LAT}", f"{LON}", "10.000", "-140.31", "Test Street"):
        assert needle not in caplog.text


# --- the loop ------------------------------------------------------------


async def test_only_the_clue_changes():
    data = busy_photo([SIGN])
    out = await fixer([Region("street_sign", SIGN, "Example Street")], [AttackResult(Status.OK, FAR)]).run(
        data, lat=LAT, lon=LON
    )
    assert out.after.verdict.passed and out.rounds == 1
    before = np.asarray(Image.open(io.BytesIO(data))).astype(int)
    after = np.asarray(Image.open(io.BytesIO(out.photo))).astype(int)
    outside = ~box_mask(480, 640, SIGN, 0.4)
    assert np.abs(before - after)[outside].max() <= 8  # JPEG only
    x0, y0, x1, y1 = SIGN.to_pixels(640, 480)
    assert after[y0:y1, x0:x1].std() < 10


async def test_second_round_fixes_what_the_attacker_points_at():
    found = AttackResult(Status.OK, FAR, [ClueFinding("house_number", "4821", NUMBER)])
    f = fixer([], [found, AttackResult(Status.OK, FAR)])
    out = await f.run(busy_photo([NUMBER]), lat=LAT, lon=LON)
    assert out.rounds == 2 and out.after.verdict.passed
    assert [(x.kind, x.action) for x in out.fixes] == [("house_number", "filled")]


async def test_refills_what_it_can_still_read_before_paying_for_a_check():
    f = fixer([Region("street_sign", SIGN, "Example Street")], [AttackResult(Status.OK, FAR)])
    wide = box_mask(480, 640, SIGN, 0.35).sum()
    # A tool that only works once it's told to go wider.
    f.filler.fill = lambda rgb, mask: PlainFiller().fill(rgb, mask) if mask.sum() >= wide else rgb.copy()
    out = await f.run(busy_photo([SIGN]), lat=LAT, lon=LON)
    assert out.after.verdict.passed and f.check.attacker.calls == 1


async def test_stops_after_two_extra_rounds_and_says_it_failed():
    attacks = [
        AttackResult(Status.OK, FAR, [ClueFinding("house_number", "4821", Box(x, 0.5, x + 0.05, 0.55))])
        for x in (0.1, 0.3, 0.5, 0.7, 0.9)
    ]
    f = fixer([], attacks)
    out = await f.run(busy_photo([]), lat=LAT, lon=LON)
    assert out.rounds == 3 and f.check.attacker.calls == 3
    assert not out.after.verdict.passed


async def test_refusal_is_unknown_and_not_retried():
    f = fixer([], [AttackResult(Status.REFUSED)])
    out = await f.run(busy_photo([]), lat=LAT, lon=LON)
    assert out.rounds == 1 and out.after.verdict.band.value == "unknown" and not out.after.verdict.passed


async def test_scene_and_oversized_clues_are_reported_not_edited():
    clues = [
        ClueFinding("skyline", None, Box(0.0, 0.0, 1.0, 0.3)),
        ClueFinding("business_name", "Big Sign", Box(0.0, 0.3, 0.9, 0.9)),
    ]
    near = AttackResult(Status.OK, [Guess(LAT, LON)], clues)
    out = await fixer([], [near]).run(busy_photo([]), lat=LAT, lon=LON)
    assert {(n.kind, n.reason) for n in out.not_fixed} == {
        ("skyline", "part_of_the_scene"), ("business_name", "too_big"),
    }
    assert out.fixes == [] and not out.after.verdict.passed


async def test_ordinary_words_are_left_alone_unless_the_map_knows_them():
    regions = [Region("business_name", SIGN, "Corner Cafe"), Region("business_name", NUMBER, "Hello There")]
    out = await fixer(regions, [AttackResult(Status.OK, FAR)], osm=FakeOsm({"corner cafe"})).run(
        busy_photo([SIGN, NUMBER]), lat=LAT, lon=LON
    )
    assert [f.box for f in out.fixes] == [SIGN]


# --- stand-ins -----------------------------------------------------------


async def test_stand_ins_are_off_by_default_and_written_after_a_pass():
    regions = [Region("house_number", NUMBER, "4821"), Region("street_sign", SIGN, "Example Street")]
    data = busy_photo([SIGN, NUMBER])
    off = await fixer(regions, [AttackResult(Status.OK, FAR)]).run(data, lat=LAT, lon=LON)
    assert {f.action for f in off.fixes} == {"filled"}

    # ListFinder calls *any* contrast the original address. The original is
    # black/white random noise. For the successful case, model a reader that
    # sees that patch but cannot read the new lettering.
    class NoiseFinder:
        def find(self, rgb):
            h, w = rgb.shape[:2]
            found = []
            for region in regions:
                l, t, r, b = region.box.to_pixels(w, h)
                if rgb[t:b, l:r].std() > 100:
                    found.append(region)
            return found

    pipeline = fixer(regions, [AttackResult(Status.OK, FAR)], standins=True)
    pipeline.finders = [NoiseFinder()]
    on = await pipeline.run(data, lat=LAT, lon=LON)
    assert {f.action for f in on.fixes} == {"swapped"}
    assert on.photo != off.photo and scan_hidden_data(on.photo) == []

    readable = await fixer(regions, [AttackResult(Status.OK, FAR)], standins=True).run(data, lat=LAT, lon=LON)
    assert readable.photo == off.photo and {f.action for f in readable.fixes} == {"filled"}


def test_fake_house_number_is_never_the_real_one():
    rng = random.Random(0)
    fakes = {fake_house_number("12", rng) for _ in range(500)}
    assert "12" not in fakes and all(len(f) == 2 for f in fakes)


@pytest.mark.parametrize("near,ok", [("none", True), ("all", False), ("unreachable", False)])
async def test_fake_street_needs_the_map_to_say_it_does_not_exist(near, ok):
    class Osm:
        async def streets_near(self, names, lat, lon, radius_m):
            assert radius_m > 40_000  # 25 miles
            return {"none": set(), "all": set(names), "unreachable": None}[near]

    assert (await fake_street_name(Osm(), LAT, LON, random.Random(0)) is not None) is ok


def test_text_colour_ignores_the_background():
    sign = np.full((40, 120, 3), (20, 110, 60), np.uint8)
    blank = sign.copy()
    sign[10:30, 20:40] = 250
    assert text_colour(sign, blank) == (250, 250, 250)


# --- parts ---------------------------------------------------------------


@pytest.mark.parametrize(
    "text,kind",
    [
        ("4821", "house_number"),
        ("Example Street", "street_sign"),
        ("N Example Ave", "street_sign"),
        ("77 Example Rd", "map_or_address_text"),
        ("555 010 0199", "map_or_address_text"),
        ("example.com", "map_or_address_text"),
        ("Corner Cafe", "business_name"),
        ("Street", "business_name"),
    ],
)
def test_classify_text(text, kind):
    assert classify_text(text) == kind


def test_merge_keeps_location_text_and_small_clues_inside_scenes():
    out = merge(
        [
            Region("landmark", Box(0, 0, 1, 1)),
            Region("business_name", SIGN, "Example Street"),
            Region("street_sign", SIGN, "Example Street"),
        ]
    )
    assert {r.kind for r in out} == {"landmark", "street_sign"}


def test_plate_read_as_plain_words_is_still_a_plate():
    words, plate = Region("business_name", SIGN, "8ABC123"), Region("license_plate", SIGN)
    assert merge([words, plate]) == merge([plate, words]) == [plate]


def test_plain_fill_keeps_nothing_of_the_clue():
    a = np.full((100, 200, 3), 90, np.uint8)
    mask = box_mask(100, 200, Box(0.3, 0.3, 0.6, 0.6))
    b = a.copy()
    b[mask] = 255
    assert np.array_equal(PlainFiller().fill(a, mask), PlainFiller().fill(b, mask))


def test_grain_matches_the_surroundings():
    rng = np.random.default_rng(0)
    noisy = np.clip(128 + rng.normal(0, 6, (200, 200, 1)).repeat(3, 2), 0, 255).astype(np.uint8)
    mask = box_mask(200, 200, Box(0.3, 0.3, 0.7, 0.7))
    flat = noisy.copy()
    flat[mask] = 128
    out = add_grain(flat, noisy, mask, rng)
    assert out[mask].std() == pytest.approx(6, abs=1.5)
    assert np.array_equal(out[~mask], noisy[~mask])


class StubSession:
    """Checks what the models are fed, then returns mid grey."""

    def __init__(self, kind):
        self.kind = kind

    def run(self, _names, feed):
        img, mask = feed["image"], feed["mask"]
        if self.kind == "migan":
            assert img.dtype == np.uint8 and set(np.unique(mask)) == {0, 255}
            assert img.max() < 200  # the clue's white never gets in
            return [np.full_like(img, 100)]
        assert img.shape == (1, 3, 512, 512) and img.dtype == np.float32 and img.max() < 0.8
        return [np.full_like(img, 100.0)]


@pytest.mark.parametrize("kind,cls", [("migan", MiganFiller), ("lama", LamaFiller)])
@pytest.mark.parametrize("box", [Box(0.4, 0.4, 0.6, 0.6), Box(0.0, 0.0, 0.2, 0.2), Box(0.85, 0.9, 1.0, 1.0)])
def test_model_fill_changes_only_the_clue_and_never_sees_it(kind, cls, box):
    a = np.full((300, 500, 3), 60, np.uint8)
    mask = box_mask(300, 500, box)
    a[mask] = 255
    out = cls(session=StubSession(kind)).fill(a, mask)
    assert (out[mask] == 100).all() and (out[~mask] == 60).all()


def test_default_filler_is_the_best_one_installed():
    assert default_filler("") == "opencv"
    assert default_filler("models/lama_fp32.onnx") == "lama"
    assert default_filler("models/migan_pipeline_v2.onnx") == "migan"


def test_auto_fill_picks_by_surface():
    class Tag:
        def __init__(self, name):
            self.name, self.used = name, 0

        def fill(self, rgb, mask):
            self.used += 1
            return rgb

    flat, textured = Tag("opencv"), Tag("lama")
    auto = AutoFiller(flat, textured)
    mask = box_mask(100, 100, Box(0.3, 0.3, 0.6, 0.6))
    auto.fill(np.full((100, 100, 3), 80, np.uint8), mask)
    stripes = np.zeros((100, 100, 3), np.uint8)
    stripes[::4] = 200
    auto.fill(stripes, mask)
    assert (flat.used, textured.used) == (1, 1) and auto.name == "lama"


def _draw(text: str) -> np.ndarray:
    img = Image.new("RGB", (900, 600), (150, 120, 100))
    ImageDraw.Draw(img).text((450, 300), text, font=ImageFont.load_default(size=80), fill="white", anchor="mm")
    return np.asarray(img)


@pytest.mark.skipif(importlib.util.find_spec("rapidocr") is None, reason="needs the fix extra")
def test_real_text_finder_reads_a_sign_and_nothing_after_the_fill(caplog):
    from byp.fix.finders import TextFinder

    caplog.set_level(logging.DEBUG)
    rgb = _draw("Example Street")
    finder = TextFinder()
    found = finder.find(rgb)
    assert [r.kind for r in found] == ["street_sign"]
    filled = PlainFiller().fill(rgb, box_mask(600, 900, found[0].box))
    assert finder.find(filled) == []
    assert "Example" not in caplog.text


@pytest.mark.skipif(importlib.util.find_spec("zxingcpp") is None, reason="needs the fix extra")
@pytest.mark.parametrize("fmt,kind", [("PDF417", "boarding_pass"), ("QRCode", "qr_code")])
def test_real_barcode_is_found_and_gone_after_the_fill(fmt, kind):
    import zxingcpp
    from byp.fix.finders import BarcodeFinder

    code = np.asarray(zxingcpp.create_barcode("M1TEST", getattr(zxingcpp.BarcodeFormat, fmt)).to_image(scale=4))
    rgb = np.full((500, 900, 3), 255, np.uint8)
    rgb[100 : 100 + code.shape[0], 100 : 100 + code.shape[1]] = code.reshape(*code.shape[:2], -1)[..., :1]
    (r,) = BarcodeFinder().find(rgb)
    assert r.kind == kind and r.text is None
    assert BarcodeFinder().find(PlainFiller().fill(rgb, box_mask(500, 900, r.box))) == []
