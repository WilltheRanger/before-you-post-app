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

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageChops

MESSAGES = {
    "gps": "Your photo has its exact GPS location saved in it.",
    "device": "The phone or camera that took this photo is saved in it.",
    "time": "The time this photo was taken is saved in it.",
    "owner": "A name or ID that could point to you is saved in this photo.",
    "xmp": "Your photo has an extra data block that can hold its location and edit history.",
    "comment": "Hidden text, such as a comment, is saved in this photo.",
    "credentials": "This photo carries content credentials, a signed record of how it was made.",
    "erased": "This photo has see-through parts that can still hold what was erased there.",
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
    "XPAuthor": "owner",
    "ImageDescription": "comment",
    "UserComment": "comment",
    "XPTitle": "comment",
    "XPComment": "comment",
    "XPSubject": "comment",
    "XPKeywords": "comment",
}
# Standard PNG text keywords; any other text counts as a comment.
_PNG_TEXT_KINDS = {"author": "owner", "copyright": "owner", "software": "device", "source": "device", "creation time": "time"}
_C2PA_BOX_ID = bytes.fromhex("d8fec3d61b0e483c92975828877ec481")
_GPS_POINTS = ((2, 4), (20, 22))  # latitude and longitude of the camera, and of where it was headed
_IPTC = 0x0404  # the older block for what XMP holds: city, street, state, country, names, dates
_UNSEEN = 16  # of 255: nobody notices a part that is this faint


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
    info: dict = {}
    text: dict[str, str] = {}
    try:
        with Image.open(io.BytesIO(data)) as img:
            info = dict(img.info)
            try:
                kinds |= _exif_kinds(img.getexif())
            except Exception:  # malformed EXIF raises many different types
                pass
            if img.format == "PNG":
                text = dict(img.text)  # reads to the end: text may follow the pixels
            if _still_there(img):
                kinds.add("erased")
    except (OSError, ValueError, SyntaxError, TypeError):
        pass  # what was found by then still counts

    xmp = info.get("xmp") or text.get("XML:com.adobe.xmp")
    if xmp:
        kinds.add("xmp")
    # ImageMagick saves every EXIF detail of a photo that becomes a PNG in a text field of its own, and whole blocks in hex.
    blocks = [_from_hex(value) for name, value in text.items() if name.startswith("Raw profile type ")]
    for block in blocks:
        if block.startswith(b"Exif\0\0"):
            kinds |= _exif_block_kinds(block)
    said = [xmp.decode("latin-1") if isinstance(xmp, bytes) else str(xmp), *text, *text.values()]
    said += [block.decode("latin-1") for block in blocks]
    for to in ("", "Dest"):
        if all(any(f"GPS{to}{way}" in s for s in said) for way in ("Latitude", "Longitude")):
            kinds.add("gps")
    photoshop = info.get("photoshop")
    if isinstance(photoshop, dict) and photoshop.get(_IPTC):  # or a PNG's text field with that name
        kinds.add("xmp")
    for key in text.keys() - {"XML:com.adobe.xmp"}:
        kinds.add(_PNG_TEXT_KINDS.get(key.lower(), "comment"))
    if info.get("comment"):
        kinds.add("comment")
    # C2PA stores its signed record in a JUMBF box labelled "c2pa"; HEIC and other
    # MP4-style files keep it in a box with this ID. Presence is all we report, so
    # there's no need to parse or verify it.
    if (b"c2pa" in data and (b"jumb" in data or b"caBX" in data)) or _C2PA_BOX_ID in data:
        kinds.add("credentials")
    return [HiddenData(k) for k in MESSAGES if k in kinds]


def _from_hex(text: str) -> bytes:
    """Three lines come before the digits: an empty one, the block's name and its length."""
    try:
        return bytes.fromhex("".join(text.split("\n")[3:]))
    except ValueError:
        return b""


def _exif_block_kinds(block: bytes) -> set[str]:
    try:
        exif = Image.Exif()
        exif.load(block)
        return _exif_kinds(exif)
    except Exception:  # malformed EXIF raises many different types
        return set()


def _still_there(img: Image.Image) -> bool:
    """Whether the pixels nobody can see have more than one colour. Where something was erased, some programs leave one
    plain colour. Others only make it see-through, or nearly, and anyone who gets the file can undo that."""
    if not img.has_transparency_data:
        return False
    img = img if img.mode == "RGBA" else img.convert("RGBA")
    alpha = img.getchannel("A")
    if alpha.getextrema()[0] >= _UNSEEN:
        return False
    # The soft edge around a cut-out has a faint pixel or two as well. They hide nothing.
    # (Pillow has a filter for this too, but no other photo on the server gets anywhere while that one works.)
    faint = Image.fromarray(cv2.erode(np.asarray(alpha.point(lambda a: 255 * (a < _UNSEEN))), np.ones((5, 5), np.uint8)))
    count = img.histogram(ImageChops.lighter(faint, alpha.point(lambda a: 255 * (a == 0))))
    return any(sum(n > 0 for n in count[band : band + 256]) > 1 for band in (0, 256, 512))


def _exif_kinds(exif: Image.Exif) -> set[str]:
    kinds: set[str] = set()
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if any(gps.get(lat) and gps.get(lon) for lat, lon in _GPS_POINTS):
        kinds.add("gps")
    tags = {**dict(exif.items()), **exif.get_ifd(ExifTags.IFD.Exif)}
    for tag_id, value in tags.items():
        kind = _TAG_KINDS.get(ExifTags.TAGS.get(tag_id, ""))
        if isinstance(value, bytes):  # (a user comment starts with the name of its alphabet)
            value = value[8 if tag_id == ExifTags.Base.UserComment else 0 :].decode("latin-1")
        if kind and str(value).strip("\x00 "):
            kinds.add(kind)
    return kinds
