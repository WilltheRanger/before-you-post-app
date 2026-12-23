"""Opening big phone photos: only as much of them as is needed, and the same picture all the same."""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageCms, ImageDraw
from PIL.JpegImagePlugin import JpegImageFile

from byp.app import create_app
from byp.config import Settings
from byp.images import ImageRejected, decode_safely, salted_fingerprint, shrink

from .test_edit_loop import post

LIMITS = dict(max_bytes=10**8, max_pixels=10**8)


def picture(w: int, h: int, mode: str = "RGB") -> Image.Image:
    """Different in every corner, with fine lines, so a wrong turn or a bad resize shows."""
    img = Image.new("RGB", (w, h), (90, 120, 150))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w // 3, h // 3), fill=(220, 40, 40))
    d.rectangle((w // 2, h // 2, w, h), fill=(30, 160, 60))
    for i in range(0, w, max(4, w // 60)):
        d.line((i, 0, w - i, h), fill=(250, 250, 250), width=max(1, w // 400))
    return img.convert(mode)


def saved(img: Image.Image, fmt: str = "JPEG", turned: int = 0, **kw) -> bytes:
    out = io.BytesIO()
    if turned:
        exif = Image.Exif()
        exif[0x0112] = turned
        kw["exif"] = exif
    img.save(out, fmt, **({"quality": 92} if fmt == "JPEG" else {}), **kw)
    return out.getvalue()


def apart(a: Image.Image, b: Image.Image) -> float:
    return float(np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16)).mean())


@pytest.fixture
def opened(monkeypatch):
    """The size at which each JPEG was opened."""
    sizes, load = [], JpegImageFile.load

    def spy(self):
        out = load(self)
        sizes.append(self.size)
        return out

    monkeypatch.setattr(JpegImageFile, "load", spy)
    return sizes


@pytest.mark.parametrize("turned", range(1, 9))
def test_every_way_of_holding_the_phone(turned):
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    data = saved(picture(1200, 900), turned=turned, icc_profile=icc)
    whole, small = decode_safely(data, **LIMITS), decode_safely(data, long_edge=300, **LIMITS)
    assert whole.size == ((1200, 900) if turned < 5 else (900, 1200))
    assert small.size == shrink(whole, 300).size and apart(small, shrink(whole, 300)) < 2 and not small.info


@pytest.mark.parametrize(("mode", "fmt"), [("L", "JPEG"), ("CMYK", "JPEG"), ("RGBA", "PNG"), ("P", "PNG"), ("LA", "PNG"), ("1", "PNG"), ("RGB", "WEBP"), ("RGBA", "WEBP")])
def test_every_kind_of_picture(mode, fmt):
    data = saved(picture(1200, 900, mode), fmt)
    whole, small = decode_safely(data, **LIMITS), decode_safely(data, long_edge=300, **LIMITS)
    assert small.size == (300, 225) and small.mode == "RGB" and apart(small, shrink(whole, 300)) < 2


def test_a_scan_with_sixteen_bits_of_grey_is_not_a_white_photo():
    grey = np.asarray(picture(1200, 900, "L")).astype(np.uint16)
    data = saved(Image.fromarray(grey * 257), "PNG")
    for edge in (0, 300):
        plain = decode_safely(saved(picture(1200, 900, "L"), "PNG"), long_edge=edge, **LIMITS)
        assert apart(decode_safely(data, long_edge=edge, **LIMITS), plain) < 1


@pytest.mark.parametrize(("mode", "fmt"), [("RGBA", "PNG"), ("RGBA", "WEBP"), ("LA", "PNG")])
def test_what_somebody_erased_does_not_come_back(mode, fmt):
    # A see-through part keeps the colours it had in the file. The app shows and sends such a part as white.
    shown, seen = picture(1200, 900), Image.new("L", (1200, 900), 255)
    seen.paste(0, (0, 0, 400, 300))
    whole = shown.copy()
    whole.putalpha(seen)
    shown.paste("white", (0, 0, 400, 300))
    data = saved(whole.convert(mode), fmt, **({"lossless": True, "exact": True} if fmt == "WEBP" else {}))
    for edge in (0, 300):
        plain = decode_safely(saved(shown.convert(mode[:-1]), "PNG"), long_edge=edge, **LIMITS)
        assert apart(decode_safely(data, long_edge=edge, **LIMITS), plain) < 1


def test_a_photo_is_never_enlarged_and_zero_means_all_of_it():
    data = saved(picture(640, 480))
    for edge in (0, 640, 5000):
        assert apart(decode_safely(data, long_edge=edge, **LIMITS), decode_safely(data, **LIMITS)) == 0


def test_a_big_jpeg_is_opened_at_a_fraction_of_its_size(opened):
    data = saved(picture(4032, 3024))
    decode_safely(data, long_edge=2048, **LIMITS)  # half would be less than we need
    decode_safely(data, long_edge=1024, **LIMITS)
    assert set(opened) == {(4032, 3024), (2016, 1512)}


def test_a_damaged_photo_is_refused_at_any_size():
    data = saved(picture(4032, 3024))
    for edge in (0, 2048, 256):
        with pytest.raises(ImageRejected):
            decode_safely(data[: len(data) // 2], long_edge=edge, **LIMITS)


def test_a_photo_and_its_smaller_copy_are_one_photo_to_the_weekly_limit():
    big = saved(picture(4032, 3024), turned=6)
    small = saved(decode_safely(big, long_edge=2048, **LIMITS))
    prints = {salted_fingerprint(decode_safely(d, long_edge=1024, **LIMITS), "salt") for d in (big, small)}
    assert len(prints) == 1


@pytest.mark.parametrize("size", [(8064, 6048), (8160, 6144), (8192, 6144)])  # "48 MP" and "50 MP" phones
def test_the_biggest_photos_phones_save_are_fixed(size, opened):
    c = TestClient(create_app(Settings(providers="fake")))
    r = post(c, saved(Image.new("L", size, 128)))
    assert r.status_code == 200
    assert size not in opened  # never all of it at once: that took 765 MB


def test_a_photo_past_the_pixel_limit_is_refused():
    c = TestClient(create_app(Settings(providers="fake")))
    assert post(c, saved(Image.new("L", (9000, 6000), 128))).status_code == 400
