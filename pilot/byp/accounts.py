"""Accounts: log in with a six-digit code sent by email. No passwords.

Supabase Auth keeps the accounts, makes the codes and sends the emails. The app never talks to it: it asks
this server, which holds the key. What is kept about a person is their email address and that they said they
are 18 or older. Saved photos stay in the person's browser and never come here.

Each code sent and each code tried takes a slot in Supabase (``take_login_slot``), counted per device and per
address, so a restart doesn't hand out new ones. If the slots can't be asked about, nobody gets in: the limit
is what keeps six digits from being guessed.

Off unless BYP_ACCOUNTS=1 and Supabase is set up. Addresses, codes and sessions are never logged.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import logging
import re
import time
from collections.abc import Callable
from uuid import UUID

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .config import Settings

log = logging.getLogger("byp")

HOUR_S = 3600
DAY_S = 24 * HOUR_S
SESSION_S = 30 * DAY_S
FINISH_S = HOUR_S  # to say you are 18 or older, after the code

EMAIL = re.compile(r"[^\s@<>\",;:()\[\]\\]+@[^\s@<>\",;:()\[\]\\]+\.[^\s@<>\",;:()\[\]\\]{2,}")

TOO_MANY = "too many tries; please wait an hour"
NOT_ANSWERING = "logging in isn't working right now; please try again later"
LOG_IN_AGAIN = "log in again"


class Limited(Exception):
    """Supabase's own limit on emails was reached."""


class Unavailable(Exception):
    """Supabase didn't answer, or not with something we can use."""


class SupabaseAccounts:
    """The few calls to Supabase Auth and the slots that we need."""

    def __init__(self, *, url: str, key: str, client: httpx.AsyncClient | None = None, timeout_s: float = 10.0) -> None:
        self._url = url.rstrip("/")
        self._headers = {"apikey": key, "Authorization": f"Bearer {key}"}
        self._client = client or httpx.AsyncClient(timeout=timeout_s)

    async def _call(self, method: str, path: str, body: dict | None = None) -> httpx.Response:
        try:
            return await self._client.request(method, self._url + path, json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            log.warning("accounts call failed error=%s", type(exc).__name__)
            raise Unavailable from None

    @staticmethod
    def _fail(step: str, resp: httpx.Response) -> Unavailable:
        # The status only: the body can repeat the address.
        log.warning("accounts step=%s status=%s", step, resp.status_code)
        return Unavailable()

    async def take_slot(self, key: str, limit: int, window_s: int) -> bool:
        body = {"p_key": key, "p_limit": limit, "p_window_s": window_s}
        resp = await self._call("POST", "/rest/v1/rpc/take_login_slot", body)
        if resp.status_code != 200:
            raise self._fail("slot", resp)
        return resp.text.strip() == "true"

    async def send_code(self, email: str) -> None:
        resp = await self._call("POST", "/auth/v1/otp", {"email": email, "create_user": True})
        if resp.status_code == 429:
            raise Limited
        if resp.status_code >= 300:
            raise self._fail("send", resp)

    async def try_code(self, email: str, code: str) -> dict | None:
        """The account the code opens, or None if it was the wrong code or too old."""
        resp = await self._call("POST", "/auth/v1/verify", {"type": "email", "email": email, "token": code})
        if resp.status_code == 429:
            raise Limited
        try:
            answer = resp.json()
        except ValueError:
            raise self._fail("verify", resp) from None
        if resp.status_code == 403 and isinstance(answer, dict) and answer.get("error_code") == "otp_expired":
            return None
        user = answer.get("user") if resp.status_code == 200 and isinstance(answer, dict) else None
        if not isinstance(user, dict) or str(user.get("email", "")).lower() != email:
            raise self._fail("verify", resp)
        try:
            uid = str(UUID(str(user.get("id"))))
        except ValueError:
            raise self._fail("verify", resp) from None
        return {"id": uid, "adult": (user.get("app_metadata") or {}).get("age_18_plus") is True}

    async def confirm_adult(self, uid: str) -> bool:
        """False if the account is gone."""
        resp = await self._call("PUT", f"/auth/v1/admin/users/{uid}", {"app_metadata": {"age_18_plus": True}})
        if resp.status_code == 404:
            return False
        if resp.status_code >= 300:
            raise self._fail("finish", resp)
        return True

    async def delete(self, uid: str) -> None:
        resp = await self._call("DELETE", f"/auth/v1/admin/users/{uid}")
        if resp.status_code >= 300 and resp.status_code != 404:  # 404: gone already, which is what was asked
            raise self._fail("delete", resp)


class Sessions:
    """Signed proof of a login, kept by the app. It holds the account's random id, what it may be used for
    and when it ends. Never the address."""

    def __init__(self, secret: str, clock: Callable[[], float] = time.time) -> None:
        # Its own key, so a session can't pass for anything else that is signed with the same secret.
        self._key = hmac.new(secret.encode(), b"before-you-post login session v1", hashlib.sha256).digest()
        self.clock = clock

    def _sign(self, payload: str) -> str:
        return hmac.new(self._key, payload.encode(), hashlib.sha256).hexdigest()

    def make(self, uid: str, use: str, seconds: int) -> dict:
        ends = int(self.clock()) + seconds
        payload = base64.urlsafe_b64encode(json.dumps([uid, use, ends]).encode()).decode()
        return {"session": f"{payload}.{self._sign(payload)}", "ends": ends}

    def read(self, token: str, use: str) -> str | None:
        """The account's id, if the session is ours, is for this use and hasn't ended."""
        payload, _, signature = token.partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(payload).encode()):
            return None
        try:
            uid, meant, ends = json.loads(base64.urlsafe_b64decode(payload))
        except (ValueError, binascii.Error):
            return None
        return uid if meant == use and ends > self.clock() else None


class Address(BaseModel):
    email: str = Field(max_length=254)


class Code(Address):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Finish(BaseModel):
    age_18_plus: bool = False


def add_accounts(
    app: FastAPI, settings: Settings, client_key: Callable[[Request], str], accounts: SupabaseAccounts | None = None
) -> bool:
    """The login endpoints. Returns whether they are on."""
    if not (settings.accounts and settings.supabase_url and settings.supabase_secret_key):
        return False
    accounts = accounts or SupabaseAccounts(url=settings.supabase_url, key=settings.supabase_secret_key)
    sessions = Sessions(settings.supabase_secret_key)

    def slot_key(kind: str, who: str) -> str:
        return hmac.new(settings.fingerprint_salt.encode(), f"login:{kind}:{who}".encode(), hashlib.sha256).hexdigest()

    def clean(email: str) -> str:
        address = email.strip().lower()
        if not EMAIL.fullmatch(address):
            raise HTTPException(400, "that isn't an email address")
        return address

    async def take(*slots: tuple[str, str, int, int]) -> None:
        for kind, who, limit, window_s in slots:
            if not await accounts.take_slot(slot_key(kind, who), limit, window_s):
                raise HTTPException(429, TOO_MANY)

    def owner(authorization: str, use: str) -> str:
        uid = sessions.read(authorization.removeprefix("Bearer "), use)
        if uid is None:
            raise HTTPException(401, LOG_IN_AGAIN)
        return uid

    @app.exception_handler(Limited)
    async def _limited(_: Request, exc: Limited):
        return _say(429, TOO_MANY)

    @app.exception_handler(Unavailable)
    async def _unavailable(_: Request, exc: Unavailable):
        return _say(503, NOT_ANSWERING)

    @app.post("/v1/login/code")
    async def send_code(request: Request, body: Address):
        """Email a code. The answer is the same whether or not the address has an account."""
        email = clean(body.email)
        await take(
            ("send-device", client_key(request), settings.login_codes_per_device_per_hour, HOUR_S),
            ("send-email", email, settings.login_codes_per_email_per_hour, HOUR_S),
            ("send-all", "", settings.login_codes_per_day, DAY_S),
        )
        await accounts.send_code(email)
        return {"sent": True}

    @app.post("/v1/login")
    async def log_in(request: Request, body: Code):
        """``ok`` with a session, ``new`` if the person still has to say they are 18 or older, or ``wrong``."""
        email = clean(body.email)
        await take(
            ("try-device", client_key(request), settings.login_tries_per_device_per_hour, HOUR_S),
            ("try-email", email, settings.login_tries_per_email_per_hour, HOUR_S),
        )
        user = await accounts.try_code(email, body.code)
        if user is None:
            return {"status": "wrong"}
        if not user["adult"]:
            return {"status": "new", **sessions.make(user["id"], "finish", FINISH_S)}
        return {"status": "ok", **sessions.make(user["id"], "account", SESSION_S)}

    @app.post("/v1/account")
    async def create_account(body: Finish, authorization: str = Header("")):
        uid = owner(authorization, "finish")
        if not body.age_18_plus:
            raise HTTPException(403, "Before You Post is for adults (18+) only")
        if not await accounts.confirm_adult(uid):
            raise HTTPException(401, LOG_IN_AGAIN)
        return {"status": "ok", **sessions.make(uid, "account", SESSION_S)}

    @app.post("/v1/account/delete")
    async def delete_account(authorization: str = Header("")):
        await accounts.delete(owner(authorization, "account"))
        return {"deleted": True}

    return True


def _say(status: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": detail})
