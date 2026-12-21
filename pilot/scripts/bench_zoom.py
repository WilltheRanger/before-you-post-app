"""How small can a sign get before the check misses it, and how much do the close-ups help?

Draws made-up street names, twelve to a picture, onto a fictional porch at the size of a phone photo
(4,032 x 3,024), hands the picture over the way the server does (2,048 px), and counts the names that
come back: from the one look at the whole photo, and with the close-ups added.

    GEMINI_API_KEY=... python scripts/bench_zoom.py --budget-usd 0.50   # the real clue finder
    python scripts/bench_zoom.py --reader ocr        # free, offline: a text reader (needs the "fix" extra)

For scale: 6-inch letters are about 16 px high in such a photo from 90 feet away, and 8 px from 180.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import random
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import build_spotter  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.images import Box, shrink  # noqa: E402
from byp.limits import CallBudget  # noqa: E402
from byp.providers.base import ClueFinding, Status  # noqa: E402
from byp.providers.spotter import Spotted  # noqa: E402
from byp.providers.zoom import ZoomSpotter  # noqa: E402

PORCH = Path(__file__).resolve().parents[2] / "web/src/assets/photos/porch.webp"
W, H = 4032, 3024
NAMES = (
    "MAPLE CT,LINDEN AVE,WILLOW LN,CEDAR ST,BIRCH RD,ASPEN DR,HAZEL WAY,JUNIPER PL,ALDER ST,POPLAR AVE,"
    "SPRUCE CT,LAUREL LN,ROWAN DR,HOLLY RD,ELM GROVE,CYPRESS ST"
).split(",")


def picture(letters: int, seed: int) -> tuple[Image.Image, list[str]]:
    """A phone-sized photo with twelve street signs whose capitals are ``letters`` pixels high."""
    rng = random.Random(seed)
    if PORCH.exists():
        porch = Image.open(PORCH).convert("RGB")
        top = porch.height // 10
        img = porch.crop((0, top, porch.width, top + porch.width * H // W)).resize((W, H), Image.BICUBIC)
    else:
        img = Image.new("RGB", (W, H), (120, 125, 118))
    font = ImageFont.load_default(size=100)
    x0, y0, _, y1 = font.getbbox("H")
    font = ImageFont.load_default(size=100 * letters / (y1 - y0))
    names = rng.sample(NAMES, 12)
    for i, name in enumerate(names):
        x0, y0, x1, y1 = font.getbbox(name)
        edge = 0.6 * letters
        sign = Image.new("RGBA", (round(x1 - x0 + 2 * edge), round(y1 - y0 + 2 * edge)), (20, 92, 60, 255))
        ImageDraw.Draw(sign).text((edge - x0, edge - y0), name, font=font, fill=(240, 242, 240, 255))
        sign = sign.rotate(rng.uniform(-4, 4), expand=True, resample=Image.BICUBIC)
        cx = (i % 4 + 0.5) * W / 4 + rng.uniform(-150, 150)
        cy = (i // 4 + 0.5) * H / 3 + rng.uniform(-150, 150)
        img.paste(sign, (round(cx - sign.width / 2), round(cy - sign.height / 2)), sign)
    img = img.filter(ImageFilter.GaussianBlur(1.1))  # a phone's lens and sensor
    noise = np.random.default_rng(seed).normal(0, 4, (H, W, 3)).astype(np.int16)
    return Image.fromarray(np.clip(np.asarray(img).astype(np.int16) + noise, 0, 255).astype(np.uint8)), names


def share_read(names: list[str], clues: list[ClueFinding]) -> int:
    """How many of the names came back, a wrong letter forgiven."""
    said = ["".join(c for c in (clue.text or "").upper() if c.isalnum()) for clue in clues]
    wanted = [n.replace(" ", "") for n in names]
    return sum(any(w in s or SequenceMatcher(None, w, s).ratio() > 0.85 for s in said) for w in wanted)


class Remembers:
    """Passes a look on and keeps its answer, so one zoomed look also says what a single one gives."""

    def __init__(self, inner) -> None:
        self.name, self._inner, self.last = inner.name, inner, None

    async def spot(self, rgb: np.ndarray) -> Spotted:
        self.last = await self._inner.spot(rgb)
        return self.last


class Reader:
    """A text reader instead of the paid model. It reads each picture in one pass, as a model does."""

    name = "ocr"

    def __init__(self) -> None:
        from rapidocr import RapidOCR

        self._engine = RapidOCR(params={"Global.log_level": "error"})

    async def spot(self, rgb: np.ndarray) -> Spotted:
        h, w = rgb.shape[:2]
        out = await asyncio.to_thread(self._engine, np.ascontiguousarray(rgb[..., ::-1]))
        found = [] if out.boxes is None or out.txts is None else zip(out.boxes, out.txts)
        return Spotted(
            Status.OK,
            [
                ClueFinding("street_sign", text, Box(*(quad.min(0) / (w, h)).tolist(), *(quad.max(0) / (w, h)).tolist()))
                for quad, text in found
            ],
        )


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--heights", default="8,12,16,24", help="letter heights in the full-size photo, px")
    ap.add_argument("--pictures", type=int, default=1, help="pictures per height, twelve signs each")
    ap.add_argument("--reader", choices=["gemini", "ocr"], default="gemini")
    ap.add_argument("--budget-usd", type=float, default=0.50)
    args = ap.parse_args(argv)
    settings = Settings(providers="live")
    if args.reader == "ocr":
        reader = Reader()
        zoom = ZoomSpotter(reader, reader, settings.zoom)
    else:
        zoom = build_spotter(settings, CallBudget(settings.gemini_daily_max))
    if not isinstance(zoom, ZoomSpotter):
        raise SystemExit("BYP_ZOOM is off")
    zoom.whole = whole = Remembers(zoom.whole)
    spent = 0.0
    print("letters   signs   one look   with close-ups")
    for letters in map(int, args.heights.split(",")):
        signs = once = closer = 0
        for seed in range(args.pictures):
            if spent >= args.budget_usd:
                print(f"stopped at the ${args.budget_usd:.2f} budget")
                return 0
            img, names = picture(letters, seed)
            sent = io.BytesIO()
            shrink(img, settings.finder_long_edge).save(sent, "JPEG", quality=settings.finder_jpeg_quality)
            out = await zoom.spot(np.asarray(Image.open(sent).convert("RGB")))
            spent += out.cost_usd
            if out.status is not Status.OK:
                print(f"no answer: {out.detail or out.status.value}")
                continue
            signs += len(names)
            once += share_read(names, whole.last.clues)
            closer += share_read(names, out.clues)
        if signs:
            print(f"{letters:4} px {signs:7} {once / signs:10.0%} {closer / signs:16.0%}")
    print(f"spent about ${spent:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
