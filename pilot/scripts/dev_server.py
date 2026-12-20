"""Run the check server for local testing where OpenStreetMap can't be reached.

Same app as ``byp.app``, except nearby towns come from a fixed list instead of
Overpass (whose connections are cut from the cloud container), streets are
skipped and names can't be confirmed on the map (so read signs count as
"couldn't check", which still fails them). For development only: real
deployments run ``byp.app:app``.

    BYP_PROVIDERS=live GEMINI_API_KEY=dummy \\
    BYP_DEV_TOWNS="Town A,Town B,Town C,..." \\
    BYP_ALLOWED_ORIGINS=http://localhost:5173 \\
    uvicorn scripts.dev_server:app --port 8000

The first town in BYP_DEV_TOWNS is treated as the true one.
"""

from __future__ import annotations

import logging
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import build_pipeline, create_app  # noqa: E402
from byp.config import get_settings  # noqa: E402
from byp.limits import CallBudget  # noqa: E402
from byp.providers.base import Option  # noqa: E402


class StaticTowns:
    """Stand-in for OsmClient when Overpass can't be reached."""

    def __init__(self, names: list[str]) -> None:
        self.options = [Option(f"t{i:03d}", n, 0.0, 0.0) for i, n in enumerate(names)]
        self.true_key = self.options[0].key if self.options else None
        random.shuffle(self.options)

    async def nearby_towns(self, lat, lon, n, radius_m):
        return self.options[:n], self.true_key

    async def nearby_streets(self, lat, lon, n, radius_m):
        return [], None

    async def confirm_clue(self, *a, **k):
        return None

    async def street_absent(self, *a, **k):
        # Overpass is blocked here, so the 25-mile check can't run. BYP_DEV_STREETS_ABSENT=1 lets
        # stand-in street names through anyway, to see how they look. Never set it on a real server.
        return True if os.environ.get("BYP_DEV_STREETS_ABSENT") == "1" else None


def _app():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    calls = CallBudget(settings.gemini_daily_max)
    pipeline = build_pipeline(settings, calls)
    towns = [t.strip() for t in os.environ.get("BYP_DEV_TOWNS", "").split(",") if t.strip()]
    if towns:
        pipeline.osm = StaticTowns(towns)
    return create_app(settings, pipeline=pipeline)


app = _app()
