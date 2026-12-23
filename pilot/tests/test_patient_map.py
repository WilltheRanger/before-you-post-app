"""The map of a test run: it waits for a busy server, and keeps what it was told."""

import asyncio

import httpx
import pytest

from byp import osm
from byp.config import Settings
from eval import patient_map
from eval.patient_map import PatientMap
from scripts.cost_of_a_fix import answering

HERE = 39.0, -98.0  # a field in Kansas
TOWN = {"type": "node", "lat": 39.1, "lon": -98.1, "tags": {"name": "Somewhere", "place": "town"}}


@pytest.fixture
def server(monkeypatch):
    """A map server that is busy for as many requests as ``busy`` says, and the function that asks it."""
    monkeypatch.setattr(patient_map, "WAITS_S", (0, 0))
    monkeypatch.setattr(osm, "BROKEN_REST_S", 0)
    settings = Settings(overpass_url="https://map.example", osm_min_interval_s=0)

    class Server:
        busy = asked = 0

        def __call__(self, request):
            self.asked += 1
            if self.asked <= self.busy:
                return httpx.Response(200, text="<html>no such file</html>", headers={"content-type": "text/html"})
            return httpx.Response(200, json={"elements": [TOWN]})

        def towns(self, file):
            with answering(self):
                return asyncio.run(PatientMap(settings, file).nearby_towns(*HERE, 50, 60_000))[0]

    return Server()


def test_it_waits_for_a_busy_server_and_asks_nothing_twice(server, tmp_path):
    server.busy = 30  # more than the app has patience for
    file = tmp_path / "data/map.sqlite"
    assert [t.label for t in server.towns(file)] == ["Somewhere"] and server.asked == 31
    assert [t.label for t in server.towns(file)] == ["Somewhere"] and server.asked == 31
    server.towns(None)
    assert server.asked == 32  # without a file, only this run remembers


def test_no_answer_is_not_an_empty_map(server, tmp_path):
    server.busy = 1000
    assert server.towns(tmp_path / "map.sqlite") is None
    server.asked = server.busy
    assert server.towns(tmp_path / "map.sqlite")  # and it wasn't kept as an answer either
