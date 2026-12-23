"""What a request may send before anything in it is looked at: how much, and for how long."""

import asyncio
import io
import json
import tempfile

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from byp import uploads
from byp.app import create_app
from byp.config import Settings
from byp.images import ImageRejected

from .conftest import make_jpeg

SITE = "https://site.example"
PHOTO = ["/v1/check", "/v1/fix", "/v1/enhance", "/v1/score"]
OTHER = ["/v1/login", "/v1/spot", "/nothing"]
MB = 1024 * 1024
FORM = "multipart/form-data; boundary=b"
TOO_LARGE = {"detail": "the request is too large"}


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("BYP_ALLOWED_ORIGINS", SITE)
    return create_app(Settings(providers="fake", accounts=True, supabase_url="https://db.example", supabase_secret_key="k"))


def part(name: str, value: bytes = b"", more: bytes = b"") -> bytes:
    return b'--b\r\nContent-Disposition: form-data; name="%s"%s\r\n\r\n%s' % (name.encode(), more, value)


async def ask(app, path: str, chunks, *, length=None, kind=FORM, device="203.0.113.7") -> tuple[int, dict, int]:
    """One request, handed to the app the way a server does it. Also returns how many bytes the app took.
    A chunk may be a whole message instead, and one that the test lets come later."""
    headers = [(b"host", b"x"), (b"origin", SITE.encode()), (b"content-type", kind.encode())]
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
    chunks, taken, sent = iter(chunks), 0, []

    async def receive():
        nonlocal taken
        chunk = next(chunks, None)
        if chunk is None:
            await asyncio.Event().wait()  # says nothing more, and doesn't hang up either
        if isinstance(chunk, asyncio.Future):
            chunk = await chunk
        if isinstance(chunk, dict):
            return chunk
        taken += len(chunk)
        return {"type": "http.request", "body": chunk, "more_body": True}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "https",
        "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": headers,
        "client": (device, 5000), "server": ("x", 443),
    }
    await asyncio.wait_for(app(scope, receive, send), 5)
    # Without these headers the app on the site couldn't read the answer, or that it can try again soon.
    said = dict(sent[0]["headers"])
    assert said[b"access-control-allow-origin"] == SITE.encode()
    assert said[b"access-control-expose-headers"] == b"Retry-After"
    assert (b"retry-after" in said) == (sent[0]["status"] == 429)
    return sent[0]["status"], json.loads(b"".join(m.get("body", b"") for m in sent[1:])), taken


@pytest.mark.parametrize("path,length", [(p, 16 * MB) for p in PHOTO] + [(p, 100_000) for p in OTHER])
async def test_a_request_that_announces_too_much_is_refused_unread(app, path, length):
    assert await ask(app, path, [b"-" * 1000] * 9, length=length) == (400, TOO_LARGE, 0)


@pytest.mark.parametrize("length", [None, 5])
@pytest.mark.parametrize("path", PHOTO)
async def test_reading_stops_once_a_photo_grows_past_the_limit(app, path, length):
    photo = part("image", b"", b'; filename="p.jpg"\r\nContent-Type: image/jpeg')
    status, body, taken = await ask(app, path, [photo] + [bytes(MB)] * 40, length=length)
    assert (status, body) == (400, TOO_LARGE) and taken < 17 * MB


async def test_reading_stops_earlier_where_no_photo_belongs(app):
    status, body, taken = await ask(app, "/v1/login", [b" " * 1000] * 999, kind="application/json")
    assert (status, body) == (400, TOO_LARGE) and taken < 100_000


@pytest.mark.parametrize("path", [*PHOTO, "/v1/login"])
async def test_a_request_that_stalls_is_given_up(app, path, monkeypatch):
    monkeypatch.setattr(uploads, "ARRIVES_S", 0.05)
    kind = "application/json" if path == "/v1/login" else FORM
    status, body, _ = await ask(app, path, [part("consent", b"tr")], kind=kind)
    assert (status, body) == (408, {"detail": "the request took too long to arrive"})


def message(body: bytes, more: bool = False) -> dict:
    return {"type": "http.request", "body": body, "more_body": more}


BEGUN, REST = part("consent", b"tr"), message(b"ue\r\n--b--\r\n")
ENDS = {"all here": REST, "hung up": {"type": "http.disconnect"}, "too large": message(bytes(17 * MB), more=True)}


@pytest.mark.parametrize("ends", [*ENDS, "too slow", "called off"])
async def test_only_a_few_requests_from_one_address_arrive_at_once(app, ends, monkeypatch):
    monkeypatch.setattr(uploads, "ARRIVES_S", 0.3 if ends == "too slow" else 60)
    later = asyncio.get_running_loop().create_future()
    slow = [asyncio.create_task(ask(app, path, [BEGUN, later])) for path in PHOTO]
    await asyncio.sleep(0.05)
    assert await ask(app, "/v1/fix", [BEGUN]) == (429, {"detail": uploads.TOO_MANY}, 0)
    # Other people don't notice, and a page or a look at the server's health is never refused.
    assert (await ask(app, "/v1/fix", [BEGUN, REST], device="203.0.113.8"))[0] == 422
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app, client=("203.0.113.7", 1)), base_url="http://x") as c:
        assert (await c.get("/healthz")).status_code == 200
    if ends in ENDS:
        later.set_result(ENDS[ends])
    elif ends == "called off":
        for request in slow:
            request.cancel()
    await asyncio.gather(*slow, return_exceptions=True)
    # However they ended, there is room again for as many.
    again = await asyncio.gather(*(ask(app, path, [BEGUN, REST]) for path in PHOTO))
    assert [status for status, *_ in again] == [422] * 4


async def test_a_photo_that_is_here_no_longer_counts_while_it_is_checked():
    app, checked, enough = create_app(Settings(providers="fake")), [], asyncio.Event()

    async def slow(*args, **kwargs):
        checked.append(True)
        await enough.wait()
        raise ImageRejected("enough")

    app.state.pipeline.run = slow
    fields = {"lat": "10.0", "lon": "-140.0", "consent": "true", "age_18_plus": "true"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://x") as c, asyncio.timeout(20):
        sent = []
        for n in range(5):
            photo = make_jpeg(seed=n, size=(64, 48))
            sent.append(asyncio.create_task(c.post("/v1/check", files={"image": photo}, data=fields)))
            while len(checked) <= n:
                await asyncio.sleep(0.01)
        enough.set()
        assert [r.json() for r in await asyncio.gather(*sent)] == [{"detail": "enough"}] * 5


def test_the_largest_photo_fits_beside_the_longest_fields():
    s = Settings(providers="fake")
    fields = {"lat": "10.0", "lon": "-140.0", "consent": "true", "age_18_plus": "true", "turnstile_token": "t" * 2048}
    fields["ocr_texts"] = json.dumps(["\U0001f3e0" * 120] * 60)  # twelve bytes for each, written out
    r = TestClient(create_app(s)).post("/v1/check", files={"image": bytes(s.max_upload_bytes)}, data=fields)
    assert (r.status_code, r.json()) == (400, {"detail": "not a readable image"})


@pytest.mark.parametrize("path", ["/v1/check", "/v1/fix"])
def test_a_photo_stays_in_memory_while_it_arrives(path, monkeypatch):
    written = []
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", lambda file: written.append(file))
    grain = io.BytesIO()
    Image.effect_noise((2000, 1500), 120).convert("RGB").save(grain, "JPEG", quality=95)
    assert len(grain.getvalue()) > MB
    fields = {"lat": "10.0", "lon": "-140.0", "consent": "true", "consent_original": "true", "age_18_plus": "true"}
    r = TestClient(create_app(Settings(providers="fake"))).post(path, files={"image": grain.getvalue()}, data=fields)
    assert r.status_code == 200 and written == []
