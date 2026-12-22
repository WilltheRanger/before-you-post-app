"""Finders: look for one kind of clue and return where it is.

Each wraps a permissively licensed model that runs on a CPU, and imports it
only when it's switched on (``pip install -e ".[fix]"``). Licences are in
THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import io
import logging
import threading
from typing import Protocol

import numpy as np
from PIL import Image

from ..images import Box
from ..providers.fake import _dominant
from .regions import Region, classify_text, merge

# The text detector shrinks anything larger than this, which loses small
# distant signs, so bigger photos are also read in overlapping tiles. The
# photo we hand back (BYP_EXPORT_LONG_EDGE) fits in one.
TILE_PX = 2048
TILE_OVERLAP = 200
# One core of the server. Left alone, the reader starts a thread for each
# core of the machine it runs on, and they wait for each other.
THREADS = 2
# Left alone, it also enlarges a small picture until its shorter side has 736
# pixels. That is four times the work, and a sign cut out of a photo is read
# as well at this size.
SIGN_PX = 320


class Finder(Protocol):
    name: str

    def find(self, rgb: np.ndarray) -> list[Region]: ...


def _region(kind: str, corners, w: int, h: int, text: str | None = None) -> Region:
    pts = [(min(1.0, max(0.0, float(x) / w)), min(1.0, max(0.0, float(y) / h))) for x, y in corners]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return Region(kind, Box(min(xs), min(ys), max(xs), max(ys)), text, tuple(pts))


def _starts(size: int) -> list[int]:
    if size <= TILE_PX + TILE_OVERLAP:
        return [0]
    last = size - TILE_PX
    return sorted({*range(0, last, TILE_PX - TILE_OVERLAP), last})


class TextFinder:
    """Reads signs, house numbers and addresses with RapidOCR."""

    name = "text"

    def __init__(self, min_score: float = 0.6, engine=None) -> None:
        self._engine = engine or _reader()
        self._min_score = min_score
        self._signs = None
        self._one_at_a_time = threading.Lock()

    def find(self, rgb: np.ndarray) -> list[Region]:
        h, w = rgb.shape[:2]
        windows = [(x, y, TILE_PX, TILE_PX) for y in _starts(h) for x in _starts(w)]
        if len(windows) > 1:
            windows.insert(0, (0, 0, w, h))
        else:
            windows = [(0, 0, w, h)]
        found = []
        for x0, y0, tw, th in windows:
            tile = np.ascontiguousarray(rgb[y0 : y0 + th, x0 : x0 + tw, ::-1])  # it expects BGR
            res = self._engine(tile)
            if res.boxes is None or res.txts is None:
                continue
            for quad, text, score in zip(res.boxes, res.txts, res.scores):
                text = text.strip()
                if score < self._min_score or len(text) < 2:
                    continue
                found.append(
                    _region(classify_text(text), [(x + x0, y + y0) for x, y in quad.tolist()], w, h, text)
                )
        return merge(found)

    def lines(self, rgb: np.ndarray) -> list[Region]:
        """Every line of writing in a picture of one sign, with its corners, however badly it can be read."""
        h, w = rgb.shape[:2]
        with self._one_at_a_time:
            self._signs = self._signs or _reader(**{"Det.limit_side_len": SIGN_PX, "Global.use_cls": False})
            res = self._signs(np.ascontiguousarray(rgb[..., ::-1]))
        if getattr(res, "boxes", None) is None or getattr(res, "txts", None) is None:
            return []
        return [_region("text", quad.tolist(), w, h, text) for quad, text in zip(res.boxes, res.txts)]


def _reader(**more):
    from rapidocr import RapidOCR

    # It logs at INFO; nothing it reads may end up in our logs.
    logging.getLogger("RapidOCR").setLevel(logging.ERROR)
    return RapidOCR(
        params={
            "Global.log_level": "error",
            "Global.max_side_len": TILE_PX,
            "EngineConfig.onnxruntime.intra_op_num_threads": THREADS,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            **more,
        }
    )


class BarcodeFinder:
    """QR codes and boarding-pass barcodes, with ZXing."""

    name = "barcodes"
    # IATA boarding passes use these three 2D formats besides QR.
    _PASS_FORMATS = ("PDF417", "AZTEC", "DATAMATRIX")

    def __init__(self) -> None:
        import zxingcpp

        self._read = zxingcpp.read_barcodes

    def find(self, rgb: np.ndarray) -> list[Region]:
        h, w = rgb.shape[:2]
        out = []
        for code in self._read(Image.fromarray(rgb)):
            p = code.position
            corners = [(c.x, c.y) for c in (p.top_left, p.top_right, p.bottom_right, p.bottom_left)]
            fmt = str(code.format).upper().replace("_", "").replace(" ", "").replace("-", "")
            kind = "boarding_pass" if any(f in fmt for f in self._PASS_FORMATS) else "qr_code"
            # What the code says is never kept.
            out.append(_region(kind, corners, w, h))
        return out


class PlateFinder:
    """Licence plates, with open-image-models. Downloads its model on first use."""

    name = "plates"

    def __init__(self, model: str = "yolo-v9-t-640-license-plate-end2end", conf: float = 0.4) -> None:
        from open_image_models import create_detector

        self._detector = create_detector(
            model,
            conf_thresh=conf,
            # Its Core ML path fails on photos with no plate and reports that as "none found".
            providers=["CPUExecutionProvider"],
        )

    def find(self, rgb: np.ndarray) -> list[Region]:
        h, w = rgb.shape[:2]
        out = []
        for d in self._detector.predict(np.ascontiguousarray(rgb[:, :, ::-1])):
            b = d.bounding_box
            out.append(_region("license_plate", [(b.x1, b.y1), (b.x2, b.y1), (b.x2, b.y2), (b.x1, b.y2)], w, h))
        return out


class FakeFinder:
    """Offline: the same two clues the fake attacker reports on a red photo."""

    name = "fake"

    def find(self, rgb: np.ndarray) -> list[Region]:
        buf = io.BytesIO()
        Image.fromarray(rgb).resize((32, 32)).save(buf, "PNG")
        if _dominant(buf.getvalue()) != "red":
            return []
        return [
            Region("house_number", Box(0.40, 0.30, 0.55, 0.40), "1234"),
            Region("street_sign", Box(0.10, 0.05, 0.30, 0.12), "Test Street"),
        ]


def make_finders(names: str) -> list[Finder]:
    makers = {"text": TextFinder, "barcodes": BarcodeFinder, "plates": PlateFinder, "fake": FakeFinder}
    out: list[Finder] = []
    for name in (n.strip() for n in names.split(",")):
        if not name:
            continue
        if name not in makers:
            raise ValueError(f"unknown finder {name!r} in BYP_FINDERS")
        out.append(makers[name]())
    return out
