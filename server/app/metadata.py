"""Read and strip location revealing metadata (EXIF, GPS, XMP) from photos."""
from __future__ import annotations

import io
from typing import Any

from PIL import ExifTags, Image

GPS_IFD = 0x8825
EXIF_IFD = 0x8769

# EXIF tags that leak who, where, or when.
SENSITIVE_TAGS = {
    "Make": "device",
    "Model": "device",
    "LensModel": "device",
    "BodySerialNumber": "device",
    "CameraOwnerName": "identity",
    "Artist": "identity",
    "Copyright": "identity",
    "Software": "device",
    "DateTime": "time",
    "DateTimeOriginal": "time",
    "DateTimeDigitized": "time",
    "OffsetTime": "time",
    "OffsetTimeOriginal": "time",
    "ImageUniqueID": "identity",
}


def _ratio(v: Any) -> float:
    try:
        return float(v)
    except TypeError:
        return float(v[0]) / float(v[1])


def _dms_to_deg(dms, ref: str) -> float:
    d, m, s = (_ratio(x) for x in dms)
    deg = d + m / 60.0 + s / 3600.0
    return -deg if ref in ("S", "W") else deg


def read_gps(img: Image.Image) -> dict | None:
    exif = img.getexif()
    gps = exif.get_ifd(GPS_IFD)
    if not gps:
        return None
    named = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps.items()}
    try:
        lat = _dms_to_deg(named["GPSLatitude"], named.get("GPSLatitudeRef", "N"))
        lon = _dms_to_deg(named["GPSLongitude"], named.get("GPSLongitudeRef", "E"))
    except (KeyError, ZeroDivisionError, TypeError, ValueError):
        return None
    out = {"lat": round(lat, 6), "lon": round(lon, 6)}
    if "GPSAltitude" in named:
        try:
            out["altitude_m"] = round(_ratio(named["GPSAltitude"]), 1)
        except (ZeroDivisionError, TypeError, ValueError):
            pass
    return out


def scan_metadata(img: Image.Image) -> dict:
    """Return every privacy relevant metadata finding in the image."""
    exif = img.getexif()
    findings: list[dict] = []

    gps = read_gps(img)
    if gps:
        findings.append({
            "kind": "gps",
            "severity": "critical",
            "detail": f"Exact GPS coordinates embedded: {gps['lat']}, {gps['lon']}",
            "value": gps,
        })

    merged = dict(exif.items())
    merged.update(exif.get_ifd(EXIF_IFD))
    for tag_id, value in merged.items():
        name = ExifTags.TAGS.get(tag_id, str(tag_id))
        if name in SENSITIVE_TAGS:
            if isinstance(value, bytes):
                value = value.decode(errors="ignore")
            findings.append({
                "kind": SENSITIVE_TAGS[name],
                "severity": "medium" if SENSITIVE_TAGS[name] != "identity" else "high",
                "detail": f"{name}: {value}",
                "value": str(value)[:200],
            })

    if "xmp" in img.info or "XML:com.adobe.xmp" in img.info:
        findings.append({"kind": "xmp", "severity": "medium",
                         "detail": "XMP metadata block present (can hold location and edit history)",
                         "value": None})
    if "comment" in img.info:
        findings.append({"kind": "comment", "severity": "low",
                         "detail": "Embedded comment field", "value": str(img.info["comment"])[:200]})

    return {"has_gps": gps is not None, "gps": gps, "findings": findings}


def strip_metadata(img: Image.Image) -> Image.Image:
    """Return a copy holding only pixels: no EXIF, GPS, XMP, ICC or comments.
    Orientation is applied to the pixels first so the photo still looks right."""
    from PIL import ImageOps

    img = ImageOps.exif_transpose(img)
    mode = img.mode if img.mode in ("RGB", "RGBA", "L") else "RGB"
    clean = Image.new(mode, img.size)
    clean.paste(img.convert(mode))
    return clean


def encode(img: Image.Image, fmt: str = "JPEG", quality: int = 92) -> bytes:
    buf = io.BytesIO()
    if fmt.upper() in ("JPEG", "JPG") and img.mode == "RGBA":
        img = img.convert("RGB")
    img.save(buf, format=fmt, quality=quality, exif=b"")
    return buf.getvalue()
