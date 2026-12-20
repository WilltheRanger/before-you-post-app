"""GeoCLIP as a free, local attacker for the benchmark (never in the app).

Optional: ``pip install -e ".[geoclip]"``. The package is imported only when
this attacker is asked for. The first run downloads the CLIP backbone from
Hugging Face; after that nothing leaves the machine.

It matches the photo against a fixed gallery of 100,000 coordinates, so it is
a region-level baseline, not a stand-in for an agent that reads signs. It
gives 3 guesses like the other attackers, and the same 3 on every run, so
``--runs 1`` is enough.
"""

from __future__ import annotations

import asyncio
import io

from byp.providers.base import AttackResult, Guess, Status

N_GUESSES = 3


class GeoClipAttacker:
    name = "geoclip"

    def __init__(self, model=None) -> None:
        if model is None:
            try:
                from geoclip import GeoCLIP
            except ImportError as exc:
                raise SystemExit('geoclip is not installed: pip install -e ".[geoclip]"') from exc
            model = GeoCLIP().eval()
        self._model = model
        self._lock = asyncio.Lock()  # one prediction at a time

    def _predict(self, image_jpeg: bytes) -> list[Guess]:
        # predict() hands its argument to PIL's Image.open, so a buffer works
        # and the photo is never written to disk.
        gps, _probs = self._model.predict(io.BytesIO(image_jpeg), top_k=N_GUESSES)
        return [Guess(float(lat), float(lon)) for lat, lon in gps.tolist()]

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        try:
            async with self._lock:
                guesses = await asyncio.to_thread(self._predict, image_jpeg)
        except Exception as exc:  # recorded as an error and retried, never a miss
            return AttackResult(status=Status.ERROR, detail=type(exc).__name__)
        return AttackResult(status=Status.OK, guesses=guesses)
