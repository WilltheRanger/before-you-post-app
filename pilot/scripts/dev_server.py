"""Run the check server for local testing where OpenStreetMap can't be reached.

Same app as ``byp.app``, except nearby towns come from a fixed list instead of
Overpass (whose connections are cut from the cloud container), streets are
placeholders and names can't be confirmed on the map (so read signs count as
"couldn't check", which still fails them). For development only: real
deployments run ``byp.app:app``.

    BYP_PROVIDERS=live GEMINI_API_KEY=dummy \\
    BYP_DEV_TOWNS="Town A,Town B,Town C,..." \\
    BYP_ALLOWED_ORIGINS=http://localhost:5173 \\
    uvicorn scripts.dev_server:app --port 8000

The first town in BYP_DEV_TOWNS is treated as the true one.

With BYP_DEV_REPLAY=1 the same photo is only paid for once: every reply is kept in out/replay and given
again when the same request comes back (scripts/replay.py). Made-up photos only, as it keeps what the
models said about them. Without a list of towns, nothing in the photo is nearby then.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

from replay import Tape  # noqa: E402

from byp.app import build_pipeline, create_app  # noqa: E402
from byp.config import get_settings  # noqa: E402
from byp.limits import CallBudget  # noqa: E402
from byp.providers.fake import OfflineMap  # noqa: E402


def _app():
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    calls = CallBudget(settings.gemini_daily_max)
    fixer = None
    if os.environ.get("BYP_DEV_REPLAY") == "1":
        pipeline, fixer = Tape(settings.daily_spend_limit_usd).build(settings, calls)
    else:
        pipeline = build_pipeline(settings, calls)
    towns = [t.strip() for t in os.environ.get("BYP_DEV_TOWNS", "").split(",") if t.strip()]
    if towns:
        # BYP_DEV_STREETS_ABSENT=1 lets stand-in street names through unchecked, to see how they
        # look. Never set it on a real server.
        pipeline.osm = OfflineMap(towns, trust_names=os.environ.get("BYP_DEV_STREETS_ABSENT") == "1")
    return create_app(settings, pipeline=pipeline, fixer=fixer)


app = _app()
