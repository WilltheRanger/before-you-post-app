"""Build the optional deployment definition locally. Never start a Modal app."""

import importlib.util
import runpy
from pathlib import Path

import pytest


@pytest.mark.skipif(importlib.util.find_spec("modal") is None, reason="needs deploy extra")
@pytest.mark.parametrize("enabled", [False, True])
def test_optional_gpu_builds_the_web_service(monkeypatch, enabled):
    monkeypatch.setenv("BYP_GEOCLIP_TRAP", str(enabled))
    state = runpy.run_path(str(Path(__file__).parents[1] / "modal_app.py"), run_name="modal_app")
    assert state["gpu"] == ("L4" if enabled else None)
    assert state["web"].name == "web"


def test_static_page_worker_and_revalidation_remain_isolated(tmp_path, monkeypatch):
    from byp.app import create_app
    from byp.config import Settings
    from fastapi.testclient import TestClient

    for name in ["index.html", "fixer.js", "model.wasm"]:
        (tmp_path / name).write_bytes(b"fixture")
    monkeypatch.setenv("BYP_WEB_DIR", str(tmp_path))
    client = TestClient(create_app(Settings(providers="fake")))
    for path in ["/", "/fixer.js", "/model.wasm"]:
        first = client.get(path)
        again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
        assert (first.status_code, again.status_code) == (200, 304)
        for r in [first, again]:
            assert r.headers.get("cross-origin-embedder-policy") == "require-corp"
            assert r.headers.get("cross-origin-opener-policy") == "same-origin"
            assert r.headers.get("referrer-policy") == "no-referrer"
    assert client.get("/healthz").json()["providers"] == "fake"
