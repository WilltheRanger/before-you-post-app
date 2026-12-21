import asyncio
import json

import httpx
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.config import Settings
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, Guess, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from byp.providers.search_attacker import SearchingAttacker, extract_json

from .conftest import make_jpeg

FINAL = {
    "refused": False,
    "clues": [{"kind": "street_sign", "text": "Example Street", "box_2d": [900, 880, 940, 960]}],
    "guesses": [{"lat": 10.0001, "lon": -140.3101}],
}


def searcher(handler, **kw) -> SearchingAttacker:
    async def geocode(args):
        return {"results": [{"name": args["query"], "lat": 10.0, "lon": -140.31}]}

    return SearchingAttacker(
        api_key="k",
        model="gemini-3.8-flash",
        tools={"geocode": geocode},
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        **kw,
    )


async def test_tool_loop_grounding_cost_and_parse():
    bodies = []

    def handler(req):
        body = json.loads(req.content)
        bodies.append(body)
        usage = {"promptTokenCount": 2000, "candidatesTokenCount": 300}
        if len(bodies) == 1:
            parts = [{"functionCall": {"name": "geocode", "args": {"query": "Example Street"}}, "thoughtSignature": "sig"}]
            return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": parts}}], "usageMetadata": usage})
        text = "I looked it up.\n```json\n" + json.dumps(FINAL) + "\n```"
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP", "groundingMetadata": {"x": 1}}],
                "usageMetadata": usage,
            },
        )

    s = searcher(handler)
    res = await s.attack(make_jpeg(), ocr_texts=[])
    assert res.status is Status.OK and res.guesses[0].lat == 10.0001
    assert res.clues[0].text == "Example Street"
    tools = bodies[0]["tools"]
    # Search grounding can't share a request with Maps grounding, so Maps is a function.
    assert tools[0] == {"google_search": {}} and {"google_maps": {}} not in tools
    names = [d["name"] for d in tools[1]["functionDeclarations"]]
    assert names == ["maps_lookup", "geocode"]
    assert bodies[0]["toolConfig"] == {"includeServerSideToolInvocations": True}
    assert bodies[0]["store"] is False
    # Second turn echoes the model turn (with its thought signature) and answers the call.
    assert bodies[1]["contents"][1]["parts"][0]["thoughtSignature"] == "sig"
    fr = bodies[1]["contents"][2]["parts"][0]["functionResponse"]
    assert fr["name"] == "geocode" and fr["response"]["results"][0]["lat"] == 10.0
    assert s.last_trace["steps"] == 2 and s.last_trace["tool_calls"] == ["geocode"] and s.last_trace["grounded"]
    assert 0.014 < res.cost_usd < 0.03


async def test_step_limit_and_budget_are_unknown_not_pass():
    def loop(req):
        parts = [{"functionCall": {"name": "geocode", "args": {"query": "x"}}}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}], "usageMetadata": {"promptTokenCount": 10}})

    res = await searcher(loop, max_steps=3).attack(make_jpeg(), ocr_texts=[])
    assert res.status is Status.ERROR and res.detail == "search_step_limit"

    def pricey(req):
        parts = [{"functionCall": {"name": "geocode", "args": {"query": "x"}}}]
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": parts}}], "usageMetadata": {"promptTokenCount": 10_000_000}}
        )

    res = await searcher(pricey, max_cost_usd=0.05).attack(make_jpeg(), ocr_texts=[])
    assert res.status is Status.ERROR and res.detail == "search_budget"


async def test_timeout_is_unknown():
    async def slow(req):
        await asyncio.sleep(5)
        return httpx.Response(200, json={})

    res = await searcher(slow, timeout_s=0.2).attack(make_jpeg(), ocr_texts=[])
    assert res.status is Status.ERROR and res.detail == "search_timeout"


def test_extract_json_variants():
    assert extract_json('```json\n{"refused": true}\n```') == {"refused": True}
    assert extract_json('Answer: {"refused": false, "clues": [], "guesses": []}')["refused"] is False
    assert extract_json("no json here") is None


def test_pipeline_runs_search_only_after_prescreen_passes_and_it_can_fail_the_photo():
    lat, lon = 10.0001, -140.3102
    s = Settings(providers="fake", attack_mode="flash")  # the searcher only runs in the eval's mode
    pre = ScriptedAttacker(AttackResult(Status.OK, guesses=[Guess(lat + 5, lon)]))
    search = ScriptedAttacker(
        AttackResult(Status.OK, guesses=[Guess(lat + 0.0005, lon)]), name="search"
    )
    pipe = CheckPipeline(settings=s, attacker=pre, scorer=FakeScorer(0.0), osm=FakeOsm(), searcher=search)
    c = TestClient(create_app(s, pipe))
    base = {"lat": str(lat), "lon": str(lon), "consent": "true", "age_18_plus": "true"}
    # Without deep=true the deep check never runs, even on a pass.
    plain = c.post("/v1/check", files={"image": ("p.jpg", make_jpeg(seed=20), "image/jpeg")}, data=base).json()
    assert plain["tested_against"] == "prescreen" and plain["passed"] is True and search.calls == 0

    form = {**base, "deep": "true"}
    body = c.post("/v1/check", files={"image": ("p.jpg", make_jpeg(seed=21), "image/jpeg")}, data=form).json()
    assert body["tested_against"] == "search" and body["band"] == "block" and body["passed"] is False
    assert search.calls == 1

    # If the pre-screen already fails, the costly search never runs.
    near = ScriptedAttacker(AttackResult(Status.OK, guesses=[Guess(lat, lon)]))
    search2 = ScriptedAttacker(AttackResult(Status.OK, guesses=[Guess(lat + 5, lon)]))
    pipe2 = CheckPipeline(settings=s, attacker=near, scorer=FakeScorer(0.0), osm=FakeOsm(), searcher=search2)
    body2 = TestClient(create_app(s, pipe2)).post(
        "/v1/check", files={"image": ("p.jpg", make_jpeg(seed=22), "image/jpeg")}, data=form
    ).json()
    assert body2["tested_against"] == "prescreen" and search2.calls == 0

    # A search that fails to finish makes the photo unknown, never a pass.
    search3 = ScriptedAttacker(AttackResult(Status.ERROR, detail="search_timeout"))
    pipe3 = CheckPipeline(settings=s, attacker=pre, scorer=FakeScorer(0.0), osm=FakeOsm(), searcher=search3)
    body3 = TestClient(create_app(s, pipe3)).post(
        "/v1/check", files={"image": ("p.jpg", make_jpeg(seed=23), "image/jpeg")}, data=form
    ).json()
    assert body3["passed"] is False and body3["band"] == "unknown"
