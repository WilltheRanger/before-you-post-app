"""Attach verdicts only to bytes actually checked, including optional stand-ins."""

import base64
import io

import httpx
import numpy as np
import pytest
from byp.providers.base import AttackResult, Status
from byp.providers.editor import NanoBananaEditor
from byp.providers.fake import FakeOsm
from byp.providers.planner import EditStep
from PIL import Image

from .conftest import make_jpeg
from .test_edit_loop import FAR, LAT, LON, loop, sign_attack, standin_loop, two_clues
from .test_fix import NUMBER, Region, busy_photo, fixer


def inputs(checker):
    seen = []
    run = checker.run

    async def record(data, **kwargs):
        seen.append(data)
        return await run(data, **kwargs)

    checker.run = record
    return seen


async def test_original_pass_cannot_carry_over_to_a_changed_export():
    pipeline, _ = loop([AttackResult(Status.OK, FAR), AttackResult(Status.REFUSED)])
    seen = inputs(pipeline.check)
    out = await pipeline.run(make_jpeg(seed=190), lat=LAT, lon=LON)
    assert len(seen) == 2
    assert seen[-1] == out.photo and not out.after.verdict.passed


async def test_a_sign_restored_by_the_editor_rolls_back_to_the_checked_fill():
    pipeline, writes = standin_loop(
        [two_clues(), AttackResult(Status.OK, FAR), sign_attack(FAR)], FakeOsm(set())
    )
    seen = inputs(pipeline.check)
    out = await pipeline.run(make_jpeg(seed=191), lat=LAT, lon=LON)
    assert writes and len(seen) == 3 and seen[1] != seen[2]
    assert out.photo == seen[1] and out.after.verdict.passed
    assert all(fix.action == "filled" for fix in out.fixes)


async def test_fill_route_rechecks_a_written_number_before_accepting_it():
    pipeline = fixer(
        [Region("house_number", NUMBER, "4821")],
        [AttackResult(Status.OK, FAR), sign_attack(FAR)],
        standins=True,
    )
    seen = inputs(pipeline.check)
    out = await pipeline.run(busy_photo([NUMBER]), lat=LAT, lon=LON)
    assert len(seen) == 2
    assert out.photo == seen[0] and seen[1] != out.photo
    assert [fix.action for fix in out.fixes] == ["filled"]


async def test_spent_round_budget_keeps_the_verified_fill():
    pipeline, writes = standin_loop(
        [two_clues(), AttackResult(Status.OK, FAR)], FakeOsm(set()), fix_extra_rounds=0
    )
    seen = inputs(pipeline.check)
    out = await pipeline.run(make_jpeg(seed=192), lat=LAT, lon=LON)
    assert not writes and len(seen) == 2 and out.photo == seen[-1]


@pytest.mark.parametrize("engine", ["fill", "edit"])
async def test_a_finder_can_veto_the_final_copy_even_when_the_attacker_misses_new_ink(engine):
    class ReadableNumber:
        def find(self, pixels):
            return [Region("house_number", NUMBER, "9172")]

    far = AttackResult(Status.OK, FAR)
    if engine == "fill":
        pipeline = fixer([], [far], standins=True)
    else:
        pipeline, _ = loop([far])
    pipeline.finders = [ReadableNumber()]
    out = await pipeline.run(busy_photo([NUMBER]), lat=LAT, lon=LON)
    assert not out.after.verdict.passed
    assert "readable_location_text" in out.after.verdict.reasons


async def test_finder_reads_the_compressed_stand_in_and_rolls_it_back():
    # The reading is only visible after the stand-in is written. Both model
    # checks will miss it, so the second local read is the only veto.
    pipeline = fixer([], [AttackResult(Status.OK, FAR)], standins=True)

    class Reader:
        def find(self, pixels):
            left, top, right, bottom = NUMBER.to_pixels(pixels.shape[1], pixels.shape[0])
            patch = pixels[top:bottom, left:right]
            if patch.std() < 1:
                return []
            return [Region("house_number", NUMBER, "4812" if patch.std() > 80 else "6347")]

    pipeline.finders = [Reader()]
    seen = inputs(pipeline.check)
    out = await pipeline.run(busy_photo([NUMBER]), lat=LAT, lon=LON)
    assert len(seen) == 2 and seen[0] != seen[1]
    assert out.photo == seen[0]
    assert [f.action for f in out.fixes] == ["filled"]


@pytest.mark.parametrize(
    "reply", ["timeout", "json", "schema", "encoding", "tiny", "aspect", "oversize", "unfinished"]
)
async def test_editor_rejects_malformed_or_unaligned_images_and_accounts_for_the_call(reply):
    def handler(request):
        if reply == "timeout":
            raise httpx.ReadTimeout("offline")
        if reply == "json":
            return httpx.Response(200, content=b"not json")
        if reply == "schema":
            return httpx.Response(200, json={"candidates": [None]})
        size = {"tiny": (8, 6), "aspect": (128, 128), "oversize": (4896, 3672)}.get(reply, (64, 48))
        buf = io.BytesIO()
        Image.new("L", size).save(buf, "PNG")
        data = base64.b64encode(buf.getvalue()).decode()
        if reply == "encoding":
            data = "^^" + data
        finish = "MAX_TOKENS" if reply == "unfinished" else "STOP"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": finish,
                        "content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": data}}]},
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        editor = NanoBananaEditor(api_key="dummy", model="test", client=client)
        result = await editor.edit(
            np.zeros((120, 160, 3), np.uint8), [EditStep("house_number", NUMBER, "blank", 1)], None
        )
    assert result.status is Status.ERROR and result.rgb is None
    assert result.cost_usd > 0


@pytest.mark.parametrize(
    "case",
    [
        "control",
        "no_truth",
        "one_shuffle",
        "bad_number",
        "sum",
        "bad_keys",
        "checklist",
        "bad_yes",
        "bad_json",
    ],
)
async def test_partial_decision_cannot_count_as_no_location_evidence(case):
    from byp.providers.base import Option
    from byp.providers.decisions import DecisionScorer

    def handler(request):
        answers = {
            "town_a": {"probabilities": {"a": 0.01, "b": 0.99}},
            "town_b": {"probabilities": {"a": 0.01, "b": 0.99}},
            "chk_street_sign": {"noul": 0.02},
        }
        if case == "bad_json":
            return httpx.Response(200, content=b"invalid response")
        elif case == "no_truth":
            answers["town_a"]["probabilities"] = {"b": 1}
        elif case == "one_shuffle":
            del answers["town_b"]
        elif case == "bad_number":
            answers["town_a"]["probabilities"]["b"] = "nan"
        elif case == "sum":
            answers["town_b"]["probabilities"]["b"] = 0.04
        elif case == "bad_keys":
            answers["town_a"]["probabilities"] = {"a": 0.04, "c": 0.96}
        elif case == "checklist":
            del answers["chk_street_sign"]
        elif case == "bad_yes":
            answers["chk_street_sign"]["noul"] = -1
        return httpx.Response(200, json={"answers": answers})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        scorer = DecisionScorer(api_key="dummy", model="test", client=client)
        result = await scorer.score(
            make_jpeg(),
            towns=[Option(k, k, LAT, LON) for k in "ab"],
            true_town="a",
            streets=[],
            true_street=None,
            checklist={"street_sign": "Is there a street sign?"},
            ocr_texts=[],
        )
    assert result.status is (Status.OK if case == "control" else Status.ERROR)
