"""Find hidden data saved inside a photo file: GPS, device, time, owner.

Findings say what kind of data is there, in plain words. They never carry the
value itself (no coordinates, names, serial numbers or dates), so they are
fine to return to the app and can't leak a location.

Nothing here removes the data. ``images.decode_safely`` rebuilds every photo
from raw pixels, so no EXIF, XMP, comment or thumbnail gets past it.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import ExifTags, Image

MESSAGES = {
    "gps": "Your photo has its exact GPS location saved in it.",
    "device": "The phone or camera that took this photo is saved in it.",
    "time": "The time this photo was taken is saved in it.",
    "owner": "A name or ID that could point to you is saved in this photo.",
    "xmp": "Your photo has an extra data block that can hold its location and edit history.",
    "comment": "A hidden comment is saved in this photo.",
    "credentials": "This photo carries content credentials, a signed record of how it was made.",
}

_TAG_KINDS = {
    "Make": "device",
    "Model": "device",
    "LensMake": "device",
    "LensModel": "device",
    "Software": "device",
    "DateTime": "time",
    "DateTimeOriginal": "time",
    "DateTimeDigitized": "time",
    "OffsetTime": "time",
    "OffsetTimeOriginal": "time",
    "BodySerialNumber": "owner",
    "LensSerialNumber": "owner",
    "CameraOwnerName": "owner",
    "Artist": "owner",
    "Copyright": "owner",
    "ImageUniqueID": "owner",
}
_GPS_LAT, _GPS_LON = 2, 4


@dataclass(frozen=True)
class HiddenData:
    kind: str

    @property
    def message(self) -> str:
        return MESSAGES[self.kind]


def scan_hidden_data(data: bytes) -> list[HiddenData]:
    """Kinds of hidden data in an image file, in a fixed order, once each.

    Call it on the uploaded bytes after ``decode_safely`` has accepted them.
    Broken metadata is skipped, never raised.
    """
    kinds: set[str] = set()
    try:
        with Image.open(io.BytesIO(data)) as img:
            info = dict(img.info)
            try:
                kinds |= _exif_kinds(img.getexif())
            except Exception:  # malformed EXIF raises many different types
                pass
    except (OSError, ValueError, SyntaxError):
        return []

    xmp = info.get("xmp") or info.get("XML:com.adobe.xmp")
    if xmp:
        kinds.add("xmp")
        raw = xmp if isinstance(xmp, bytes) else str(xmp).encode(errors="ignore")
        if b"GPSLatitude" in raw and b"GPSLongitude" in raw:
            kinds.add("gps")
    if info.get("comment") or info.get("Comment"):
        kinds.add("comment")
    if info.get("Author"):
        kinds.add("owner")
    # C2PA stores its signed record in a JUMBF box labelled "c2pa".
    if b"c2pa" in data and (b"jumb" in data or b"caBX" in data):
        kinds.add("credentials")
    return [HiddenData(k) for k in MESSAGES if k in kinds]


def _exif_kinds(exif: Image.Exif) -> set[str]:
    kinds: set[str] = set()
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if gps.get(_GPS_LAT) and gps.get(_GPS_LON):
        kinds.add("gps")
    tags = {**dict(exif.items()), **exif.get_ifd(ExifTags.IFD.Exif)}
    for tag_id, value in tags.items():
        kind = _TAG_KINDS.get(ExifTags.TAGS.get(tag_id, ""))
        if kind and str(value).strip("\x00 "):
            kinds.add(kind)
    return kinds
