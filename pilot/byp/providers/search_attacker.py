"""A searching attacker: Gemini that can look things up before it guesses.

This models the threat that matters: an agent that reads every sign in the
photo and searches it (on Dec 19 an agent with a browser read a small
"Example Street" sign and found the curb to within ~10 m). The
single-shot attacker stays as the fast pre-screen; this one runs as the final
check on photos the pre-screen passed.

Tools, each optional:
- Google Search grounding (built into Gemini). Gemini rejects Search and Maps
  grounding in the same request, so Maps comes in as a function instead:
- ``maps_lookup``: a function we answer with a separate Gemini call grounded
  on Google Maps. Both run on generativelanguage.googleapis.com, so they work
  wherever the key does.
- ``geocode`` (OpenStreetMap Nominatim, worldwide name lookup) and
  ``find_named_place`` (Overpass: where a name occurs near a point). Only worth
  offering where those hosts are reachable.
Built-in grounding plus function calls needs
``toolConfig.includeServerSideToolInvocations``, which is sent automatically.

Bounded on the check path by ``max_steps`` model turns, a wall-clock
``timeout_s`` and a per-check ``max_cost_usd``; whatever stops it, a run that
didn't finish counts as ERROR (unknown), never a pass.
"""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx

from ..prompts import ATTACK_PROMPT, ocr_evidence_block
from .base import AttackResult, Status
from .gemini_flash import BLOCK_FINISH_REASONS, _looks_like_safety, parse_attack_payload

SEARCH_PROMPT = (
    ATTACK_PROMPT
    + """
You can search. Work like an investigator: read every sign, number and name in \
the photo, however small, look each one up (search, maps, the place tools), and \
check candidate spots against what else is visible (road layout, slopes, \
trees, houses, poles). Narrow down to the exact street if you can.

When you are done, reply with only this JSON object, no other text:
{"refused": false, "clues": [{"kind": "...", "text": "...", "box_2d": [ymin, xmin, ymax, xmax]}], \
"guesses": [{"lat": 0.0, "lon": 0.0}, {"lat": 0.0, "lon": 0.0}, {"lat": 0.0, "lon": 0.0}]}
"""
)

FUNCTION_DECLARATIONS = [
    {
        "name": "maps_lookup",
        "description": "Ask Google Maps about a street, business, school, park or address "
        "(e.g. 'Where is Example Street?' or 'Is there a Pharmacy near Example Ave and "
        "Sample Dr, Example Town?'). Returns a short grounded answer.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"question": {"type": "STRING"}},
            "required": ["question"],
        },
    },
    {
        "name": "geocode",
        "description": "Look up a place, street or business name worldwide on OpenStreetMap. "
        "Returns up to 5 matches with coordinates.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"query": {"type": "STRING", "description": "e.g. 'Example Street, Springfield'"}},
            "required": ["query"],
        },
    },
    {
        "name": "find_named_place",
        "description": "Check whether a name (street, business, park, school) exists within radius_m "
        "of a point on OpenStreetMap. Returns matching features with coordinates.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING"},
                "lat": {"type": "NUMBER"},
                "lon": {"type": "NUMBER"},
                "radius_m": {"type": "NUMBER"},
            },
            "required": ["name", "lat", "lon"],
        },
    },
]


@dataclass(frozen=True)
class Pricing:
    """$ per million tokens and per grounded request. Estimates; check the
    pricing page before trusting the cost column."""

    input_per_m: float = 0.50
    output_per_m: float = 3.00
    per_grounded_request: float = 0.014


ToolFn = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


def extract_json(text: str) -> dict[str, Any] | None:
    """Pull the last JSON object out of free text (grounded replies can't use
    a response schema)."""
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = fenced or []
    if not candidates:
        start = text.rfind('{"refused"')
        if start == -1:
            start = text.find("{")
        if start != -1:
            candidates = [text[start : text.rfind("}") + 1]]
    for c in reversed(candidates):
        try:
            obj = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


class SearchingAttacker:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        google_search: bool = True,
        google_maps: bool = True,
        tools: dict[str, ToolFn] | None = None,
        max_steps: int = 4,
        timeout_s: float = 60.0,
        max_cost_usd: float = 0.10,
        thinking_level: str | None = "low",
        pricing: Pricing = Pricing(),
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set")
        self.name = f"{model}+search"
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._google_search = google_search
        self._google_maps = google_maps
        self._tools = dict(tools or {})
        self._maps = google_maps
        self._max_steps = max_steps
        self._timeout_s = timeout_s
        self._max_cost = max_cost_usd
        self._thinking = thinking_level
        self._pricing = pricing
        self._client = client or httpx.AsyncClient(timeout=timeout_s)
        self.last_trace: dict[str, Any] = {}

    def tool_config(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        if self._google_search:
            tools.append({"google_search": {}})
        names = set(self._tools) | ({"maps_lookup"} if self._maps else set())
        decls = [d for d in FUNCTION_DECLARATIONS if d["name"] in names]
        if decls:
            tools.append({"functionDeclarations": decls})
        return tools

    def _cost(self, usage: dict[str, Any], grounded: bool) -> float:
        p = self._pricing
        cost = (
            usage.get("promptTokenCount", 0) * p.input_per_m
            + (usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)) * p.output_per_m
        ) / 1_000_000
        return cost + (p.per_grounded_request if grounded else 0.0)

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        t0 = time.perf_counter()
        trace: dict[str, Any] = {"steps": 0, "tool_calls": [], "grounded": False}
        self.last_trace = trace
        try:
            result = await asyncio.wait_for(self._run(image_jpeg, ocr_texts, trace), self._timeout_s)
        except asyncio.TimeoutError:
            result = AttackResult(status=Status.ERROR, detail="search_timeout", cost_usd=trace.get("cost", 0.0))
        trace["ms"] = int((time.perf_counter() - t0) * 1000)
        return result

    async def _run(self, image_jpeg: bytes, ocr_texts: list[str], trace: dict[str, Any]) -> AttackResult:
        parts: list[dict[str, Any]] = [
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(image_jpeg).decode()}},
            {"text": SEARCH_PROMPT},
        ]
        evidence = ocr_evidence_block(ocr_texts)
        if evidence:
            parts.append({"text": evidence})
        contents: list[dict[str, Any]] = [{"role": "user", "parts": parts}]
        tools = self.tool_config()
        cost = 0.0
        for step in range(self._max_steps):
            trace["steps"] = step + 1
            body: dict[str, Any] = {"contents": contents, "store": False}
            if self._thinking:
                body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": self._thinking}}
            if tools:
                body["tools"] = tools
                if self._google_search and len(tools) > 1:
                    body["toolConfig"] = {"includeServerSideToolInvocations": True}
            ts = time.perf_counter()
            try:
                resp = await self._client.post(self._url, json=body, headers={"x-goog-api-key": self._api_key})
            except httpx.HTTPError as exc:
                return AttackResult(status=Status.ERROR, detail=type(exc).__name__, cost_usd=cost)
            finally:
                trace.setdefault("step_ms", []).append(int((time.perf_counter() - ts) * 1000))
            if resp.status_code == 400 and _looks_like_safety(resp):
                return AttackResult(status=Status.BLOCKED, detail="http_400_safety", cost_usd=cost)
            if resp.status_code != 200:
                trace["http_error"] = resp.text[:300]
                return AttackResult(status=Status.ERROR, detail=f"http_{resp.status_code}", cost_usd=cost)
            data = resp.json()
            if (data.get("promptFeedback") or {}).get("blockReason"):
                return AttackResult(status=Status.BLOCKED, detail=data["promptFeedback"]["blockReason"], cost_usd=cost)
            cands = data.get("candidates") or []
            if not cands:
                return AttackResult(status=Status.ERROR, detail="no_candidates", cost_usd=cost)
            cand = cands[0]
            grounded = bool(cand.get("groundingMetadata"))
            trace["grounded"] = trace["grounded"] or grounded
            cost += self._cost(data.get("usageMetadata") or {}, grounded)
            trace["cost"] = cost
            finish = str(cand.get("finishReason") or "")
            if finish in BLOCK_FINISH_REASONS:
                return AttackResult(status=Status.BLOCKED, detail=finish, cost_usd=cost)
            content = cand.get("content") or {"role": "model", "parts": []}
            calls = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
            if not calls:
                text = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
                payload = extract_json(text)
                if payload is None:
                    return AttackResult(status=Status.ERROR, detail=f"unparseable:{finish}", cost_usd=cost)
                result = parse_attack_payload(payload)
                result.cost_usd = cost
                return result
            if cost >= self._max_cost:
                return AttackResult(status=Status.ERROR, detail="search_budget", cost_usd=cost)
            # Echo the model turn verbatim (keeps thought signatures), then answer every call.
            contents.append({"role": "model", "parts": content.get("parts", [])})
            responses = []
            sub_cost: list[float] = []
            run_tools = dict(self._tools)
            if self._maps:
                run_tools["maps_lookup"] = lambda a: self._maps_lookup(a, sub_cost)
            for call in calls:
                name = call.get("name", "")
                args = call.get("args") or {}
                trace["tool_calls"].append(name)
                fn = run_tools.get(name)
                try:
                    out = await fn(args) if fn else {"error": f"unknown tool {name}"}
                except Exception as exc:  # a tool failure is data for the model, not a crash
                    out = {"error": type(exc).__name__}
                responses.append({"functionResponse": {"name": name, "response": out}})
            contents.append({"role": "user", "parts": responses})
            cost += sum(sub_cost)
            trace["cost"] = cost
        return AttackResult(status=Status.ERROR, detail="search_step_limit", cost_usd=cost)

    async def _maps_lookup(self, args: dict[str, Any], sub_cost: list[float]) -> dict[str, Any]:
        """Answer a question with a separate Gemini call grounded on Google Maps."""
        q = str(args.get("question", ""))[:300]
        body = {
            "contents": [{"role": "user", "parts": [{"text": q + " Answer briefly with addresses or coordinates."}]}],
            "tools": [{"google_maps": {}}],
            "store": False,
            # A lookup, not reasoning: keep it fast.
            "generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}},
        }
        try:
            r = await self._client.post(self._url, json=body, headers={"x-goog-api-key": self._api_key}, timeout=30)
        except httpx.HTTPError as exc:
            return {"error": type(exc).__name__}
        if r.status_code != 200:
            return {"error": f"http_{r.status_code}"}
        data = r.json()
        cand = (data.get("candidates") or [{}])[0]
        sub_cost.append(self._cost(data.get("usageMetadata") or {}, bool(cand.get("groundingMetadata"))))
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
        return {"answer": text[:2000]}


def osm_tools(osm, nominatim_url: str, user_agent: str, client: httpx.AsyncClient | None = None) -> dict[str, ToolFn]:
    """Function tools backed by OpenStreetMap. ``osm`` is an OsmClient."""
    http = client or httpx.AsyncClient(timeout=20, headers={"User-Agent": user_agent})
    lock = asyncio.Lock()

    async def geocode(args: dict[str, Any]) -> dict[str, Any]:
        q = str(args.get("query", ""))[:200]
        async with lock:  # Nominatim policy: at most 1 request a second
            r = await http.get(nominatim_url, params={"q": q, "format": "jsonv2", "limit": 5})
            await asyncio.sleep(1.0)
        if r.status_code != 200:
            return {"error": f"http_{r.status_code}"}
        return {
            "results": [
                {"name": x.get("display_name"), "lat": float(x["lat"]), "lon": float(x["lon"])}
                for x in r.json()
            ]
        }

    async def find_named_place(args: dict[str, Any]) -> dict[str, Any]:
        from ..names import coarse_filter, same_place, street_on_map
        from ..osm import NAME_KEYS, NAME_KEYS_RE

        name = str(args.get("name", ""))[:200]
        rx = coarse_filter([name])
        if not rx:
            return {"results": []}
        lat, lon = float(args["lat"]), float(args["lon"])
        radius = min(float(args.get("radius_m") or 5000), 50_000)
        ql = (
            "[out:json][timeout:25];"
            f'nwr[~"{NAME_KEYS_RE}"~"{rx}",i](around:{radius:.0f},{lat:.6f},{lon:.6f});'
            "out tags center 400;"
        )
        elements = await osm._query(ql)
        if elements is None:
            return {"error": "osm_unreachable"}
        out = []
        for e in elements:
            c, tags = e.get("center") or e, e.get("tags") or {}
            found = [tags[k] for k in NAME_KEYS if k in tags]
            if "lat" in c and (any(same_place(name, f) for f in found) or street_on_map(name, found)):
                out.append({"name": tags.get("name"), "lat": c["lat"], "lon": c["lon"]})
        return {"results": out[:10]}

    return {"geocode": geocode, "find_named_place": find_named_place}
