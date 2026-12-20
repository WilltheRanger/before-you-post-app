"""Hidden data in the upload: reported by kind only, and gone from our copy."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from byp.app import create_app
from byp.config import Settings
from byp.images import decode_safely, encode_jpeg
from byp.metadata import MESSAGES, scan_hidden_data

from .conftest import make_jpeg
from .test_app import client, post

SECRETS = ("12.5", "45.25", "TestPhone", "Model Nine", "2001:02:03", "Pat Example", "SN-000", "private note")


def tagged_photo(fmt: str = "JPEG", color=(30, 30, 220)) -> bytes:
    """A made-up photo (a point in the open ocean) carrying every kind of hidden data."""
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


def test_finds_every_kind_without_the_values():
    found = scan_hidden_data(tagged_photo())
    assert [h.kind for h in found] == list(MESSAGES)
    text = " ".join(h.message for h in found)
    assert not any(s in text for s in SECRETS)


def test_webp_exif_is_read():
    assert {"gps", "device", "time", "owner"} <= set(kinds(tagged_photo("WEBP")))


def test_gps_held_only_in_xmp_counts_as_gps():
    out = io.BytesIO()
    xmp = b'<x exif:GPSLatitude="12,30S" exif:GPSLongitude="45,15W"/>'
    Image.new("RGB", (64, 64)).save(out, "JPEG", xmp=xmp)
    assert kinds(out.getvalue()) == ["gps", "xmp"]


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
    assert [h["kind"] for h in body["hidden_data"]] == list(MESSAGES)
    assert all(set(h) == {"kind", "message"} for h in body["hidden_data"])
    assert not any(s in json.dumps(body["hidden_data"]) for s in SECRETS)


def test_api_hidden_data_is_empty_for_a_clean_file():
    assert post(TestClient(create_app(Settings(providers="fake"))), make_jpeg(seed=5)).json()["hidden_data"] == []
