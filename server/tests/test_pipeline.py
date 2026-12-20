import io
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["PRIVACY_MOCK"] = "1"

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from app import metadata  # noqa: E402
from app.main import app  # noqa: E402
from bench.run_benchmark import haversine_km, main as bench_main  # noqa: E402


def make_geotagged(lat=37.7749, lon=-122.4194) -> bytes:
    img = Image.new("RGB", (800, 600), (120, 160, 200))
    for x in range(300, 500):
        for y in range(300, 400):
            img.putpixel((x, y), (255, 255, 255) if (x // 10 + y // 10) % 2 else (0, 0, 0))
    exif = Image.Exif()
    exif[0x010F] = "Apple"
    exif[0x0110] = "iPhone 15"

    def dms(v):
        v = abs(v)
        d = int(v); m = int((v - d) * 60); s = round(((v - d) * 60 - m) * 60 * 100)
        return ((d, 1), (m, 1), (s, 100))
    from PIL import TiffImagePlugin
    gps = {1: "N" if lat >= 0 else "S", 2: tuple(TiffImagePlugin.IFDRational(*t) for t in dms(lat)),
           3: "E" if lon >= 0 else "W", 4: tuple(TiffImagePlugin.IFDRational(*t) for t in dms(lon))}
    exif[0x8825] = gps
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


def test_gps_read_and_strip():
    img = Image.open(io.BytesIO(make_geotagged()))
    meta = metadata.scan_metadata(img)
    assert meta["has_gps"]
    assert abs(meta["gps"]["lat"] - 37.7749) < 1e-3
    assert abs(meta["gps"]["lon"] + 122.4194) < 1e-3
    assert any("Apple" in f["detail"] for f in meta["findings"])
    cleaned = Image.open(io.BytesIO(metadata.encode(metadata.strip_metadata(img))))
    assert not metadata.scan_metadata(cleaned)["findings"]


def test_api_analyze_and_sanitize():
    c = TestClient(app)
    raw = make_geotagged()
    r = c.post("/api/analyze", files={"file": ("a.jpg", raw, "image/jpeg")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["metadata"]["has_gps"]
    assert body["risk"]["level"] in ("high", "critical")
    boxes = [cl["box"] for cl in body["vision"]["clues"]]
    r2 = c.post("/api/sanitize", files={"file": ("a.jpg", raw, "image/jpeg")},
                data={"boxes": json.dumps(boxes), "method": "pixelate"})
    assert r2.status_code == 200
    out = Image.open(io.BytesIO(r2.content))
    assert not metadata.scan_metadata(out)["findings"]
    assert out.size == (800, 600)


def test_bad_input():
    c = TestClient(app)
    assert c.post("/api/analyze", files={"file": ("x.jpg", b"nope", "image/jpeg")}).status_code == 400


def test_haversine():
    assert abs(haversine_km(37.7749, -122.4194, 34.0522, -118.2437) - 559) < 5


def test_benchmark_mock(tmp_path):
    (tmp_path / "a.jpg").write_bytes(make_geotagged())
    out = tmp_path / "r.csv"
    assert bench_main([str(tmp_path), "--out", str(out), "--mock"]) == 0
    assert out.exists()
