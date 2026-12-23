"""The check gets our made-up signs without their writing, and everything else as it is in the photo."""

import importlib.util
import io
from pathlib import Path

import numpy as np
import pytest
from byp.fix.bare import bare
from byp.fix.edit_loop import EditLoop
from byp.fix.regions import Region
from byp.images import Box
from byp.providers.base import AttackResult, ClueFinding, Status
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .test_cost import CLEAN, SIGN, STREET, Asked

W, H = 600, 400
BLADE = Box(0.2, 0.35, 0.8, 0.65)
GREEN, WHITE, WALL = (10, 90, 75), (232, 238, 236), (120, 110, 100)


def picture(*rows, plate=GREEN, ink=WHITE, border=(150, 170, 165), narrow=1.0) -> np.ndarray:
    """A sign on a rough wall, with these rows of writing on it."""
    wall = np.random.default_rng(3).normal(0, 12, (H, W, 1)) + np.array(WALL)
    img = Image.fromarray(np.clip(wall, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1))
    x0, y0, x1, y1 = BLADE.to_pixels(W, H)
    draw = ImageDraw.Draw(img)
    draw.rectangle((x0, y0, x1, y1), fill=plate, outline=border, width=4)
    size = 60 // len(rows)
    for i, text in enumerate(rows):
        word = Image.new("L", (400, size * 2), 0)
        ImageDraw.Draw(word).text((200, size), text, 255, ImageFont.load_default(size), anchor="mm")
        word = word.resize((round(400 * narrow), size * 2), Image.LANCZOS)
        middle = y0 + (y1 - y0) * (i + 1) // (len(rows) + 1)
        img.paste(Image.new("RGB", word.size, ink), ((x0 + x1 - word.width) // 2, middle - size), word)
    return np.asarray(img)


class Eyes:
    """Reads what is painted in one colour, a line for each row of letters that aren't too narrow for it."""

    def __init__(self, *texts, ink=WHITE, least=0.0):
        self.texts, self.ink, self.least, self.looks = texts, np.array(ink), least, 0

    def __call__(self, rgb):
        self.looks += 1
        h, w = rgb.shape[:2]
        letters = np.abs(rgb.astype(int) - self.ink).max(axis=2) < 40
        full = np.flatnonzero(letters.sum(axis=1) > 2)
        out = []
        for row in np.split(full, np.flatnonzero(np.diff(full) > 3) + 1):
            if len(row) <= 6 or not self.texts:
                continue
            cols = np.flatnonzero(letters[row[0] : row[-1] + 1].any(axis=0))
            if len(cols) < self.least * len(row):
                continue
            x0, x1, y0, y1 = cols[0] / w, (cols[-1] + 1) / w, row[0] / h, (row[-1] + 1) / h
            corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
            out.append(Region("text", Box(x0, y0, x1, y1), self.texts[int((y0 + y1) / 2 * len(self.texts))], corners))
        return out


def opened(jpeg: bytes) -> np.ndarray:
    return np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB")).astype(int)


def plate_part(rgb, pad=8):
    x0, y0, x1, y1 = BLADE.to_pixels(W, H)
    return rgb[y0 + pad : y1 - pad, x0 + pad : x1 - pad].astype(int)


@pytest.mark.parametrize(
    ("plate", "ink"),
    [(GREEN, WHITE), ((225, 225, 220), (40, 45, 60)), ((190, 130, 50), (120, 75, 20))],
    ids=["white on green", "dark on white", "brass"],
)
def test_our_writing_comes_off_and_the_plate_stays(plate, ink):
    signed = picture("RIVER ST", plate=plate, ink=ink)
    clean, done = bare(signed, {BLADE: ("River St", "")}, Eyes("RIVER ST", ink=ink))
    assert done == {BLADE}
    assert np.abs(plate_part(clean) - plate).max() <= 12, "a trace of the letters is left"
    x0, y0, x1, y1 = BLADE.to_pixels(W, H)
    around = np.ones((H, W), bool)
    around[y0 + 4 : y1 - 3, x0 + 4 : x1 - 3] = False
    assert (clean[around] == signed[around]).all()  # no rectangle: the border and the wall are the photo's own
    assert (signed != picture("RIVER ST", plate=plate, ink=ink)).sum() == 0  # and what the user gets isn't touched


def test_letters_that_only_the_light_shows_come_off_too():
    """Raised brass digits have the colour of their plate."""
    brass = (190, 130, 50)
    flat = Image.fromarray(picture("5746", plate=brass, ink=(235, 185, 110)))
    dark = Image.fromarray(picture("5746", plate=brass, ink=(110, 65, 15)))
    face = Image.fromarray(picture("5746", plate=brass, ink=brass))
    raised = np.asarray(flat).copy()
    letter = lambda im: np.abs(np.asarray(im).astype(int) - brass).max(axis=2) > 30  # noqa: E731
    shade, shine = np.roll(letter(dark), (3, 3), (0, 1)), letter(flat)
    x0, y0, x1, y1 = BLADE.to_pixels(W, H)
    inside = np.zeros((H, W), bool)
    inside[y0 + 6 : y1 - 5, x0 + 6 : x1 - 5] = True
    raised[:] = np.asarray(face)
    raised[inside & shade] = (110, 65, 15)
    raised[inside & np.roll(shine, (-3, -3), (0, 1)) & ~shade] = (235, 185, 110)
    raised[inside & shine] = brass

    class Edges(Eyes):
        def __call__(self, rgb):
            self.looks += 1
            h, w = rgb.shape[:2]
            part = rgb[round(0.35 * h) : round(0.65 * h), round(0.3 * w) : round(0.7 * w)].astype(int)
            if part.std(axis=(0, 1)).max() < 12:
                return []
            box = Box(0.28, 0.25, 0.72, 0.75)
            corners = ((box.x0, box.y0), (box.x1, box.y0), (box.x1, box.y1), (box.x0, box.y1))
            return [Region("text", box, "5746", corners)]

    clean, done = bare(raised, {BLADE: ("5746",)}, Edges())
    assert done == {BLADE}
    x0, y0, x1, y1 = (round(v) for v in (0.35 * W, 0.42 * H, 0.65 * W, 0.58 * H))
    assert np.abs(clean[y0:y1, x0:x1].astype(int) - brass).max() < 30 < np.abs(raised[y0:y1, x0:x1].astype(int) - brass).max()


def test_what_is_left_of_the_real_sign_stays_for_the_check_to_see():
    signed = picture("RIVER ST", "WRENFIELD")
    clean, done = bare(signed, {BLADE: ("River St", "Oak Dr")}, Eyes("RIVER ST", "WRENFIELD"))
    assert done == {BLADE}
    half = H // 2 + 4  # the second row is below this
    top, below = plate_part(clean[:half]), plate_part(clean)[-40:]
    assert np.abs(top[: half - BLADE.to_pixels(W, H)[1] - 16] - GREEN).max() <= 12
    assert np.abs(below - plate_part(signed)[-40:]).max() <= 3


def test_both_of_our_names_come_off_a_post():
    clean, done = bare(picture("RIVER ST", "OAK DR"), {BLADE: ("River St", "Oak Dr")}, Eyes("RIVER ST", "OAK DR"))
    assert done == {BLADE} and np.abs(plate_part(clean) - GREEN).max() <= 12


@pytest.mark.parametrize(
    "eyes",
    [
        Eyes(),  # nothing can be read
        Eyes("MAPLE AVE"),  # that isn't what we wrote
        lambda rgb: Eyes("RIVER ST")(picture("RIVER ST")),  # it can still be read afterwards
    ],
)
def test_a_sign_that_cannot_be_cleared_is_left_alone(eyes):
    signed = picture("RIVER ST")
    clean, done = bare(signed, {BLADE: ("River St", "")}, eyes)
    assert done == set() and (clean == signed).all()


def test_words_the_image_model_chose_come_off_whatever_they_say():
    clean, done = bare(picture("KEEP OUT"), {BLADE: ("", "")}, Eyes("ANYTHING"))
    assert done == {BLADE} and np.abs(plate_part(clean) - GREEN).max() <= 12


def test_a_sign_seen_from_the_side_is_read_in_a_wider_picture():
    signed = picture("RIVER ST", narrow=0.5)
    eyes = Eyes("RIVER ST", least=3.5)
    clean, done = bare(signed, {BLADE: ("River St", "")}, eyes)
    assert done == {BLADE} and np.abs(plate_part(clean) - GREEN).max() <= 12
    assert eyes.looks == 3  # once in vain, once wider, and once more to be sure


@pytest.mark.parametrize("turned", [False, True])
def test_the_smaller_of_two_signs_is_cleared_first(turned, monkeypatch):
    """It stands in front of the big one, whose clearing would take letters off it."""
    small, order = Box(0.4, 0.3, 0.5, 0.8), []
    monkeypatch.setattr("byp.fix.bare._wipe", lambda picture, box, *how: order.append(box) or True)
    signs = [(BLADE, ("River St", "")), (small, ("Grant Ln", ""))]
    _, done = bare(picture("RIVER ST"), dict(signs[::-1] if turned else signs), Eyes("RIVER ST"))
    assert order == [small, BLADE] and done == {small, BLADE}


# --- in a fix -------------------------------------------------------------------------


class Signs:
    """Our own reader, as far as the fix needs it here."""

    name = "scripted"

    def __init__(self, lines):
        self.lines = lines

    def find(self, rgb):
        return []


async def twin_and_photo(*finders, monkeypatch):
    """What the check got to see of a photo with one lettered sign, and what the user gets."""
    seen = {}
    real = EditLoop._recheck

    async def noted(self, data, *args):
        seen["twin"] = data
        return await real(self, data, *args)

    monkeypatch.setattr(EditLoop, "_recheck", noted)
    asked = Asked([ClueFinding("street_sign", "EXAMPLE ST", SIGN)], finders=finders)
    out = await asked.fix()
    assert out.after.verdict.passed and [f.action for f in out.fixes] == ["swapped"]
    return opened(seen["twin"]), opened(out.photo)


async def test_the_check_gets_the_sign_without_our_text(monkeypatch):
    def cleared(pixels, signs, lines):
        assert lines == "the reader" and all(text for text, _ in signs.values())
        marked = pixels.copy()
        for box in signs:
            x0, y0, x1, y1 = box.to_pixels(pixels.shape[1], pixels.shape[0])
            marked[y0:y1, x0:x1] = (200, 30, 200)
        return marked, set(signs)

    monkeypatch.setattr("byp.fix.edit_loop.bare", cleared)
    twin, photo = await twin_and_photo(Signs("the reader"), monkeypatch=monkeypatch)
    x0, y0, x1, y1 = SIGN.to_pixels(twin.shape[1], twin.shape[0])
    assert np.abs(twin[y0:y1, x0:x1] - (200, 30, 200)).mean() < 8
    assert np.abs(photo[y0:y1, x0:x1] - (200, 30, 200)).mean() > 40  # nobody but the check sees that


@pytest.mark.parametrize("trouble", ["it breaks", "it can't", "there is none"])
async def test_a_sign_our_reader_cannot_clear_is_covered(trouble, monkeypatch):
    def broken(pixels, signs, lines):
        if trouble == "it breaks":
            raise RuntimeError("no memory")
        return pixels, set()

    monkeypatch.setattr("byp.fix.edit_loop.bare", broken)
    finders = [] if trouble == "there is none" else [Signs("the reader")]
    twin, _ = await twin_and_photo(*finders, monkeypatch=monkeypatch)
    x0, y0, x1, y1 = SIGN.to_pixels(twin.shape[1], twin.shape[0])
    assert twin[y0 + 3 : y1 - 3, x0 + 3 : x1 - 3].std(axis=(0, 1)).max() < 3  # one colour, no letters


@pytest.mark.parametrize(("slips", "edits", "plain"), [(1, 2, 0), (9, 3, 1)], ids=["the second is right", "made plain"])
async def test_a_lettering_that_was_replaced_is_not_the_one_the_photo_fails_for(slips, edits, plain, monkeypatch):
    """The first left the real name below ours. The check had looked at that one, so another round of edits was bought."""

    class Slips:
        name, looks = "slips", 0

        async def read(self, rgb, boxes, expected=()):
            self.looks += 1
            left = " EXAMPLE ST" if self.looks <= slips else ""
            return Status.OK, [text and text + left for text, _ in expected], 0.0

    monkeypatch.setattr("byp.fix.edit_loop.bare", lambda pixels, signs, lines: (pixels, set(signs)))
    asked = Asked([STREET], AttackResult(Status.OK, clues=[STREET]), CLEAN, finders=[Signs("the reader")])
    asked.loop.reader = Slips()
    out = await asked.fix()
    assert out.after.verdict.passed and (out.rounds, asked.calls["edit"], out.made_plain) == (1, edits, plain)


async def test_the_last_resort_for_the_user_is_one_colour_not_a_wiped_sign(monkeypatch):
    """The real name came back twice. Our reader may miss a trace of it, so what we wiped is for the check only."""
    monkeypatch.setattr("byp.fix.edit_loop.bare", lambda pixels, signs, lines: (pixels, set(signs)))

    async def leaks(self, rgb, letters, *args):
        return set(), 0.0

    async def none(self, *args):
        return False, 0.0

    monkeypatch.setattr(EditLoop, "_proofread", leaks)
    monkeypatch.setattr(EditLoop, "_plain_signs", none)
    out = await Asked([ClueFinding("street_sign", "EXAMPLE ST", SIGN)], finders=[Signs("the reader")]).fix()
    photo = opened(out.photo)
    x0, y0, x1, y1 = SIGN.to_pixels(photo.shape[1], photo.shape[0])
    assert photo[y0 + 3 : y1 - 3, x0 + 3 : x1 - 3].std(axis=(0, 1)).max() < 3


# --- with the real reader -------------------------------------------------------------


@pytest.mark.skipif(importlib.util.find_spec("rapidocr") is None, reason="needs the fix extra")
@pytest.mark.parametrize("narrow", [1.0, 0.5], ids=["from the front", "from the side"])
def test_our_own_reader_finds_our_writing_and_nothing_after(narrow):
    from byp.fix.finders import TextFinder

    reader = TextFinder()
    clean, done = bare(picture("RIVER ST", narrow=narrow), {BLADE: ("River St", "")}, reader.lines)
    assert done == {BLADE} and np.abs(plate_part(clean) - GREEN).max() <= 12
    # Looking at one sign doesn't change how it reads a whole photo.
    assert [r.text.replace(" ", "") for r in reader.find(picture("RIVER ST"))] == ["RIVERST"]


@pytest.mark.skipif(importlib.util.find_spec("rapidocr") is None, reason="needs the fix extra")
@pytest.mark.parametrize("turned", [False, True])
def test_two_blades_on_one_post_are_both_cleared(turned):
    """The two signs of the app's sample photo, as the fix lettered them. They cross. (Recorded again, the sample
    has other names on them, and those go here.)"""
    from byp.fix.finders import TextFinder

    recording = Path(__file__).parents[2] / "web/src/assets/recordings/porch.webp"
    big, small = Box(0.0, 0.1608, 0.4095, 0.2868), Box(0.1425, 0.1786, 0.2445, 0.3837)  # as the clue finder boxes them
    signs = [(big, ("River St", "")), (small, ("Grant Ln", ""))]
    photo = np.asarray(Image.open(recording).convert("RGB"))
    _, done = bare(photo, dict(signs[::-1] if turned else signs), TextFinder().lines)
    assert done == {big, small}
