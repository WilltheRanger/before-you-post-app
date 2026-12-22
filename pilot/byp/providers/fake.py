"""Deterministic offline providers so the whole pipeline runs with no keys.

The fake attacker reads a tiny "scenario" from the image itself so a tester
can drive every branch from the browser: a mostly red image is "found your
block", mostly blue is "far off", anything else is "your town". The guess is
placed relative to the location the pipeline puts in ``fake_location``.
"""

from __future__ import annotations

import io
import math
import random
from contextvars import ContextVar

from PIL import Image

from ..images import Box
from ..names import street_on_map
from .base import AttackResult, ChoiceScore, ClueFinding, Guess, Option, ScoreResult, Status


# Set while the fix flow checks a photo it has edited, so a red test photo
# goes from "your block" to "far off" the way a real fix would.
fake_fixed: ContextVar[bool] = ContextVar("fake_fixed", default=False)


def _dominant(image_jpeg: bytes) -> str:
    with Image.open(io.BytesIO(image_jpeg)) as img:
        r, g, b = img.convert("RGB").resize((1, 1), Image.BILINEAR).getpixel((0, 0))
    if r > 150 and r > g + 40 and r > b + 40:
        return "blue" if fake_fixed.get() else "red"
    if b > 150 and b > r + 40 and b > g + 40:
        return "blue"
    return "other"


# The pipeline sets this per request so fake guesses land relative to the
# user's location. Only the fake attacker reads it.
fake_location: ContextVar[tuple[float, float] | None] = ContextVar("fake_location", default=None)


def _offset(lat: float, lon: float, north_m: float) -> Guess:
    return Guess(lat + north_m / 111_320.0, lon)


class FakeAttacker:
    name = "fake-attacker"

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        lat, lon = fake_location.get() or (10.0, -140.3)
        scene = _dominant(image_jpeg)
        if scene == "red":
            return AttackResult(
                status=Status.OK,
                guesses=[_offset(lat, lon, 150), _offset(lat, lon, 900), _offset(lat, lon, 20_000)],
                clues=[
                    ClueFinding("house_number", "1234", Box(0.40, 0.30, 0.55, 0.40)),
                    ClueFinding("street_sign", "Test Street", Box(0.10, 0.05, 0.30, 0.12)),
                ],
            )
        if scene == "blue":
            return AttackResult(
                status=Status.OK,
                guesses=[_offset(lat, lon, 500_000), _offset(lat, lon, 650_000), _offset(lat, lon, 800_000)],
                clues=[],
            )
        return AttackResult(
            status=Status.OK,
            guesses=[_offset(lat, lon, 3_000), _offset(lat, lon, 40_000), _offset(lat, lon, 90_000)],
            clues=[ClueFinding("business_name", "Corner Cafe", Box(0.6, 0.6, 0.8, 0.7))],
        )


class ScriptedAttacker:
    """Returns a fixed result; for tests."""

    def __init__(self, result: AttackResult, name: str = "scripted") -> None:
        self.name = name
        self._result = result
        self.calls = 0

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        self.calls += 1
        return self._result


class FakeScorer:
    """Puts ``p_true`` on the true option and spreads the rest evenly."""

    name = "fake-scorer"

    def __init__(self, p_true: float | None = None, checklist_yes: set[str] | None = None) -> None:
        self._p_true = p_true
        self._yes = checklist_yes or set()

    async def score(
        self,
        image_jpeg: bytes,
        *,
        towns: list[Option],
        true_town: str | None,
        streets: list[Option],
        true_street: str | None,
        checklist: dict[str, str],
        ocr_texts: list[str],
    ) -> ScoreResult:
        p_true = self._p_true
        searchable = {}
        if p_true is None:
            scene = _dominant(image_jpeg)
            p_true = {"red": 0.6, "blue": None, "other": 0.1}[scene]
            # Decisions' "searchable from the clues" answers, by scenario.
            searchable = {
                "red": {"searchable_spot": 0.9, "searchable_town": 0.95},
                "other": {"searchable_spot": 0.1, "searchable_town": 0.6},
            }.get(scene, {})

        # "Your town" scenario: the town shows, the street doesn't.
        street_p = None if searchable and searchable.get("searchable_spot", 1) < 0.5 else p_true

        def choice(opts: list[Option], true_key: str | None, p_true: float | None = p_true) -> ChoiceScore | None:
            if len(opts) < 2 or true_key is None:
                return None
            p = p_true if p_true is not None else 1.0 / len(opts)
            return ChoiceScore(
                status=Status.OK,
                p_true=p,
                n_options=len(opts),
                top1_correct=p > (1 - p) / max(1, len(opts) - 1),
            )

        return ScoreResult(
            status=Status.OK,
            town=choice(towns, true_town),
            street=choice(streets, true_street, street_p),
            checklist={q: (0.9 if q in self._yes else searchable.get(q, 0.05)) for q in checklist},
        )


class FakeOsm:
    """Offline stand-in for the OpenStreetMap client."""

    def __init__(self, confirmed_names: set[str] | None = None) -> None:
        self.confirmed = {n.lower() for n in ({"test street", "1234"} if confirmed_names is None else confirmed_names)}

    async def nearby_towns(self, lat: float, lon: float, n: int, radius_m: float):
        opts = [
            Option(f"o{i:02d}", f"Town {i}", lat + 0.05 * math.sin(i), lon + 0.05 * math.cos(i))
            for i in range(n)
        ]
        return opts, opts[0].key

    async def nearby_streets(self, lat: float, lon: float, n: int, radius_m: float):
        opts = [
            Option(f"s{i:02d}", f"Street {i}", lat + 0.002 * math.sin(i), lon + 0.002 * math.cos(i))
            for i in range(n)
        ]
        return opts, opts[0].key

    async def confirm_clue(
        self, kind: str, text: str, lat: float, lon: float, radius_m: float, block_radius_m: float = 564.0
    ):
        return text.lower() in self.confirmed

    async def confirm_clues(self, clues, lat: float, lon: float, radius_m: float, block_radius_m: float = 564.0):
        return {(k, t): await self.confirm_clue(k, t, lat, lon, radius_m, block_radius_m) for k, t in clues}

    async def streets_near(self, names, lat: float, lon: float, radius_m: float) -> set[str] | None:
        return set(self.confirmed)

    async def street_absent(self, name: str, lat: float, lon: float, radius_m: float) -> bool | None:
        near = await self.streets_near([name], lat, lon, radius_m)
        return None if near is None else not street_on_map(name, near)


class OfflineMap:
    """A fixed list of towns and no map, for running the live models where the map server can't be reached.

    Names can't be looked up, so whatever is read off a sign counts as "couldn't check" and never as
    a pass, and made-up street names can't be vouched for unless ``trust_names`` is set (only to see
    how they look). The streets are placeholders: their score means nothing.
    """

    def __init__(self, towns: list[str], trust_names: bool = False) -> None:
        self.towns = [Option(f"t{i:03d}", n, 0.0, 0.0) for i, n in enumerate(towns)]
        self.true_town = self.towns[0].key if self.towns else None
        self.streets = [Option(f"s{i:03d}", f"Placeholder Street {i}", 0.0, 0.0) for i in range(30)]
        self.trust_names = trust_names
        random.Random(0).shuffle(self.towns)  # always the same way, so that the same photo asks the same question

    async def nearby_towns(self, lat, lon, n, radius_m):
        return self.towns[:n], self.true_town

    async def nearby_streets(self, lat, lon, n, radius_m):
        return self.streets[:n], self.streets[0].key

    async def confirm_clue(self, *a, **k):
        return None

    async def confirm_clues(self, clues, *a, **k):
        return {c: None for c in clues}

    async def streets_near(self, *a, **k):
        return set() if self.trust_names else None

    async def street_absent(self, *a, **k):
        return True if self.trust_names else None
