"""Build the optional deployment definition locally. Never start a Modal app."""

import importlib.util
import logging
import runpy
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.mark.skipif(importlib.util.find_spec("modal") is None, reason="needs deploy extra")
@pytest.mark.parametrize("enabled", [False, True])
def test_optional_gpu_builds_the_web_service(monkeypatch, enabled):
    monkeypatch.setenv("BYP_GEOCLIP_TRAP", str(enabled))
    state = runpy.run_path(str(Path(__file__).parents[1] / "modal_app.py"), run_name="modal_app")
    assert state["gpu"] == ("L4" if enabled else None)
    assert state["web"].name == "web"


@pytest.mark.parametrize("starts", ["modal_app.py", "scripts/dev_server.py"])
def test_the_log_has_what_a_fix_cost_and_no_address_that_was_looked_up(starts, monkeypatch, capsys):
    modal = MagicMock()
    modal.concurrent = modal.asgi_app = modal.App.return_value.function = lambda *a, **k: lambda f: f
    monkeypatch.setitem(sys.modules, "modal", modal)
    monkeypatch.setenv("BYP_PROVIDERS", "fake")
    monkeypatch.setattr(sys, "path", sys.path[:])  # dev_server.py adds to it
    root, ours = logging.getLogger(), logging.getLogger("byp")
    level = ours.level
    with monkeypatch.context() as new_process:
        new_process.setattr(root, "handlers", [])  # pytest's own
        try:
            started = runpy.run_path(str(Path(__file__).parents[1] / starts), run_name="started")
            started.get("web", lambda: None)()
            ours.info("fix rid=1 usd=0.0812")
            logging.getLogger("httpx").info("HTTP Request: GET https://map.example/search?q=Test+Street")
        finally:
            ours.setLevel(level)
            root.setLevel(logging.WARNING)
    err = capsys.readouterr().err
    assert "usd=0.0812" in err and "Test+Street" not in err


def static_host_headers(path):
    """What Cloudflare Pages sends for a path: every rule in web/public/_headers that matches, one value
    after the other, joined with a comma where two rules set the same header."""
    sent, applies = {}, False
    for line in (Path(__file__).parents[2] / "web/public/_headers").read_text().splitlines():
        if line.startswith("/"):
            applies = path.startswith(line.rstrip("*"))
        elif line.startswith("  ") and applies:
            name, _, value = line.strip().partition(": ")
            sent[name.lower()] = f"{sent[name.lower()]}, {value}" if name.lower() in sent else value
    return sent


def test_the_page_and_its_files_keep_their_headers_on_revalidation(tmp_path, monkeypatch):
    from byp.app import create_app
    from byp.config import Settings
    from fastapi.testclient import TestClient

    (tmp_path / "assets").mkdir()
    for name in ["index.html", "app.js", "assets/heic.worker.js", "assets/porch.webp"]:
        (tmp_path / name).write_bytes(b"fixture")
    monkeypatch.setenv("BYP_WEB_DIR", str(tmp_path))
    client = TestClient(create_app(Settings(providers="fake")))
    for path in ["/", "/app.js", "/assets/heic.worker.js", "/assets/porch.webp"]:
        first = client.get(path)
        again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
        assert (first.status_code, again.status_code) == (200, 304)
        same = static_host_headers(path)
        assert same["referrer-policy"] == "no-referrer" and "frame-ancestors 'none'" in same["content-security-policy"]
        for r in [first, again]:
            assert {name: r.headers.get(name) for name in same} == same
    assert client.get("/healthz").json()["providers"] == "fake"


def test_a_deploy_stops_at_a_spot_test_with_the_answers_in_its_page(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "modal", MagicMock())
    here = shutil.copy(Path(__file__).parents[1] / "modal_app.py", tmp_path)
    (tmp_path / "out/spot").mkdir(parents=True)
    with pytest.raises(SystemExit, match="eval.spot_the_edit again out/spot"):
        runpy.run_path(str(here), run_name="modal_app")
    (tmp_path / "out/spot/page").mkdir()
    runpy.run_path(str(here), run_name="modal_app")
