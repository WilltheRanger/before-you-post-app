"""Finders: look for one kind of clue and return where it is.

Each wraps a permissively licensed model that runs on a CPU, and imports it
only when it's switched on (``pip install -e ".[fix]"``). Licences are in
THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import io
import logging
import threading
from collections.abc import Generator
from dataclasses import dataclass
from typing import Protocol, TypeVar

import cv2
import numpy as np
from PIL import Image

from ..images import Box
from ..providers.fake import _dominant
from .regions import Region, classify_text, merge

T = TypeVar("T")
# Work that stops now and then (``yield``), so that somebody else's photo can go first.
Turns = Generator[None, None, T]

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
# A page of small print has hundreds of lines. After so many (a second of work) another photo gets its turn.
LINES_AT_A_TIME = 24
# When a line in an edited copy is one we know: its corners are where they were, give or take some pixels, and no spot
# of it has changed by more than a share of the line's own contrast. Saving a page again changes a spot by 3 or 4 of 255
# levels, and another digit by 20 or more in black print. In grey on grey that can be 4, so in doubt it is read again.
MOVED_PX, SPOT_PX, CHANGED, MOST_CHANGED = 2, 7, 0.08, 6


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


@dataclass
class Page:
    """What was read in a photo, for its edited copies: a line that looks the same still says the same."""

    pixels: np.ndarray
    corners: np.ndarray  # four for each line, in pixels
    says: list[tuple[str, float]]  # the text, and how sure the reader was

    def still(self, pixels: np.ndarray, line: np.ndarray) -> tuple[str, float] | None:
        """What a line in a copy says, if it is one of these. None: it has to be read."""
        if pixels.shape != self.pixels.shape:
            return None
        for i in np.flatnonzero(np.abs(self.corners - line).max(axis=(1, 2)) <= MOVED_PX):
            (x0, y0), (x1, y1) = np.floor(line.min(0)).astype(int), np.ceil(line.max(0)).astype(int) + 1
            here = slice(max(0, y0), max(0, y1)), slice(max(0, x0), max(0, x1))
            now, was = pixels[here], self.pixels[here]
            if not was.size:
                continue
            changed = cv2.blur(cv2.absdiff(now, was), (SPOT_PX, SPOT_PX)).max()
            if changed <= min(MOST_CHANGED, CHANGED * np.ptp(was)):
                return self.says[i]
        return None


def finish(work: Turns[T]) -> T:
    """All of it, in one go."""
    while True:
        try:
            next(work)
        except StopIteration as done:
            return done.value


class TextFinder:
    """Reads signs, house numbers and addresses with RapidOCR."""

    name = "text"

    def __init__(self, min_score: float = 0.6, engine=None) -> None:
        self._engine = engine or _reader()
        self._min_score = min_score
        self._signs = None
        self._one_at_a_time = threading.Lock()

    def find(self, rgb: np.ndarray) -> list[Region]:
        return finish(self.in_turns(rgb))

    def in_turns(self, rgb: np.ndarray, seen: dict | None = None) -> Turns[list[Region]]:
        """``find``, a few lines at a time. ``seen``: a dictionary to keep for the edited copies of this photo, whose
        unchanged lines then aren't read again."""
        seen = {} if seen is None else seen
        h, w = rgb.shape[:2]
        windows = [(x, y, TILE_PX, TILE_PX) for y in _starts(h) for x in _starts(w)]
        if len(windows) > 1:
            windows.insert(0, (0, 0, w, h))
        else:
            windows = [(0, 0, w, h)]
        found = []
        for x0, y0, tw, th in windows:
            lines = yield from self._read(rgb[y0 : y0 + th, x0 : x0 + tw], seen, (x0, y0, tw))
            for quad, text, score in lines:
                text = text.strip()
                if score < self._min_score or len(text) < 2:
                    continue
                found.append(
                    _region(classify_text(text), [(x + x0, y + y0) for x, y in quad.tolist()], w, h, text)
                )
        return merge(found)

    def _read(self, rgb: np.ndarray, seen: dict, place: tuple) -> Turns[list[tuple[np.ndarray, str, float]]]:
        """The corners, the text and the score of every line. This is what the engine does when it is called, but that
        would go through all of them without a stop."""
        from rapidocr.main import RapidOCRError
        from rapidocr.utils.process_img import map_boxes_to_original

        engine = self._engine
        photo, record = engine.preprocess_img(np.ascontiguousarray(rgb[..., ::-1]))  # it expects BGR
        try:
            cut, found = engine.detect_and_crop(photo, record)
        except RapidOCRError:
            return []  # nothing is written here
        lines, before = map_boxes_to_original(found.boxes, record, *rgb.shape[:2]), seen.get(place)
        says = [before.still(rgb, line) if before else None for line in lines]
        new = [i for i, known in enumerate(says) if known is None]
        if new:
            upright, sides = engine.cls_and_rotate([cut[i] for i in new])
            # It takes one level line in 200 to be upside down, and then reads 89401 as 10+68. Those are read both ways.
            turned = engine.get_rotated_180_flags(sides)
            to_read = [*zip(new, upright), *((i, cut[i]) for i, over in zip(new, turned) if over)]
            # In the engine's own order: lines read together get as much room as the longest of them needs.
            to_read.sort(key=lambda line: line[1].shape[1] / line[1].shape[0])
            for at in range(0, len(to_read), LINES_AT_A_TIME):
                if at:
                    yield
                some = to_read[at : at + LINES_AT_A_TIME]
                read = engine.recognize_txt([picture for _, picture in some])
                for (i, _), text, score in zip(some, read.txts, read.scores):
                    if says[i] is None or score > says[i][1]:
                        says[i] = text, score
        if before is None:
            seen[place] = Page(rgb, lines, says)
        return [(line, *said) for line, said in zip(lines, says)]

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
    """QR codes and boarding-pass barcodes, with ZXing, however they lie."""

    name = "barcodes"
    # IATA boarding passes use these three 2D formats besides QR.
    _PASS_FORMATS = ("PDF417", "Aztec", "DataMatrix")

    def __init__(self) -> None:
        from .codes import find_codes

        self._find = find_codes

    def find(self, rgb: np.ndarray) -> list[Region]:
        out = []
        for code in self._find(rgb):
            on_a_pass = any(f in code.format for f in self._PASS_FORMATS)
            # What the code says is never kept.
            out.append(_region("boarding_pass" if on_a_pass else "qr_code", code.corners, 1, 1))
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
