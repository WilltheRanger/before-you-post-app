"""Image handling: safe decode, metadata stripping, social-app re-encode.

Everything here works on bytes in memory. Nothing is written to disk.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import math
from dataclasses import dataclass

from PIL import ExifTags, Image, ImageCms, UnidentifiedImageError

# MPO: a JPEG with a second picture behind the first, as many phones save. We keep only the first.
ALLOWED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP"}
# iPhone photos. The phone normally converts these; with the "heic" extra
# installed the server reads them too. Decode only.
try:
    import pi_heif
except ImportError:
    pass
else:
    pi_heif.register_heif_opener()
    ALLOWED_FORMATS.add("HEIF")


class ImageRejected(ValueError):
    """The upload is not an image we accept. Message is safe to show."""


@dataclass(frozen=True)
class Box:
    """Normalised box, 0..1, as (x0, y0, x1, y1)."""

    x0: float
    y0: float
    x1: float
    y1: float

    def clamp(self) -> Box:
        def c(v: float) -> float:
            return min(1.0, max(0.0, v))

        x0, x1 = sorted((c(self.x0), c(self.x1)))
        y0, y1 = sorted((c(self.y0), c(self.y1)))
        return Box(x0, y0, x1, y1)

    def to_pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        b = self.clamp()
        return (
            round(b.x0 * width),
            round(b.y0 * height),
            round(b.x1 * width),
            round(b.y1 * height),
        )

    def as_list(self) -> list[float]:
        return [round(self.x0, 4), round(self.y0, 4), round(self.x1, 4), round(self.y1, 4)]


def box_from_gemini(box_2d: list[float]) -> Box | None:
    """Gemini returns [ymin, xmin, ymax, xmax] scaled to 0..1000."""
    if not isinstance(box_2d, (list, tuple)) or len(box_2d) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = (float(v) / 1000.0 for v in box_2d)
    except (TypeError, ValueError, OverflowError):
        return None
    return Box(xmin, ymin, xmax, ymax).clamp()


def decode_safely(data: bytes, *, max_bytes: int, max_pixels: int, long_edge: int = 0) -> Image.Image:
    """Decode an untrusted upload with size and pixel limits.

    Returns an RGB image with orientation applied and no metadata attached. Say with ``long_edge`` how much
    of it you need (0: all of it): the photo then comes back no larger than that, like ``shrink``, and a
    phone's biggest ones open in a fraction of the memory and time.
    """
    if not data:
        raise ImageRejected("empty upload")
    if len(data) > max_bytes:
        raise ImageRejected("file too large")
    # Guard against decompression bombs before any pixel is decoded.
    # Enforce the request's limit on the header, before decoding. Mutating
    # Pillow's global limit here would race other workers using a smaller cap.
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise ImageRejected("unsupported image format")
            if probe.format in ("PNG", "WEBP") and probe.is_animated:  # we would look at the first picture only
                raise ImageRejected("animated pictures are not supported")
            w, h = probe.size
            narrow, wide = sorted((w, h))
            # As it is or once it is shrunk: our own copy has to get through here too.
            if w * h > max_pixels or narrow < 16 or (long_edge and narrow * long_edge < 16 * wide):
                raise ImageRejected("image dimensions out of range")
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            if (room := SPARE * long_edge / max(w, h)) and room < 1:
                img.draft(None, (math.ceil(w * room), math.ceil(h * room)))  # JPEG only; others ignore it
            img.load()
            if img.mode == "RGB":  # turning and recolouring each take a copy, so do them on a small one
                img = shrink(img, long_edge)
            img = _upright(img)
            rgb = shrink(_on_white(img, _to_srgb(img)), long_edge)
    except ImageRejected:
        raise
    # (TypeError: a PNG's text field called "transparency", in place of what the file says about it)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, TypeError, ValueError, SyntaxError) as exc:
        raise ImageRejected("not a readable image") from exc
    # Re-create from raw pixels so no info dict (EXIF, XMP, ICC, thumbnails,
    # gain maps, depth maps) survives.
    return Image.frombytes("RGB", rgb.size, rgb.tobytes())


# A JPEG can be opened at a half, a quarter or an eighth of its size. It has to stay this much larger than
# what is needed, so that the last step down is a good one.
SPARE = 1.5

# How a photo is turned for each way of holding the camera that EXIF knows.
_TURNS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def _upright(img: Image.Image) -> Image.Image:
    """The photo, turned the way it was taken. ``ImageOps.exif_transpose`` also writes the EXIF block back, and
    fails on a tag it could read but can't write; nothing of that block is kept here."""
    try:
        turn = _TURNS.get(img.getexif().get(ExifTags.Base.Orientation))
    except Exception:  # noqa: BLE001 - whatever is wrong with that block, the picture is fine
        turn = None
    return img if turn is None else img.transpose(turn)


def _to_srgb(img: Image.Image) -> Image.Image:
    """Plain RGB that looks the same. Phones save wide-gamut colours with a
    profile; dropping the profile without converting would dull the photo."""
    icc = img.info.get("icc_profile")
    if isinstance(icc, bytes) and img.mode in ("RGB", "RGBA"):
        try:
            return ImageCms.profileToProfile(
                img.convert("RGB"), ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB")
            )
        except (ImageCms.PyCMSError, OSError, ValueError):
            pass
    if img.mode.startswith("I"):  # 16 bits of grey, which convert() cuts off at 255: nearly all of it would be white
        img = img.point(lambda v: v * (1 / 257)).convert("L")
    return img.convert("RGB")


def _on_white(img: Image.Image, rgb: Image.Image) -> Image.Image:
    """``rgb`` with the see-through parts of ``img`` white, like in the app. In the file, what somebody erased
    often still has its colours."""
    if not img.has_transparency_data:
        return rgb
    return Image.composite(rgb, Image.new("RGB", rgb.size, "white"), img.convert("RGBA").getchannel("A"))


def shrink(img: Image.Image, long_edge: int) -> Image.Image:
    """The photo with its longer side at most ``long_edge`` (0: as it is). Never enlarged."""
    w, h = img.size
    scale = long_edge / max(w, h)
    if not long_edge or scale >= 1.0:
        return img
    return img.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)


def social_compress(img: Image.Image, *, long_edge: int, quality: int) -> bytes:
    """Shrink and re-encode like a social app, with no metadata."""
    img = shrink(img, long_edge)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality, optimize=False, progressive=False)
    return out.getvalue()


def encode_jpeg(img: Image.Image, quality: int = 92) -> bytes:
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=quality)
    return out.getvalue()


def dhash(img: Image.Image, size: int = 8) -> bytes:
    """Difference hash: usually survives a light re-encode, unlike a byte hash.

    Best effort: it catches the same photo uploaded again, not a determined
    attacker who edits pixels between checks (the per-device and spend limits
    cover that)."""
    small = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = small.tobytes()
    bits = 0
    for row in range(size):
        base = row * (size + 1)
        for col in range(size):
            bits = (bits << 1) | (px[base + col] > px[base + col + 1])
    return bits.to_bytes(size * size // 8, "big")


def is_empty(img: Image.Image) -> bool:
    """Nothing but white or nothing but black: what a browser sends that failed to draw the photo."""
    low, high = zip(*img.getextrema(), strict=True)
    return min(low) > 250 or max(high) < 5


def salted_fingerprint(img: Image.Image, salt: str) -> str:
    """Keyed fingerprint so the stored value can't be matched to a photo
    without the server's salt."""
    return hmac.new(salt.encode(), dhash(img), hashlib.sha256).hexdigest()


def read_exif_gps(data: bytes) -> tuple[float, float] | None:
    """Read capture GPS from a file (eval tooling: labels pilot photos)."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            exif = img.getexif()
    except (UnidentifiedImageError, OSError):
        return None
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    if not gps:
        return None

    def to_deg(vals: tuple) -> float:
        d, m, s = (float(v) for v in vals)
        return d + m / 60 + s / 3600

    try:
        lat = to_deg(gps[2]) * (-1 if gps.get(1) in ("S", b"S") else 1)
        lon = to_deg(gps[4]) * (-1 if gps.get(3) in ("W", b"W") else 1)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return lat, lon
