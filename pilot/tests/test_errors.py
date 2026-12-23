"""An error nobody expected: the app gets an answer it can read, and nobody gets the error's own words."""

import traceback

import httpx
import pytest

from byp.app import create_app
from byp.config import Settings
from byp.errors import OUR_FAULT, OurFault

from .conftest import make_jpeg

SITE = "https://site.example"
WORDS = "1234 Test Street"
FORM = {"lat": "10.0001", "lon": "-140.3102", "consent": "true", "age_18_plus": "true"}


async def broken(*args, **kwargs):
    raise KeyError(WORDS)


async def test_the_app_can_read_the_answer_and_the_log_says_only_where(monkeypatch, caplog):
    monkeypatch.setenv("BYP_ALLOWED_ORIGINS", SITE)
    app = create_app(Settings(providers="fake"))
    app.state.pipeline.run = broken
    files = {"image": ("p.jpg", make_jpeg(seed=1), "image/jpeg")}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c:
        r = await c.post("/v1/check", files=files, data=FORM, headers={"Origin": SITE})
    assert (r.status_code, r.json()) == (500, {"detail": OUR_FAULT})
    assert r.headers["access-control-allow-origin"] == SITE  # without it the app says that it couldn't reach us
    assert "path='/v1/check' error=KeyError < app.py:" in caplog.text and WORDS not in caplog.text


async def test_an_answer_that_has_begun_breaks_off_without_the_words(caplog):
    sent = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await broken()

    async def send(message):
        sent.append(message["type"])

    with pytest.raises(RuntimeError) as broke:
        await OurFault(app)({"type": "http", "path": "/a\nfix rid=made-up"}, None, send)
    assert sent == ["http.response.start"]
    # What the web server would write, and what we did. A visitor can't add a line of their own through the path.
    assert WORDS not in "".join(traceback.format_exception(broke.value)) + caplog.text and "\nfix" not in caplog.text


async def test_a_server_that_cannot_start_still_says_why():
    with pytest.raises(KeyError):
        await OurFault(broken)({"type": "lifespan"}, None, None)
