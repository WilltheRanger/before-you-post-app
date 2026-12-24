"""Uploads that used to end in a server error instead of an answer.

A photo taken with the phone on its side: turning it used to write the details saved in its file back, and
details that can be read but not written (a maker saved as a number, say) broke that. The same photo held
upright was checked. And text from the phone nested thousands of lists deep, or with a number thousands of
digits long. And a PNG with a text field called "photoshop" or "transparency".

Also animated pictures, which used to get an answer about the first of them alone, ones so narrow that nothing is
left of them at the size we look at, and empty ones, which passed.
"""

import io
import struct

import pytest
from PIL import Image, ImageOps
from PIL.PngImagePlugin import PngInfo

from byp.images import decode_safely

from .test_app import client, post
from .test_edit_loop import post as fix
from .test_images import LIMITS, apart, picture, saved


def odd_details(turned: int) -> bytes:
    """An EXIF block with the maker as a fraction, where a name belongs, and the way the phone was held."""
    maker = struct.pack("<HHII", 0x010F, 5, 1, 38)
    held = struct.pack("<HHIHH", 0x0112, 3, 1, turned, 0)
    return b"Exif\x00\x00II*\x00\x08\x00\x00\x00" + struct.pack("<H", 2) + maker + held + bytes(4) + struct.pack("<II", 1, 2)


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP", "PNG"])
def test_a_turned_photo_whose_details_can_not_be_written_back_is_still_read(fmt):
    plain = decode_safely(saved(picture(120, 90), fmt), **LIMITS)
    upright = decode_safely(saved(picture(120, 90), fmt, exif=odd_details(1)), **LIMITS)
    turned = decode_safely(saved(picture(120, 90), fmt, exif=odd_details(6)), **LIMITS)
    assert apart(upright, plain) == 0
    assert turned.size == (90, 120) and apart(turned, plain.transpose(Image.Transpose.ROTATE_270)) == 0
    assert not turned.info


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP", "PNG"])
@pytest.mark.parametrize("block", [b"junk" * 9, b"II*\x00", b"MM\x00*\xff\xff\xff\xff"], ids=["junk", "cut off", "points nowhere"])
def test_a_photo_whose_details_nobody_can_read_is_still_read(fmt, block):
    data = saved(picture(1200, 900), fmt, exif=b"Exif\x00\x00" + block)
    for edge in (0, 300):
        plain = decode_safely(saved(picture(1200, 900), fmt), long_edge=edge, **LIMITS)
        assert apart(decode_safely(data, long_edge=edge, **LIMITS), plain) == 0


def test_the_server_checks_it_like_any_other_photo():
    c = client()
    assert post(c, saved(picture(640, 480), exif=odd_details(1))).status_code == 200
    assert post(c, saved(picture(640, 480), exif=odd_details(6))).status_code == 200


@pytest.mark.parametrize("send", [post, fix])
@pytest.mark.parametrize(("name", "code"), [("photoshop", 200), ("icc_profile", 200), ("transparency", 400)])
def test_a_text_field_can_have_the_name_of_something_else_in_the_file(name, code, send):
    # Pillow keeps a PNG's text fields next to what it knows about the file itself, under any name they have.
    note = PngInfo()
    note.add_text(name, "private note")
    r = send(client(), saved(picture(640, 480), "PNG", pnginfo=note))
    assert r.status_code == code
    if code == 200:
        assert [h["kind"] for h in r.json()["hidden_data"]] == ["comment"]
    else:  # what it stands in for is lost, and with it which parts are see-through
        assert r.json() == {"detail": "not a readable image"}


@pytest.mark.parametrize("send", [post, fix])
@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_an_animated_picture_is_refused(fmt, send):
    # We would look at its first picture only, and whoever gets the file sees them all.
    first, second = picture(640, 480), picture(640, 480).rotate(180)
    r = send(client(), saved(first, fmt, save_all=True, append_images=[second]))
    assert (r.status_code, r.json()) == (400, {"detail": "animated pictures are not supported"})
    assert send(client(), saved(first, fmt)).status_code == 200


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP", "PNG"])
@pytest.mark.parametrize("turned", range(1, 9))
def test_every_photo_is_turned_the_way_its_file_says(turned, fmt):
    data = saved(picture(120, 90), fmt, turned=turned)
    with Image.open(io.BytesIO(data)) as img:
        expected = ImageOps.exif_transpose(img).convert("RGB")
    assert apart(decode_safely(data, **LIMITS), expected) == 0


@pytest.mark.parametrize("size", [(17, 7900), (9000, 40)])
def test_a_photo_that_would_shrink_to_a_line_is_refused_before_it_costs_anything(size):
    # Our own copy was too narrow to be checked, so the fix was paid for and then ended in an error.
    r = fix(client(), saved(picture(*size)), stream="true")
    assert (r.status_code, r.text) == (400, '{"detail":"image dimensions out of range"}')
    assert decode_safely(saved(picture(1000, 60)), long_edge=1024, **LIMITS).size == (1000, 60)


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP", "PNG"])
@pytest.mark.parametrize("colour", ["white", "black"])
@pytest.mark.parametrize("send", [post, fix])
def test_a_copy_that_came_out_empty_is_refused(send, colour, fmt):
    # Safari can send one instead of the photo. It has no clue on it, so somebody's street would have "passed".
    r = send(client(), saved(Image.new("RGB", (2048, 1536), colour), fmt), stream="true")
    assert (r.status_code, r.text) == (400, '{"detail":"nothing on this picture"}')


@pytest.mark.parametrize(("darkest", "brightest"), [(0, 20), (225, 255)], ids=["at night", "in the snow"])
def test_a_very_dark_or_very_bright_photo_is_not_an_empty_one(darkest, brightest):
    photo = picture(640, 480).point(lambda v: darkest + v * (brightest - darkest) // 255)
    assert post(client(), saved(photo)).status_code == 200


@pytest.mark.parametrize("texts", ["[" * 5000, "[" * 5000 + "]" * 5000, "[" + "9" * 5000 + "]"])
def test_text_too_deep_or_too_long_to_read_is_refused_like_any_other_that_is_no_list_of_strings(texts):
    r = post(client(), saved(picture(640, 480)), ocr_texts=texts)
    assert (r.status_code, r.json()) == (400, {"detail": "ocr_texts must be a JSON array of strings"})
