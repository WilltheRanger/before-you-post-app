import io
import os
import random

import pytest
from PIL import Image

os.environ["BYP_OPEN_MAP"] = "off"  # no test reads the real map files: see test_open_map.py for made-up ones


def make_jpeg(color=(120, 120, 120), size=(640, 480), seed: int | None = None, exif_gps: bool = False) -> bytes:
    """A test image. ``seed`` adds random blocks so fingerprints differ."""
    img = Image.new("RGB", size, color)
    if seed is not None:
        rng = random.Random(seed)
        px = img.load()
        for _ in range(40):
            x0, y0 = rng.randrange(size[0] - 40), rng.randrange(size[1] - 40)
            c = tuple(min(255, max(0, v + rng.randrange(-60, 60))) for v in color)
            for x in range(x0, x0 + 40):
                for y in range(y0, y0 + 40):
                    px[x, y] = c
    out = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        gps = exif.get_ifd(0x8825)
        gps[1] = "N"
        gps[2] = (10.0, 0.0, 10.0)
        gps[3] = "W"
        gps[4] = (140.0, 18.0, 36.0)
        img.save(out, "JPEG", exif=exif)
    else:
        img.save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def jpeg():
    return make_jpeg
