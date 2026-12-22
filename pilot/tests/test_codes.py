"""Codes on paper that nobody holds straight. Everything here is made up and drawn."""

import importlib.util
import math

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

if importlib.util.find_spec("zxingcpp") is None:
    pytest.skip("needs the fix extra", allow_module_level=True)

import zxingcpp

from byp.fix import codes
from byp.fix.codes import find_codes
from byp.fix.finders import BarcodeFinder
from byp.fix.regions import overlap

SAYS = "M1EXAMPLE/SAM         EABC123 AAABBBZZ 1234 001Y001A0001 100"
PASS = (1000, 600)
CODE = (40, 400, 640, 560)  # where on the pass it is printed


def boarding_pass(fmt: str = "PDF417", says: str = SAYS) -> np.ndarray:
    """A pass with some print on it, and a code."""
    paper = Image.new("RGB", PASS, (246, 245, 240))
    draw = ImageDraw.Draw(paper)
    draw.rectangle((0, 0, 1000, 80), fill=(20, 70, 140))
    for i, words in enumerate(("EXAMPLE AIR", "PASSENGER  EXAMPLE/SAM", "FLIGHT  ZZ 1234    GATE  C12    SEAT  1A")):
        draw.text((40, 20 + 110 * i), words, font=ImageFont.load_default(size=36), fill="white" if i == 0 else (30, 30, 30))
    drawn = zxingcpp.create_barcode(says, getattr(zxingcpp, fmt)).to_image(scale=4, add_quiet_zones=False)
    code = Image.fromarray(np.array(drawn)).convert("RGB")
    code.thumbnail((CODE[2] - CODE[0], CODE[3] - CODE[1]), Image.LANCZOS)
    paper.paste(code, CODE[:2])
    paper.info["code"] = (*CODE[:2], CODE[0] + code.width, CODE[1] + code.height)
    return paper


def held(paper: Image.Image, degrees: float, away: float = 0.0, size=(1600, 1200)) -> tuple[np.ndarray, np.ndarray]:
    """A photo of the paper on a brown table, turned, and further from the camera at its right end. With the corners
    of its code, 0 to 1."""
    w, h = paper.size
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    corners = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        k = 1 - away * (x / w + 0.5)
        corners.append((size[0] / 2 + k * (x * c - y * s), size[1] / 2 + k * (x * s + y * c)))
    turn = cv2.getPerspectiveTransform(np.array(((0, 0), (w, 0), (w, h), (0, h)), np.float32), np.array(corners, np.float32))
    table = np.full((size[1], size[0], 3), (96, 70, 50), np.uint8)
    photo = cv2.warpPerspective(np.asarray(paper), turn, size, table, cv2.INTER_AREA, cv2.BORDER_TRANSPARENT)
    photo = cv2.GaussianBlur(photo, (0, 0), 0.8)
    noise = np.random.default_rng(1).normal(0, 3, photo.shape[:2])[..., None]
    x0, y0, x1, y1 = paper.info["code"]
    printed = cv2.perspectiveTransform(np.array([[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]], np.float32), turn)[0]
    return np.clip(photo + noise, 0, 255).astype(np.uint8), printed / size


@pytest.mark.parametrize("degrees", [0, 5, 12, -20, 35, 65, 90, 170])
def test_the_long_code_of_a_pass_is_found_however_it_is_held(degrees):
    photo, printed = held(boarding_pass(), degrees)
    (found,) = BarcodeFinder().find(photo)
    assert found.kind == "boarding_pass" and found.text is None  # what it says is never kept
    # All of the code is inside, and not much else.
    left, top = printed.min(0)
    right, bottom = printed.max(0)
    box = found.box
    assert box.x0 <= left + 0.012 and box.y0 <= top + 0.012 and box.x1 >= right - 0.012 and box.y1 >= bottom - 0.012
    assert (box.x1 - box.x0) * (box.y1 - box.y0) < 1.35 * (right - left) * (bottom - top)


def test_it_was_out_of_reach_for_the_reader_alone():
    photo, _ = held(boarding_pass(), 12)
    assert zxingcpp.read_barcodes(photo) == [] and len(find_codes(photo)) == 1


@pytest.mark.parametrize(("fmt", "kind"), [("PDF417", "boarding_pass"), ("Aztec", "boarding_pass"), ("QRCode", "qr_code"), ("Code128", "qr_code")])
def test_every_kind_of_code_is_found_at_an_angle_and_once(fmt, kind):
    says = SAYS if fmt != "Code128" else "9400100000000000000000"
    photo, _ = held(boarding_pass(fmt, says), 15, away=0.12)
    assert [r.kind for r in BarcodeFinder().find(photo)] == [kind]


def test_two_passes_side_by_side_are_two_codes():
    one, _ = held(boarding_pass(), 8, size=(1100, 900))
    other, _ = held(boarding_pass(), -14, size=(1100, 900))
    found = BarcodeFinder().find(np.concatenate([one, other], 1))
    assert len(found) == 2 and overlap(found[0].box, found[1].box) == 0


def test_a_photo_without_a_code_has_none():
    """Things with a lot of edges in four sides: a page of print, a wall of bricks, blinds, a keyboard."""
    page = Image.new("RGB", (1600, 1200), (240, 240, 236))
    draw = ImageDraw.Draw(page)
    for i in range(30):
        draw.text((90, 40 + 36 * i), "the quick brown fox jumps over the lazy dog " * 2, font=ImageFont.load_default(size=26), fill=(30, 30, 30))
    bricks = np.full((1200, 1600, 3), 190, np.uint8)
    blinds = bricks.copy()
    keys = np.full((1200, 1600, 3), 40, np.uint8)
    for row in range(30):
        for x in range(-40 * (row % 2), 1600, 80):
            bricks[40 * row + 3 : 40 * row + 37, max(0, x + 3) : x + 77] = (150, 70, 50)
        blinds[40 * row : 40 * row + 22] = 60
    for row in range(5):
        for x in range(200, 1400, 90):
            keys[300 + 90 * row : 370 + 90 * row, x : x + 70] = 215
    for photo in (np.asarray(page), bricks, blinds, keys, np.zeros((40, 30, 3), np.uint8)):
        assert find_codes(photo) == []


def test_when_one_family_of_codes_breaks_the_reader_the_others_are_still_read(monkeypatch):
    """Some photos make its PDF417 part fail with an error, and it then says nothing about any code."""
    real = zxingcpp.read_barcodes

    def breaks(photo, formats=None, **kwargs):
        if formats is None or zxingcpp.PDF417 in formats:
            raise ValueError("bad arithmetic")
        return real(photo, formats=formats, **kwargs)

    monkeypatch.setattr(codes.zxingcpp, "read_barcodes", breaks)
    photo, _ = held(boarding_pass("QRCode"), 0)
    assert [r.kind for r in BarcodeFinder().find(photo)] == ["qr_code"]
