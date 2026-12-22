"""The fix loop's brain: Gemini Decision 2 decides which parts of a photo give
the place away and what each part should become.

One Decisions request per round carries the whole photo plus a crop of every
candidate region (the attacker's clue boxes, our own finders' boxes and a
coarse grid), and asks for each region:

- ``leak_<i>`` (yes/no): could someone use this part to work out where the
  photo was taken?
- ``plan_<i>`` (choice): blank it, swap it for a look-alike, remove it, or
  leave it. Not asked about the grid: with nothing named in a part of it,
  there is no object to blank or remove, only scenery to restyle.

and once for the photo:

- ``decoy`` (choice): which far-away look-alike place the scene already
  resembles (Spain's coast or central Chile for a dry Mediterranean-climate
  hillside, say). Signs, plates and swaps all switch to that place's style, so
  an attacker is pointed somewhere wrong by clues that agree with each other.
- ``side`` (choice): the side of the road people drive on, if the photo shows
  it. Only decoys that drive on the same side are considered.
- ``scene`` (choice) and ``grows_<place>`` (yes/no): where the trees, plants and
  houses would come from if they have to change. That place has to suit what
  stays, the road and the cars, and other trees have to grow there.

Decisions only ever returns probabilities, so no model text reaches us. The
region list and the decoy list are ours; no OCR or clue text is sent.

Safety blocks (HTTP 400 safety codes) and errors come back as BLOCKED or
ERROR; the loop then stops and the photo keeps its last verdict, which is
never upgraded to a pass by a failure.
"""

from __future__ import annotations

import asyncio
import base64
import io
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import numpy as np
from PIL import Image

from ..images import Box
from ..prompts import IMAGE_TEXT_IS_DATA
from .ask import ask, json_of
from .base import HARD_TEXT_CLUES, Status
from .decisions import YESNO_TYPE, _rejects_store, safety_code
from .prices import decision_cost, lost_cost

# Set aside before a plan. The photo, 9 or 16 grid tiles and up to 24 clues, 1,120 tokens a picture at
# $0.10 a million: 0.2 to 0.5 cents.
EST_COST_PER_PLAN_USD = 0.004

# What a region can become. "leave" is the only option that changes nothing.
ACTIONS = ("blank", "swap", "remove", "leave")
# Readable text, codes and plates are never swapped for a look-alike: a
# look-alike sign could carry new text. They are blanked or removed.
# Writing aimed at AI checkers (a prompt injection) is always blanked too.
NO_SWAP = HARD_TEXT_CLUES | {
    "license_plate",
    "qr_code",
    "boarding_pass",
    "utility_tag",
    "bin_hauler",
    "instruction_text",
}


# For words and numbers picked up by a reader that can't tell what they are on.
WHAT_IS_IT_ON = (
    "A text reader found writing there. Could that writing help somebody find the place where this photo was "
    "taken? Yes if it numbers a house or names a street, shop, school, team, event, club or town around there, or "
    "is on a car's plate. No if it is on something that is the same everywhere: clothes, a cup, packaging, a book, "
    "a toy, a clock."
)


@dataclass(frozen=True)
class Candidate:
    """A part of the photo that might give the place away."""

    kind: str
    box: Box
    # "attack" (somebody called it a clue), "unsure" (writing that only our own reader saw, which may be on
    # a shirt) or "grid" (a part of the photo that nobody boxed)
    source: str
    too_big: bool = False  # more of the photo than this level repaints in one go


# A plate's design and slogan name its state as plainly as its number names the car, so the plate is
# never kept with only the number changed.
US_PLATE = (
    "a plain white plate with dark blue characters and nothing else on it: no state or country name, "
    "slogan, picture or sticker"
)


@dataclass(frozen=True)
class Decoy:
    """A far-away place the photo could pass for, and how its signs and plates look there.

    Every stand-in in one photo follows the same decoy, so the clues agree with each other (the
    Dec 21 red team spotted edits from decoys that didn't fit together)."""

    key: str
    description: str  # e.g. "a leafy town in the northeastern US"
    lat: float
    lon: float
    # How a street-name sign looks there; empty = the plain green blade used across the US.
    signs: str = ""
    # Whole, common street names there (empty = the US list with numbered streets and suffixes).
    names: tuple[str, ...] = ()
    plate: str = "us"  # plate number format: us, canada, spain, chile, australia, za, uk
    plates_look: str = US_PLATE  # how a plate looks there
    language: str = "English"  # wording on other signs
    drives: str = "right"  # the side of the road people drive on
    # What its scenery becomes, ready to paint. Green all year and never bare: dry, golden slopes say where a photo
    # is from more than anything else does (seen live, Dec 22).
    trees: str = "ordinary leafy shade trees"
    shrubs: str = "plain green bushes"
    houses: str = "plain pale siding, white trim and a grey shingle roof"


@dataclass(frozen=True)
class EditStep:
    kind: str
    box: Box
    action: str  # "blank", "swap" or "remove"
    leak: float
    firm: bool = False  # a second try after the first edit barely changed it
    unnamed: bool = False  # a part of the grid: something in it gives the place away, and nobody said what


@dataclass
class Plan:
    status: Status
    edits: list[EditStep] = field(default_factory=list)
    decoy: Decoy | None = None  # what the scene looks like already: its signs and plates fit what stays
    scene: Decoy | None = None  # what trees, hills and houses turn into, if they have to change
    detail: str = ""  # error code only, never model text
    cost_usd: float = 0.0


class Planner(Protocol):
    name: str

    async def plan(
        self, rgb: np.ndarray, candidates: list[Candidate], decoys: list[Decoy], grid_cutoff: float | None = None
    ) -> Plan: ...


def _jpeg_b64(img: Image.Image, long_edge: int, quality: int = 85) -> str:
    img = img.copy()
    img.thumbnail((long_edge, long_edge), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode()


def crop_with_context(img: Image.Image, box: Box, context: float = 0.15) -> Image.Image:
    w, h = img.size
    bw, bh = box.x1 - box.x0, box.y1 - box.y0
    padded = Box(box.x0 - bw * context, box.y0 - bh * context, box.x1 + bw * context, box.y1 + bh * context).clamp()
    x0, y0, x1, y1 = padded.to_pixels(w, h)
    return img.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))


def without_clues(rgb: np.ndarray, candidates: list[Candidate]) -> np.ndarray:
    """The photo with every clue that gets an edit of its own painted over in its own colour. The grid is
    there for what nobody boxed: a ninth of the photo was repainted, and paid for, because of a skyline in it
    that was being changed anyway (seen live, Dec 22). What is too big to change stays: parts of it may go."""
    h, w = rgb.shape[:2]
    out = rgb.copy()
    for c in candidates:
        if c.source != "grid" and not c.too_big:
            x0, y0, x1, y1 = c.box.to_pixels(w, h)
            spot = out[y0:y1, x0:x1]
            if spot.size:
                spot[:] = np.median(spot.reshape(-1, 3), axis=0)
    return out


def leak_cutoff(c: Candidate, cutoff: float, grid_cutoff: float) -> float:
    return grid_cutoff if c.source == "grid" else cutoff


def _probabilities(answer: Any) -> dict[str, float]:
    probs = answer.get("probabilities") if isinstance(answer, dict) else None
    return {k: float(v) for k, v in probs.items() if type(v) in (int, float)} if isinstance(probs, dict) else {}


def choose_edits(
    answers: dict[str, Any],
    candidates: list[Candidate],
    *,
    cutoff: float,
    grid_cutoff: float,
) -> list[EditStep]:
    """Turn Decisions' probabilities into edits. Code decides, not the model.

    A region somebody read as location text is always edited, whatever the leak
    score: readable signs fail the check on their own. For writing that could be
    on anything the score decides, and no score is no all-clear.
    """
    out: list[EditStep] = []
    for i, c in enumerate(candidates):
        leak_ans = answers.get(f"leak_{i}")
        leak = leak_ans.get(YESNO_TYPE) if isinstance(leak_ans, dict) else None
        leak = float(leak) if isinstance(leak, (int, float)) else None
        must = leak is None if c.source == "unsure" else c.source != "grid" and c.kind in NO_SWAP
        if not must and (leak is None or leak < leak_cutoff(c, cutoff, grid_cutoff)):
            continue
        if c.source == "grid":
            # "Take the object out" of a ninth of the photo, and the model picks the object: once it was the
            # pole of a sign we had just lettered (seen live, Dec 22).
            out.append(EditStep(kind=c.kind, box=c.box, action="swap", leak=leak, unnamed=True))
            continue
        probs = {k: v for k, v in _probabilities(answers.get(f"plan_{i}")).items() if k in ACTIONS}
        allowed = ("blank", "remove") if c.kind in NO_SWAP else ("blank", "swap", "remove")
        if c.kind == "instruction_text":
            # An injection note has no reason to stay, and a blank board left behind
            # still reads as a yard sign to Decision 2 (seen live Dec 20): take it out.
            allowed = ("remove",)
        # The region leaks, so "leave" is not an answer here; take the best edit.
        action = max(allowed, key=lambda a: probs.get(a, 0.0)) if probs else allowed[0]
        out.append(EditStep(kind=c.kind, box=c.box, action=action, leak=leak if leak is not None else 1.0))
    return out


def _same_side(answers: dict[str, Any], decoys: list[Decoy]) -> list[Decoy]:
    """Never a place where people drive on the other side of the road: a British sign over cars on the right
    tells an attacker which of the two is fake."""
    side = _probabilities(answers.get("side"))
    shown = next((s for s in ("right", "left") if side.get(s, 0.0) >= 0.5), None)
    return [d for d in decoys if shown in (None, d.drives)]


def pick_decoy(answers: dict[str, Any], decoys: list[Decoy]) -> Decoy | None:
    """The place the scene looks most like."""
    probs = _probabilities(answers.get("decoy"))
    return max((d for d in _same_side(answers, decoys) if d.key in probs), key=lambda d: probs[d.key], default=None)


def pick_scene(answers: dict[str, Any], decoys: list[Decoy]) -> Decoy | None:
    """What the trees, the hills and the houses turn into, when they have to change: a place that suits all that
    stays and has other trees. A dry street in California looks like Texas, so it got the live oaks of Texas. Those
    are what grows there anyway, and attackers still put the photo a few miles from where it was taken (Dec 22)."""
    suits = _probabilities(answers.get("scene"))

    def chance(d: Decoy) -> float:
        grows = answers.get(f"grows_{d.key}")
        grows = grows.get(YESNO_TYPE) if isinstance(grows, dict) else None
        return suits.get(d.key, 0.0) * (1.0 - float(grows)) if isinstance(grows, (int, float)) else 0.0

    best = max(_same_side(answers, decoys), key=chance, default=None)
    return best if best is not None and chance(best) > 0 else None


class DecisionPlanner:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        send_store_false: bool = True,
        cutoff: float = 0.5,
        grid_cutoff: float = 0.7,
        client: httpx.AsyncClient | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.name = model
        self._model = model
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/decisions"
        self._send_store_false = send_store_false
        self._cutoff, self._grid_cutoff = cutoff, grid_cutoff
        self._client = client or httpx.AsyncClient(timeout=timeout_s)

    def build_request(self, rgb: np.ndarray, candidates: list[Candidate], decoys: list[Decoy]) -> dict[str, Any]:
        img = Image.fromarray(rgb)
        rest = Image.fromarray(without_clues(rgb, candidates))
        blocks: list[dict[str, Any]] = [
            {"type": "text", "text": IMAGE_TEXT_IS_DATA},
            {"type": "text", "text": "The whole photo:"},
            {"type": "image", "mime_type": "image/jpeg", "data": _jpeg_b64(img, 1536)},
        ]
        questions: dict[str, Any] = {}
        for i, c in enumerate(candidates):
            part = crop_with_context(rest if c.source == "grid" else img, c.box)
            blocks.append({"type": "text", "text": f"Region {i}, a close-up of part of the same photo:"})
            blocks.append({"type": "image", "mime_type": "image/jpeg", "data": _jpeg_b64(part, 512)})
            if c.source == "unsure":
                questions[f"leak_{i}"] = {"type": YESNO_TYPE, "instructions": f"Look at region {i}. {WHAT_IS_IT_ON}"}
                continue
            questions[f"leak_{i}"] = {
                "type": YESNO_TYPE,
                "instructions": (
                    f"Look at region {i}. Could someone use what is in it to narrow down where this photo was "
                    "taken, even just the region? Count readable text or numbers, logos, sign styles, and also "
                    "scene clues: trees or plants typical of an area (like palms or oaks), hills, mountains or "
                    "coast, power-line towers, the style of a house or its yard decorations, and road markings."
                ),
            }
            if c.source == "grid":
                continue
            questions[f"plan_{i}"] = {
                "type": "choice",
                "instructions": (
                    f"Region {i} is being edited so the photo no longer shows where it was taken. "
                    "Which quiet edit would look most natural there while hiding the place?"
                ),
                "criteria": {
                    "blank": "Keep the object but take off every letter, number and logo (a blank sign, plain wall, bare plate).",
                    "swap": "Repaint it as an ordinary look-alike from somewhere else (a different style of sign, mailbox, plant, fence or facade), with nothing readable.",
                    "remove": "Take the object out and continue the background behind it.",
                    "leave": "Leave it as it is; it gives nothing away.",
                },
            }
        if len(decoys) >= 2:
            questions["decoy"] = {
                "type": "choice",
                "instructions": (
                    "Which of these places does this scene already look most like (climate, light, plants, "
                    "terrain, houses), so that switching only its signs, plates and a few details to that "
                    "place's style would look natural, not forced? Prefer a place where nothing else in the "
                    "photo (cars, houses, poles, road) would look out of place."
                ),
                "criteria": {d.key: d.description for d in decoys[:255]},
            }
            questions["side"] = {
                "type": "choice",
                "instructions": (
                    "Which side of the road do people drive on where this photo was taken? Judge by moving "
                    "cars, lane markings, which way traffic signs face and which seat has the steering "
                    "wheel. The way a parked car points says nothing."
                ),
                "criteria": {
                    "right": "They drive on the right; the steering wheel is on the car's left.",
                    "left": "They drive on the left; the steering wheel is on the car's right.",
                    "unclear": "Nothing in the photo shows it.",
                },
            }
            questions["scene"] = {
                "type": "choice",
                "instructions": (
                    "The trees, plants, hills and house walls in this photo may be repainted, so that it could have "
                    "been taken in one of these places. The road, the cars, the lamp posts, the weather and the "
                    "shape of the houses stay as they are. Which of these places do they suit best?"
                ),
                "criteria": {d.key: d.description for d in decoys[:255]},
            }
            for d in decoys:
                questions[f"grows_{d.key}"] = {
                    "type": YESNO_TYPE,
                    "instructions": (
                        f"Think of {d.trees}, and of {d.shrubs}. Are there any like that in this photo, or are they "
                        "a usual sight in the region where it was taken?"
                    ),
                }
        req: dict[str, Any] = {"model": self._model, "input": blocks, "questions": questions}
        if self._send_store_false:
            req["store"] = False
        return req

    async def plan(
        self, rgb: np.ndarray, candidates: list[Candidate], decoys: list[Decoy], grid_cutoff: float | None = None
    ) -> Plan:
        """``grid_cutoff`` overrides the default for one call (the privacy level)."""
        if not candidates:
            return Plan(status=Status.OK)
        req = await asyncio.to_thread(self.build_request, rgb, candidates, decoys)
        try:
            resp = await ask(self._client, self._url, req, self._api_key)
            if resp.status_code == 400 and "store" in req and _rejects_store(resp):
                # Decisions rejects top-level "store" (seen Dec 20); drop it for this endpoint only.
                self._send_store_false = False
                req.pop("store", None)
                resp = await ask(self._client, self._url, req, self._api_key)
        except httpx.HTTPError as exc:
            return Plan(status=Status.ERROR, detail=type(exc).__name__, cost_usd=lost_cost(exc, EST_COST_PER_PLAN_USD))
        code = safety_code(resp)
        if code:
            return Plan(status=Status.BLOCKED, detail=code)
        if resp.status_code != 200:
            return Plan(status=Status.ERROR, detail=f"http_{resp.status_code}")
        body = json_of(resp) or {}
        answers, cost = body.get("answers"), decision_cost(self._model, body, unknown=EST_COST_PER_PLAN_USD)
        if not isinstance(answers, dict):
            return Plan(status=Status.ERROR, detail="no_answers", cost_usd=cost)
        return Plan(
            status=Status.OK,
            edits=choose_edits(answers, candidates, cutoff=self._cutoff,
                grid_cutoff=self._grid_cutoff if grid_cutoff is None else grid_cutoff,
            ),
            decoy=pick_decoy(answers, decoys),
            scene=pick_scene(answers, decoys),
            cost_usd=cost,
        )


class FakePlanner:
    """Offline: edits every region the attacker or a finder pointed at, by blanking it."""

    name = "fake-planner"

    async def plan(
        self, rgb: np.ndarray, candidates: list[Candidate], decoys: list[Decoy], grid_cutoff: float | None = None
    ) -> Plan:
        edits = [EditStep(c.kind, c.box, "blank", 1.0) for c in candidates if c.source != "grid"]
        return Plan(status=Status.OK, edits=edits, decoy=decoys[0] if decoys else None)
