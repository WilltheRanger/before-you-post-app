"""OpenStreetMap for a test: the app's own map client, but it waits where a person can't, and keeps every answer.

The free map servers are sometimes busy for minutes. The app gives up then, because somebody is waiting. In a test that
would cost a photo that has been paid for. So a question without an answer is asked again here, after longer and longer
pauses. Every answer goes into a file, and nothing is asked twice. That also lets a run ask for all of its photos before
it pays for the first one.

The file has the places of the photos in it, like the manifest. Keep it in data/, which git ignores.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

from byp.config import Settings
from byp.osm import OsmClient

WAITS_S = (10.0, 30.0, 60.0, 120.0, 240.0, 300.0)
ANSWER_S = 90.0  # a busy server takes most of a minute, and the app hangs up after 45 seconds


class PatientMap(OsmClient):
    def __init__(self, settings: Settings, file: Path | None = None) -> None:
        super().__init__(
            overpass_url=settings.overpass_url,
            user_agent=settings.osm_user_agent,
            min_interval_s=settings.osm_min_interval_s,
        )
        self._client.timeout = ANSWER_S
        if file:
            file.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(file or ":memory:", isolation_level=None)
        self._db.execute("CREATE TABLE IF NOT EXISTS said (question TEXT PRIMARY KEY, elements TEXT)")

    async def _query(self, ql: str) -> list[dict[str, Any]] | None:
        kept = self._db.execute("SELECT elements FROM said WHERE question = ?", (ql,)).fetchone()
        if kept:
            return json.loads(kept[0])
        for wait in (*WAITS_S, None):
            elements = await super()._query(ql)
            if elements is not None:
                self._db.execute("INSERT OR REPLACE INTO said VALUES (?, ?)", (ql, json.dumps(elements)))
                return elements
            if wait is not None:
                await asyncio.sleep(wait)
        return None
