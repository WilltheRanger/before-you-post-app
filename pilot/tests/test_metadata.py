"""Hidden data in the upload: reported by kind only, and gone from our copy."""

import asyncio
import importlib.util
import io
import json
import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from PIL.PngImagePlugin import PngInfo

from byp.app import create_app
from byp.config import Settings
from byp.geo import Band
from byp.images import decode_safely, encode_jpeg
from byp.metadata import scan_hidden_data
from byp.providers.base import AttackResult, Guess, Status
from byp.rules import decide

from .conftest import make_jpeg
from .test_app import FORM, client, post
from .test_core import RULES, score

SECRETS = ("12.5", "45.25", "TestPhone", "Model Nine", "2001:02:03", "Pat Example", "SN-000", "private note")


# Everything tagged_photo() carries; content credentials have their own test.
TAGGED = ["gps", "device", "time", "owner", "xmp", "comment"]


def tagged_photo(fmt: str = "JPEG", color=(30, 30, 220)) -> bytes:
    """A made-up photo (a point in the open ocean) carrying hidden data."""
    exif = Image.Exif()
    exif[0x010F] = "TestPhone"
    exif[0x0110] = "Model Nine"
    exif[0x013B] = "Pat Example"
    exif.get_ifd(0x8769).update({0x9003: "2001:02:03 04:05:06", 0xA431: "SN-000"})
    exif.get_ifd(0x8825).update({1: "S", 2: (12.5, 0.0, 0.0), 3: "W", 4: (45.25, 0.0, 0.0)})
    out = io.BytesIO()
    extra = {"comment": b"private note"} if fmt == "JPEG" else {}
    Image.new("RGB", (640, 480), color).save(out, fmt, exif=exif, xmp=b"<x:xmpmeta>edit history</x:xmpmeta>", **extra)
    return out.getvalue()


def kinds(data: bytes) -> list[str]:
    return [h.kind for h in scan_hidden_data(data)]


def png_with(texts: dict[str, str]) -> bytes:
    info, out = PngInfo(), io.BytesIO()
    for name, value in texts.items():
        info.add_text(name, value)
    Image.new("RGB", (640, 480), (30, 30, 220)).save(out, "PNG", pnginfo=info)
    return out.getvalue()


def erased_sign(fmt: str = "PNG", left: bool = True, alpha: int = 0) -> bytes:
    """A photo that would pass, and a sign on it that somebody erased. ``left``: the file still has its colours."""
    photo, seen, sign = Image.new("RGB", (640, 480), (30, 30, 220)), Image.new("L", (640, 480), 255), (100, 100, 300, 160)
    ImageDraw.Draw(photo).rectangle(sign, fill=(20, 90, 60) if left else 0)
    if left:
        ImageDraw.Draw(photo).text((120, 120), "12 Made Up", fill="white")
    seen.paste(alpha, sign)
    photo.putalpha(seen)
    out = io.BytesIO()
    photo.save(out, fmt, **({"lossless": True, "exact": True} if fmt == "WEBP" else {}))
    return out.getvalue()


def test_finds_every_kind_without_the_values():
    found = scan_hidden_data(tagged_photo())
    assert [h.kind for h in found] == TAGGED
    text = " ".join(h.message for h in found)
    assert not any(s in text for s in SECRETS)


def test_webp_exif_is_read():
    assert {"gps", "device", "time", "owner"} <= set(kinds(tagged_photo("WEBP")))


def test_gps_held_only_in_xmp_counts_as_gps():
    out = io.BytesIO()
    xmp = b'<x exif:GPSLatitude="12,30S" exif:GPSLongitude="45,15W"/>'
    Image.new("RGB", (64, 64)).save(out, "JPEG", xmp=xmp)
    assert kinds(out.getvalue()) == ["gps", "xmp"]


@pytest.mark.parametrize("where", ["exif", "xmp"])
def test_a_gps_destination_counts_as_gps(where):
    exif, out = Image.Exif(), io.BytesIO()
    exif.get_ifd(0x8825).update({19: "S", 20: (12.5, 0.0, 0.0), 21: "W", 22: (45.25, 0.0, 0.0)})
    xmp = b'<x exif:GPSDestLatitude="12,30S" exif:GPSDestLongitude="45,15W"/>'
    Image.new("RGB", (64, 64)).save(out, "JPEG", **({"exif": exif} if where == "exif" else {"xmp": xmp}))
    assert kinds(out.getvalue()) == (["gps"] if where == "exif" else ["gps", "xmp"])


@pytest.mark.parametrize(
    "texts",
    [
        {"exif:GPSLatitude": "25/2, 0/1, 0/1", "exif:GPSLongitude": "181/4, 0/1, 0/1"},  # as ImageMagick writes it
        {"Raw profile type xmp": '<x exif:GPSDestLatitude="12,30S" exif:GPSDestLongitude="45,15W"/>'},
    ],
)
def test_a_gps_position_in_a_png_text_field_counts_as_gps(texts):
    data = png_with(texts)
    assert kinds(data)[0] == "gps"
    assert post(client(), data).json()["reasons"] == ["gps_in_file"]


@pytest.mark.parametrize("name", ["xmp", "APP1", "exif", "app1"])
def test_gps_in_a_profile_that_was_written_in_hex_counts_as_gps(name):
    # ImageMagick's way: the profile's name, its length, then the bytes in lines of hex. APP1 can be either of the two.
    raw = b'<x exif:GPSLatitude="12,30S" exif:GPSLongitude="45,15W"/>'
    if name in ("exif", "app1"):
        raw = Image.open(io.BytesIO(tagged_photo())).info["exif"]
    elif name == "APP1":
        raw = b"http://ns.adobe.com/xap/1.0/\0" + raw
    digits = "\n".join(raw[i : i + 36].hex() for i in range(0, len(raw), 36))
    data = png_with({f"Raw profile type {name}": f"\n{name}\n{len(raw):8}\n{digits}\n"})
    assert kinds(data)[0] == "gps" and not any(s in str(scan_hidden_data(data)) for s in SECRETS)
    assert post(client(), data).json()["reasons"] == ["gps_in_file"]


def test_a_profile_that_is_no_hex_breaks_nothing():
    assert kinds(png_with({"Raw profile type xmp": "\nxmp\n 4\nzz", "Raw profile type APP1": "\n\n\n457869660000"})) == ["comment"]


@pytest.mark.parametrize("field", [90, 92, 95, 101])  # city, part of the city, state, country
def test_place_names_in_iptc_fields_are_reported_and_not_in_our_copy(field):
    name, jpeg = b"Exampletown.", make_jpeg()
    saved = bytes([0x1C, 2, field]) + len(name).to_bytes(2, "big") + name
    block = b"Photoshop 3.0\x008BIM\x04\x04\x00\x00" + len(saved).to_bytes(4, "big") + saved
    data = jpeg[:2] + b"\xff\xed" + (len(block) + 2).to_bytes(2, "big") + block + jpeg[2:]
    assert kinds(data) == ["xmp"]
    ours = encode_jpeg(decode_safely(data, max_bytes=10**6, max_pixels=10**6))
    assert kinds(ours) == [] and name not in ours


@pytest.mark.parametrize(
    ("tag", "value", "found"),
    [
        (0x010E, "private note", ["comment"]),  # a description
        (0x9286, b"ASCII\x00\x00\x00private note", ["comment"]),
        (0x9286, b"ASCII\x00\x00\x00" + b" " * 40 + bytes(40), []),  # what a camera leaves when nobody wrote one
        (0x9C9C, "private note\x00".encode("utf-16le"), ["comment"]),  # typed in on a computer
        (0x9C9D, "Pat Example\x00".encode("utf-16le"), ["owner"]),
        (0x9C9D, bytes(4), []),
    ],
)
def test_text_in_the_exif_block_is_reported(tag, value, found):
    exif, out = Image.Exif(), io.BytesIO()
    (exif.get_ifd(0x8769) if tag == 0x9286 else exif)[tag] = value
    Image.new("RGB", (64, 64)).save(out, "JPEG", exif=exif)
    assert kinds(out.getvalue()) == found


def test_content_credentials_are_reported():
    jpeg = make_jpeg()
    segment = b"\x00\x00\x00\x20jumb...c2pa"
    data = jpeg[:2] + b"\xff\xeb" + (len(segment) + 2).to_bytes(2, "big") + segment + jpeg[2:]
    assert kinds(data) == ["credentials"]


def test_heic_content_credentials_box_is_reported():
    assert kinds(make_jpeg() + bytes.fromhex("d8fec3d61b0e483c92975828877ec481")) == ["credentials"]


def test_png_text_is_reported_by_kind_only():
    info = PngInfo()
    info.add_text("Author", "Pat Example")
    info.add_text("Software", "TestPhone")
    info.add_itxt("Note", "private note")
    out = io.BytesIO()
    Image.new("RGB", (64, 64)).save(out, "PNG", pnginfo=info)
    assert kinds(out.getvalue()) == ["device", "owner", "comment"]
    clean = decode_safely(out.getvalue(), max_bytes=10**6, max_pixels=10**6)
    assert not clean.info and not getattr(clean, "text", None)


@pytest.mark.parametrize(("fmt", "alpha"), [("PNG", 0), ("WEBP", 0), ("PNG", 1), ("PNG", 12)])
def test_what_somebody_erased_and_the_file_still_has_never_passes(fmt, alpha):
    data = erased_sign(fmt, alpha=alpha)
    body = post(client(), data).json()
    assert (body["band"], body["passed"], body["reasons"]) == ("unknown", False, ["erased_in_file"])
    assert [h["kind"] for h in body["hidden_data"]] == ["erased"]
    # The copy that a fix gives back doesn't have it.
    fixed = client().post("/v1/fix", files={"image": data}, data={**FORM, "consent_original": "true"}).json()
    assert [h["kind"] for h in fixed["hidden_data"]] == ["erased"]
    assert fixed["after"]["passed"] and fixed["after"]["hidden_data"] == []


@pytest.mark.parametrize("data", [erased_sign(left=False), erased_sign(alpha=255)], ids=["nothing left", "nothing erased"])
def test_a_picture_that_could_have_see_through_parts_can_pass(data):
    body = post(client(), data).json()
    assert body["passed"] and body["hidden_data"] == []


def test_the_soft_edge_of_a_round_corner_hides_nothing():
    photo, seen, out = Image.new("RGB", (640, 480), (30, 30, 220)), Image.new("L", (2560, 1920)), io.BytesIO()
    ImageDraw.Draw(seen).rounded_rectangle((0, 0, 2559, 1919), 160, fill=255)
    seen = seen.resize(photo.size, Image.Resampling.BILINEAR)
    assert any(0 < a < 16 for _, a in seen.getcolors())
    photo.paste(0, mask=seen.point(lambda a: 255 * (a == 0)))
    photo.putalpha(seen)
    photo.save(out, "PNG")
    assert kinds(out.getvalue()) == []


def test_erased_parts_are_told_from_a_soft_edge_wherever_they_are():
    """The same answers as with Pillow's own filter, which kept every other photo on the server waiting."""
    rng, told = random.Random(3), []
    for _ in range(60):
        photo, seen = Image.effect_noise((40, 30), 90).convert("RGB"), Image.new("L", (40, 30), 255)
        for _ in range(rng.randint(1, 3)):
            x, y, wide, high = rng.randint(-3, 38), rng.randint(-3, 28), rng.randint(1, 9), rng.randint(1, 9)
            ImageDraw.Draw(seen).rectangle((x, y, x + wide, y + high), fill=rng.choice((0, 1, 12, 15, 16)))
        photo.paste(0, mask=seen.point(lambda a: 255 * (a == 0)))
        photo.putalpha(seen)
        inside = seen.point(lambda a: 255 * (a < 16)).filter(ImageFilter.MinFilter(5))
        count, out = photo.histogram(ImageChops.lighter(inside, seen.point(lambda a: 255 * (a == 0)))), io.BytesIO()
        photo.save(out, "PNG")
        told.append(any(sum(n > 0 for n in count[band : band + 256]) > 1 for band in (0, 256, 512)))
        assert kinds(out.getvalue()) == ["erased"] * told[-1]
    assert 10 < sum(told) < 50


@pytest.mark.parametrize(("path", "engine"), [("check", "fill"), ("fix", "fill"), ("fix", "edit")])
def test_nobody_waits_for_the_scan_of_another_photo(path, engine, monkeypatch):
    beside = []

    def scan(data):
        beside.append(asyncio._get_running_loop() is None)  # in a thread of its own
        return scan_hidden_data(data)

    for user in ("pipeline", "fix.flow", "fix.edit_loop"):
        monkeypatch.setattr(f"byp.{user}.scan_hidden_data", scan)
    form = {**FORM, "consent_original": "true"}
    sent = client(fix_engine=engine).post(f"/v1/{path}", files={"image": tagged_photo()}, data=form)
    assert sent.status_code == 200 and beside and all(beside)


def test_a_see_through_colour_hides_nothing():
    out = io.BytesIO()
    Image.effect_noise((64, 64), 90).convert("P").save(out, "PNG", transparency=7)
    assert kinds(out.getvalue()) == []


@pytest.mark.skipif(importlib.util.find_spec("pi_heif") is None, reason="needs the heic extra")
def test_iphone_heic_is_read_and_cleaned():
    """The fixture is tagged_photo() converted to HEIC: a plain blue square with made-up tags."""
    data = (Path(__file__).parent / "fixtures" / "tagged.heic").read_bytes()
    assert {"gps", "device", "time", "owner"} <= set(kinds(data))
    img = decode_safely(data, max_bytes=10**6, max_pixels=10**6)
    assert img.size == (160, 120) and kinds(encode_jpeg(img)) == []
    assert post(client(), data).json()["reasons"] == ["gps_in_file"]


def test_what_was_found_still_counts_when_the_rest_cannot_be_read():
    # Pillow takes this text for the picture's see-through colour, and the look for erased parts breaks off.
    info, out = PngInfo(), io.BytesIO()
    info.add_text("transparency", "words")
    exif = Image.open(io.BytesIO(tagged_photo())).getexif()
    Image.new("RGB", (64, 64)).save(out, "PNG", exif=exif, pnginfo=info)
    assert {"gps", "device", "time", "owner"} <= set(kinds(out.getvalue()))


def test_clean_or_broken_files_report_nothing():
    assert kinds(make_jpeg()) == []
    assert kinds(b"not an image") == []


@pytest.mark.parametrize("fmt", ["JPEG", "WEBP"])
def test_every_copy_the_server_makes_is_clean(fmt):
    data = tagged_photo(fmt)
    app = create_app(Settings(providers="fake"))
    assert kinds(app.state.pipeline.prepare(data)) == []
    assert kinds(encode_jpeg(decode_safely(data, max_bytes=10**7, max_pixels=10**7))) == []


def test_api_reports_hidden_data_without_values():
    body = post(client(), tagged_photo()).json()
    assert [h["kind"] for h in body["hidden_data"]] == TAGGED
    assert all(set(h) == {"kind", "message"} for h in body["hidden_data"])
    assert not any(s in json.dumps(body["hidden_data"]) for s in SECRETS)


def test_gps_in_the_file_fails_a_photo_that_would_pass():
    body = post(client(), tagged_photo()).json()
    assert body["passed"] is False and body["band"] == "block"
    assert body["reasons"] == ["gps_in_file"]


def test_other_hidden_data_does_not_fail_the_check():
    exif = Image.Exif()
    exif[0x010F] = "TestPhone"
    out = io.BytesIO()
    Image.new("RGB", (640, 480), (30, 30, 220)).save(out, "JPEG", exif=exif)
    body = post(client(), out.getvalue()).json()
    assert [h["kind"] for h in body["hidden_data"]] == ["device"] and body["passed"] is True


def test_gps_fails_even_when_the_attacker_refuses():
    v = decide(attack=AttackResult(Status.REFUSED), score=score(0.0), clues=[], gps_in_file=True, **RULES)
    assert v.band is Band.BLOCK and not v.passed


def test_an_erased_part_that_is_still_there_fails_a_guess_that_was_far_off():
    far = AttackResult(Status.OK, guesses=[Guess(50.0, 60.0)] * 3)
    for erased, band in ((False, Band.FAR), (True, Band.UNKNOWN)):
        v = decide(attack=far, score=score(0.0), clues=[], erased_in_file=erased, **RULES)
        assert (v.band, v.passed) == (band, not erased)


def test_api_hidden_data_is_empty_for_a_clean_file():
    assert post(TestClient(create_app(Settings(providers="fake"))), make_jpeg(seed=5)).json()["hidden_data"] == []
