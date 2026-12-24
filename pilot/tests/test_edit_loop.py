"""The server fix loop: Decision 2 plans, the image model edits, the attacker checks again.

Synthetic images, fakes and recorded-shape responses only; nothing goes online.
"""

import base64
import io
import json
import logging

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from byp.app import create_app
from byp.config import Settings
from byp.fix.edit_loop import EditLoop, collect_candidates, decoys_far_from, misaligned
from byp.images import Box
from byp.names import ordinary
from byp.pipeline import CheckOutcome, CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Guess, Status
from byp.providers.editor import EditResult, FakeEditor, NanoBananaEditor, edit_prompt, parse_image
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import Candidate, Decoy, DecisionPlanner, EditStep, FakePlanner, Plan, choose_edits

from .conftest import make_jpeg
from .test_metadata import tagged_photo

LAT, LON = 10.0001, -140.3102
FORM = {"lat": str(LAT), "lon": str(LON), "consent": "true", "consent_original": "true", "age_18_plus": "true"}
SIGN = Box(0.1, 0.1, 0.4, 0.2)
NEAR = [Guess(LAT + 0.001, LON)]
FAR = [Guess(LAT + 5, LON)]


def client(**overrides) -> TestClient:
    return TestClient(create_app(Settings(providers="fake", server_fix=True, fix_engine="edit", **overrides)))


def post(c, img: bytes, **form):
    return c.post("/v1/fix", files={"image": ("p.jpg", img, "image/jpeg")}, data={**FORM, **form})


class SequenceAttacker:
    name = "sequence"

    def __init__(self, results):
        self.results, self.calls = results, 0

    async def attack(self, image_jpeg, *, ocr_texts):
        self.calls += 1
        return self.results[min(self.calls, len(self.results)) - 1]


class CountingEditor(FakeEditor):
    def __init__(self, result: EditResult | None = None):
        super().__init__()
        self.calls, self.seen, self.result, self.letters = 0, [], result, []

    async def edit(self, rgb, edits, decoy, letters=()):
        self.calls += 1
        self.seen.append((edits, decoy))
        self.letters.extend(letters)
        return self.result or await super().edit(rgb, edits, decoy, letters)


def loop(attacks, planner=None, editor=None, reader=None, attacker=None, **overrides) -> tuple[EditLoop, CountingEditor]:
    # The fix mechanics are driven by scripted location guesses, which only the old "flash" mode reads.
    overrides.setdefault("attack_mode", "flash")
    s = Settings(providers="fake", **overrides)
    attacker = attacker or SequenceAttacker(attacks)
    check = CheckPipeline(settings=s, attacker=attacker, scorer=FakeScorer(0.0), osm=FakeOsm(set()))
    editor = editor or CountingEditor()
    return EditLoop(settings=s, check=check, planner=planner or FakePlanner(), editor=editor, reader=reader), editor


def sign_attack(guesses=NEAR) -> AttackResult:
    return AttackResult(Status.OK, guesses=guesses, clues=[ClueFinding("street_sign", "Example Street", SIGN)])


# --- the loop ---------------------------------------------------------------


async def test_edits_until_far_off_then_stops():
    lp, ed = loop([sign_attack(), AttackResult(Status.OK, guesses=FAR)])
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert out.after.verdict.band.value == "far" and out.after.verdict.passed
    assert out.rounds == 1 and ed.calls == 1  # the stand-in; our own code paints the plain twin
    assert [(f.kind, f.action) for f in out.fixes] == [("street_sign", "swapped")]


async def test_a_photo_that_already_passes_is_not_edited():
    lp, ed = loop([AttackResult(Status.OK, guesses=FAR)])
    out = await lp.run(make_jpeg(seed=2), lat=LAT, lon=LON)
    assert out.after.verdict.passed and out.rounds == 0 and ed.calls == 0 and out.fixes == []


async def test_gps_in_the_file_is_removed_even_with_no_edits():
    lp, _ = loop([AttackResult(Status.OK, guesses=FAR)])
    out = await lp.run(tagged_photo(color=(30, 30, 220)), lat=LAT, lon=LON)
    with Image.open(io.BytesIO(out.photo)) as img:
        assert not img.info.get("exif")


async def test_at_most_two_extra_rounds_and_a_still_readable_sign_fails():
    lp, ed = loop([sign_attack(FAR)], edit_standins=False, edit_min_scene_change=0)
    out = await lp.run(make_jpeg(seed=3), lat=LAT, lon=LON)
    assert out.rounds == 3 and ed.calls == 3  # first edit + 2 extra
    v = out.after.verdict
    assert not v.passed and "readable_location_text" in v.reasons
    assert [n.reason for n in out.not_fixed] == ["still_found"]


@pytest.mark.parametrize(
    ("answer", "calls"),
    [
        # It may still letter something else on the sign, or make it plain.
        (EditResult(Status.REFUSED), 3),
        (EditResult(Status.BLOCKED), 3),
        # Nobody there: asking for something else is no use.
        (EditResult(Status.ERROR, detail="http_503"), 1),
        (EditResult(Status.ERROR, detail="ReadTimeout"), 1),
        (EditResult(Status.ERROR, detail="daily_limit"), 1),
    ],
)
async def test_editor_refusal_or_block_stops_and_never_passes(answer, calls):
    img = make_jpeg(seed=4)
    lp, ed = loop([sign_attack()], editor=CountingEditor(answer))
    out = await lp.run(img, lat=LAT, lon=LON)
    assert ed.calls == calls and out.stopped == f"editor_{answer.status.value}"
    assert not out.after.verdict.passed and out.fixes == [] and out.made_plain == 0
    # A sign that couldn't be changed at all goes back as it was, not as a painted-over board.
    before, after = (np.asarray(Image.open(io.BytesIO(d)).convert("RGB")).astype(int) for d in (img, out.photo))
    assert np.abs(before - after).mean() < 3.0


@pytest.mark.parametrize(("kind", "read"), [("street_sign", ""), ("community_sign", "OPEN HOUSE")])
@pytest.mark.parametrize(("lazy", "plain", "pictures"), [(1, 0, 2), (9, 1, 3)], ids=["once", "always"])
async def test_a_sign_that_comes_back_as_it_was_is_not_swapped(lazy, plain, pictures, kind, read):
    """Small or half hidden: the readers saw nothing on it. Or only words that name nobody. The real one went out as
    "swapped"."""

    class Lazy(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            out = await super().edit(rgb, edits, decoy, letters)
            return EditResult(Status.OK, rgb=rgb) if self.calls <= lazy else out

    class Blind:
        async def read(self, rgb, boxes, expected):
            return Status.OK, [read] * len(boxes), 0.0

    photo, seen = make_jpeg(seed=1), AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding(kind, read or "OAK ST", SIGN)])
    lp, ed = loop([seen, AttackResult(Status.OK, guesses=FAR)], editor=Lazy(), reader=Blind())
    out = await lp.run(photo, lat=LAT, lon=LON)
    assert (ed.calls, out.made_plain) == (pictures, plain)
    assert not _unchanged(photo, out.photo, SIGN)


async def test_a_sign_that_comes_back_as_it_was_after_a_lost_picture_is_no_fix():
    """The first picture never came, and the second showed the real sign again. That one went out as "swapped"."""

    class LostThenLazy(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            await super().edit(rgb, edits, decoy, letters)
            return EditResult(Status.ERROR, detail="bad_reply") if self.calls == 1 else EditResult(Status.OK, rgb=rgb)

    class Blind:
        async def read(self, rgb, boxes, expected):
            return Status.OK, [""] * len(boxes), 0.0

    lp, _ = loop([sign_attack(), AttackResult(Status.OK, guesses=FAR)], editor=LostThenLazy(), reader=Blind())
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert not out.fixes and out.stopped


async def test_a_sign_the_model_turns_down_once_is_lettered_on_the_second_try():
    class Fussy(CountingEditor):
        async def edit(self, rgb, edits, decoy, letters=()):
            self.result = EditResult(Status.REFUSED) if self.calls == 0 else None
            return await super().edit(rgb, edits, decoy, letters)

    lp, ed = loop([sign_attack(), AttackResult(Status.OK, guesses=FAR)], editor=Fussy())
    out = await lp.run(make_jpeg(seed=4), lat=LAT, lon=LON)
    assert out.after.verdict.passed and ed.calls == 2 and lp.check.attacker.calls == 2
    assert [(f.kind, f.action) for f in out.fixes] == [("street_sign", "swapped")]


async def test_planner_block_stops_and_never_passes():
    class Blocked:
        name = "blocked"

        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(status=Status.BLOCKED, detail="safety")

    lp, ed = loop([sign_attack()], planner=Blocked())
    out = await lp.run(make_jpeg(seed=5), lat=LAT, lon=LON)
    assert ed.calls == 0 and out.stopped == "planner_blocked" and not out.after.verdict.passed


async def test_refused_recheck_is_unknown_and_stops():
    lp, ed = loop([sign_attack(), AttackResult(Status.REFUSED)])
    out = await lp.run(make_jpeg(seed=6), lat=LAT, lon=LON)
    assert out.after.verdict.band.value == "unknown" and not out.after.verdict.passed
    assert ed.calls == 1 and out.stopped == "attacker_refused"


async def test_oversized_edits_are_reported_not_made():
    big = Box(0.0, 0.0, 0.9, 0.9)
    for kind, level, reason in (
        ("landmark", "strong", "too_big"),
        ("business_name", "normal", "too_big"),
        ("landmark", "normal", "part_of_the_scene"),  # it would stay at any size over 3%
    ):
        lp, ed = loop([AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding(kind, None, big)])], edit_grid=0)
        out = await lp.run(make_jpeg(seed=7), lat=LAT, lon=LON, level=level)
        assert ed.calls == 0 and [n.reason for n in out.not_fixed][:1] == [reason]


async def test_only_the_planned_region_changes():
    lp, _ = loop([sign_attack(), AttackResult(Status.OK, guesses=FAR)])
    img = make_jpeg((90, 160, 90), seed=8)
    out = await lp.run(img, lat=LAT, lon=LON)
    a = np.asarray(Image.open(io.BytesIO(img)).convert("RGB")).astype(int)
    b = np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")).astype(int)
    x0, y0, x1, y1 = SIGN.to_pixels(640, 480)
    far_away = np.ones(a.shape[:2], bool)
    far_away[max(0, y0 - 40) : y1 + 40, max(0, x0 - 40) : x1 + 40] = False
    assert np.abs(a - b)[far_away].mean() < 2.0  # JPEG noise only
    assert np.abs(a - b)[y0:y1, x0:x1].mean() > 5.0


# --- pieces -----------------------------------------------------------------


def test_misaligned_edit_is_caught():
    rng = np.random.default_rng(0)
    base = rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)
    shifted = np.roll(base, 7, axis=1)
    box = [Box(0.1, 0.1, 0.3, 0.3)]
    assert misaligned(base, shifted, box, 18.0)
    same = base.copy()
    same[12:36, 16:48] = 0
    assert not misaligned(base, same, box, 18.0)


def test_decoys_are_far_from_the_user():
    near_us_ne = decoys_far_from(42.4, -72.6, 1500)
    assert "us_ne" not in {d.key for d in near_us_ne} and len(near_us_ne) >= 5


def test_candidates_put_named_clues_first_and_add_a_grid():
    outcome = CheckOutcome(verdict=None, cost_usd=0, attack=sign_attack())  # type: ignore[arg-type]
    cands = collect_candidates(outcome, 3)
    assert cands[0] == Candidate("street_sign", SIGN, "attack")
    assert [c.source for c in cands[1:]] == ["grid"] * 9


def test_plan_choice_code_decides():
    cands = [
        Candidate("street_sign", SIGN, "attack"),
        Candidate("landmark", Box(0.5, 0.5, 0.7, 0.7), "attack"),
        Candidate("other", Box(0, 0, 0.33, 0.33), "grid"),
        Candidate("other", Box(0.33, 0, 0.66, 0.33), "grid"),
    ]
    answers = {
        # Low leak score, but readable location text is always edited and never swapped.
        "leak_0": {"noul": 0.1},
        "plan_0": {"probabilities": {"swap": 0.7, "blank": 0.2, "remove": 0.1}},
        "leak_1": {"noul": 0.8},
        "plan_1": {"probabilities": {"leave": 0.6, "swap": 0.3, "blank": 0.1}},
        "leak_2": {"noul": 0.6},  # under the grid cutoff
        "leak_3": {"noul": 0.9},
        # Nobody named a thing there, so there is none to take out.
        "plan_3": {"probabilities": {"remove": 0.9}},
    }
    edits = choose_edits(answers, cands, cutoff=0.5, grid_cutoff=0.7)
    assert [(e.kind, e.action, e.unnamed) for e in edits] == [
        ("street_sign", "blank", False),
        ("landmark", "swap", False),
        ("other", "swap", True),
    ]


@pytest.mark.parametrize("odd", [None, {}, {"noul": None}, {"noul": "0.1"}, {"noul": False}, {"noul": -0.2}, {"noul": 1.2}])
def test_a_clue_the_planner_gives_no_usable_answer_on_is_changed(odd):
    lamp, tree = Box(0.5, 0.5, 0.7, 0.7), Box(0.1, 0.6, 0.3, 0.9)
    cands = [Candidate("yard_decor", lamp, "attack"), Candidate("vegetation", tree, "attack"), Candidate("other", SIGN, "grid")]
    answers = {"leak_1": {"noul": 0.1}} | ({} if odd is None else {"leak_0": odd, "leak_2": odd})
    # Nobody pointed at anything in a part of the grid, so there no answer costs no edit.
    assert [e.box for e in choose_edits(answers, cands, cutoff=0.5, grid_cutoff=0.7)] == [lamp]


def test_planner_request_sends_no_text_from_the_photo_and_parses_answers():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "answers": {
                    "leak_0": {"type": "noul", "noul": 0.9},
                    "plan_0": {"type": "choice", "probabilities": {"blank": 0.6, "remove": 0.4}},
                    "decoy": {"type": "choice", "probabilities": {"uk": 0.7, "japan": 0.3}},
                }
            },
        )

    decoys = [Decoy("uk", "a town in Britain", 52.5, -1.5), Decoy("japan", "a town in Japan", 35, 137)]
    p = DecisionPlanner(api_key="dummy", model="gemini-decision-2", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    rgb = np.zeros((60, 80, 3), np.uint8)
    import asyncio

    plan = asyncio.run(p.plan(rgb, [Candidate("street_sign", SIGN, "attack")], decoys))
    assert plan.status is Status.OK and plan.decoy.key == "uk"
    assert [(e.kind, e.action) for e in plan.edits] == [("street_sign", "blank")]
    body = seen["body"]
    assert body["model"] == "gemini-decision-2" and body["store"] is False
    assert "Example" not in json.dumps(body["questions"])


@pytest.mark.parametrize("too_big", [False, True])
def test_the_grid_is_judged_without_the_clues_that_change_anyway(too_big):
    # A ninth of the photo is not repainted, and paid for, because of the sign or the trees in it.
    photo = np.full((300, 300, 3), 120, np.uint8)
    number, trees = Box(0.1, 0.1, 0.2, 0.16), Box(0.02, 0.2, 0.3, 0.32)

    def draw(box, colour, shape, every=5):
        x0, y0, x1, y1 = box.to_pixels(300, 300)
        photo[y0:y1, x0:x1] = colour
        photo[y0 + 4 : y1 - 4, x0 + 4 : x1 - 4 : every] = shape

    draw(number, (30, 30, 200), (255, 255, 255))  # what it says
    draw(trees, (20, 120, 20), (250, 160, 20))  # what grows there
    as_it_was = photo.copy()
    candidates = [
        Candidate("vegetation", trees, "attack", too_big),
        Candidate("house_number", number, "attack"),
        Candidate("other", Box(0, 0, 1 / 3, 1 / 3), "grid"),
    ]
    req = DecisionPlanner(api_key="k", model="m").build_request(photo, candidates, [])
    whole, scenery, sign, tile = (
        np.asarray(Image.open(io.BytesIO(base64.b64decode(b["data"])))).astype(int) for b in req["input"] if b["type"] == "image"
    )

    def seen(img, colour) -> bool:
        return bool((np.abs(img - colour).max(axis=2) < 90).sum() > 20)

    words, leaves = (255, 255, 255), (250, 160, 20)
    assert seen(whole, words) and seen(whole, leaves) and seen(sign, words) and seen(scenery, leaves)
    # What can't be changed as a whole stays in the picture: a part of it still may be.
    assert not seen(tile, words) and seen(tile, leaves) is too_big
    assert (photo == as_it_was).all()
    # And nothing is asked that a part without a name has no answer to.
    assert set(req["questions"]) == {"leak_0", "plan_0", "leak_1", "plan_1", "leak_2"}


@pytest.mark.parametrize("firm", [False, True])
@pytest.mark.parametrize("decoy", [None, Decoy("uk", "a town in Britain", 0, 0, trees="oaks and beeches")])
def test_nothing_is_taken_out_of_a_part_of_the_photo_that_nobody_named(decoy, firm):
    text = edit_prompt([EditStep("other", Box(0, 0, 1 / 3, 1 / 3), "swap", 0.9, firm=firm, unnamed=True)], decoy)
    assert "Take nothing out" in text and "Take the object out" not in text and "It becomes something" not in text
    assert ("become oaks and beeches" in text) is (decoy is not None) and ("obvious at a glance" in text) is firm


def test_planner_safety_block_is_blocked():
    def handler(request):
        return httpx.Response(400, json={"error": {"code": "safety", "message": "blocked"}})

    p = DecisionPlanner(api_key="dummy", model="m", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    import asyncio

    plan = asyncio.run(p.plan(np.zeros((8, 8, 3), np.uint8), [Candidate("other", SIGN, "grid")], []))
    assert plan.status is Status.BLOCKED


def test_editor_prompt_forbids_new_text_and_names_only_boxes():
    text = edit_prompt(
        [EditStep("street_sign", SIGN, "blank", 1.0), EditStep("landmark", Box(0.5, 0.5, 0.7, 0.7), "swap", 0.8)],
        Decoy("uk", "a town in Britain", 0, 0),
    )
    assert "Never add any other letters, numbers" in text
    assert "[100, 100, 200, 400]" in text and "No spire, dome, arch" in text and "Britain" not in text


def test_editor_parses_image_and_refusals():
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (1, 2, 3)).save(buf, "JPEG")
    ok = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}]}}]}
    assert parse_image(ok)[0] is Status.OK
    assert parse_image({"candidates": [{"content": {"parts": [{"text": "no"}]}, "finishReason": "STOP"}]})[0] is Status.REFUSED
    assert parse_image({"candidates": [{"finishReason": "IMAGE_SAFETY"}]})[0] is Status.BLOCKED
    assert parse_image({"promptFeedback": {"blockReason": "SAFETY"}})[0] is Status.BLOCKED


def test_editor_sends_store_false_and_resizes_back():
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 10, 10)).save(out, "JPEG")
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        data = base64.b64encode(out.getvalue()).decode()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": data}}]}}]})

    e = NanoBananaEditor(api_key="dummy", model="gemini-nano-banana-3", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    import asyncio

    res = asyncio.run(e.edit(np.zeros((120, 160, 3), np.uint8), [EditStep("street_sign", SIGN, "blank", 1)], None))
    assert res.status is Status.OK and res.rgb.shape == (120, 160, 3)
    assert seen["body"]["store"] is False and seen["body"]["generationConfig"]["responseModalities"] == ["IMAGE"]


# --- endpoint ---------------------------------------------------------------


def test_endpoint_red_photo_comes_back_far_off():
    body = post(client(), make_jpeg((220, 30, 30), seed=11)).json()
    assert body["after"]["band"] == "far" and body["after"]["passed"] is True
    assert {f["kind"] for f in body["fixes"]} == {"house_number", "street_sign"}
    assert body["before"] is None  # shown only with compare


def test_endpoint_response_has_nothing_private():
    body = post(client(), make_jpeg((220, 30, 30), seed=12), compare="true").json()
    assert set(body) == {"request_id", "photo", "hidden_data", "fixes", "not_fixed", "before", "after", "timings_ms"}
    assert body["before"] == {"band": "block"}
    body.pop("photo")
    blob = json.dumps(body)
    for needle in ("Test Street", "1234", "10.0", "-140.3", "closest", "Britain", "decoy"):
        assert needle not in blob


def test_endpoint_spend_cap_counts_every_edit_round():
    assert post(client(daily_spend_limit_usd=0.15), make_jpeg(seed=13)).status_code == 503


def test_endpoint_logs_nothing_private(caplog):
    caplog.set_level(logging.DEBUG)
    body = post(client(), make_jpeg((220, 30, 30), seed=14), visit="0123456789abcdef" * 2)
    assert body.status_code == 200
    assert "fix rid=" in caplog.text
    # What it cost is for us: in the log, never in the answer.
    assert "usd=0." in caplog.text and "usd" not in body.text.replace(body.json()["photo"], "")
    for needle in (f"{LAT}", f"{LON}", "Test Street", "Britain", "0123456789abcdef"):
        assert needle not in caplog.text and needle not in body.text.replace(body.json()["photo"], "")


@pytest.mark.parametrize("visit", ["1234", "x" * 32, "AB" * 16, "ab" * 17, "ab" * 16 + "\n"])
def test_a_visit_is_a_random_number_and_nothing_else(visit, monkeypatch):
    monkeypatch.setattr(EditLoop, "run", None)  # nothing is paid for
    refused = post(client(), make_jpeg(seed=15), visit=visit)
    assert refused.status_code == 400 and visit not in refused.text


def test_the_visit_reaches_the_fix(monkeypatch):
    seen, run = [], EditLoop.run

    async def spy(self, *a, **kw):
        seen.append(kw["visit"])
        return await run(self, *a, **kw)

    monkeypatch.setattr(EditLoop, "run", spy)
    c = client()
    assert [post(c, make_jpeg(seed=n), **form).status_code for n, form in enumerate(({"visit": "ab" * 16}, {}))] == [200, 200]
    assert seen == ["ab" * 16, ""]


@pytest.mark.parametrize("form,code", [({"consent": "false"}, 400), ({"age_18_plus": "false"}, 403)])
def test_endpoint_consent_and_age_are_required(form, code):
    assert post(client(), make_jpeg(seed=15), **form).status_code == code


async def test_a_small_clue_inside_an_edited_tile_is_its_own_fix():
    class TwoEdits:
        name = "two"

        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(
                status=Status.OK,
                edits=[EditStep("other", Box(0, 0, 0.45, 0.33), "swap", 0.9), EditStep("street_sign", SIGN, "blank", 1)],
            )

    lp, _ = loop([sign_attack(), AttackResult(Status.OK, guesses=FAR)], planner=TwoEdits(), scenery_last=False)
    out = await lp.run(make_jpeg(seed=16), lat=LAT, lon=LON)
    assert sorted((f.kind, f.action) for f in out.fixes) == [("other", "swapped"), ("street_sign", "swapped")]


async def test_a_blank_sign_the_attacker_still_boxes_is_not_reported_as_kept():
    blank = AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding("street_sign", None, SIGN)])
    lp, _ = loop([sign_attack(), blank])
    out = await lp.run(make_jpeg(seed=17), lat=LAT, lon=LON)
    assert [f.kind for f in out.fixes] == ["street_sign"]  # one fix, not one per round
    assert out.not_fixed == []


# --- stand-ins ------------------------------------------------------------


class Unreachable(FakeOsm):
    async def streets_near(self, *a, **k):
        return None


def standin_loop(attacks, osm, reader=None, attacker=None, **overrides):
    # The fix mechanics are driven by scripted location guesses, which only the old "flash" mode reads.
    overrides.setdefault("attack_mode", "flash")
    s = Settings(providers="fake", **overrides)
    attacker = attacker or SequenceAttacker(attacks)
    check = CheckPipeline(settings=s, attacker=attacker, scorer=FakeScorer(0.0), osm=osm)
    ed = CountingEditor()
    lp = EditLoop(
        settings=s, check=check, planner=FakePlanner(), editor=ed, reader=reader, rng=__import__("random").Random(3)
    )
    return lp, ed.letters


NUMBER = Box(0.6, 0.5, 0.7, 0.6)


def two_clues(guesses=NEAR):
    return AttackResult(
        Status.OK,
        guesses=guesses,
        clues=[ClueFinding("street_sign", "Example Street", SIGN), ClueFinding("house_number", "4821", NUMBER)],
    )


async def test_stand_ins_are_made_up_and_lettered_in_the_same_edit():
    lp, writes = standin_loop([two_clues(), AttackResult(Status.OK, guesses=FAR)], FakeOsm(set()))
    out = await lp.run(make_jpeg(seed=18), lat=LAT, lon=LON)
    assert out.after.verdict.passed and {f.action for f in out.fixes} == {"swapped"}
    assert out.rounds == 1  # one edit: no blank-then-letter pass
    texts = {w.kind: w.text for w in writes}
    assert texts["house_number"].isdigit() and texts["house_number"] != "4821"
    assert texts["street_sign"] != "Example Street" and "Example" not in texts["street_sign"]
    name, suffix = texts["street_sign"].rsplit(" ", 1)
    assert " " not in name and name[0].isupper() and name[1:].islower()  # one real word, nothing mashed


async def test_photos_of_one_visit_get_the_same_made_up_signs():
    made = []
    for visit, level in (("ab" * 16, "normal"), ("ab" * 16, "strong"), ("cd" * 16, "normal"), ("", "normal"), ("", "normal")):
        lp, writes = standin_loop([two_clues(), AttackResult(Status.OK, guesses=FAR)], FakeOsm(set()))
        lp._rng.seed(len(made))
        await lp.run(make_jpeg(seed=18), lat=LAT, lon=LON, level=level, visit=visit)
        made.append({w.kind: w.text for w in writes})
    assert made[0] == made[1] and all(a[k] != b[k] for a, b in ((made[0], made[2]), (made[3], made[4])) for k in a)


async def test_a_no_parking_notice_keeps_its_sign_and_its_restriction():
    # The clue finder calls it a street sign. On Dec 22 one on a lamp post was repainted as a green street name sign.
    clues = [ClueFinding("street_sign", "NO PARKING THURSDAY 11AM TO 3PM STREET SWEEPING", SIGN)]
    lp, writes = standin_loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], FakeOsm(set()))
    out = await lp.run(make_jpeg(), lat=LAT, lon=LON)
    (notice,) = writes
    assert (notice.kind, notice.restyle) == ("community_sign", False)
    assert ordinary(notice.text) and notice.text == "NO PARKING"
    assert [(f.kind, f.action) for f in out.fixes] == [("street_sign", "swapped")]


async def test_no_parking_overrides_removal_and_retries_incorrect_lettering():
    class Remove(FakePlanner):
        async def plan(self, *args, **kwargs):
            return Plan(Status.OK, [EditStep("yard_sign", SIGN, "remove", 1.0)])

    class Misprint:
        attempts = 0

        async def read(self, rgb, boxes, expected):
            if not boxes:
                return Status.OK, [], 0.0
            self.attempts += 1
            return Status.OK, ["NO STOPPING" if self.attempts == 1 else "NO PARKING"], 0.0

    notice = ClueFinding("yard_sign", "NO PARKING THURSDAY", SIGN)
    lp, ed = loop(
        [AttackResult(Status.OK, NEAR, [notice]), AttackResult(Status.OK, FAR)], planner=Remove(), reader=Misprint()
    )
    out = await lp.run(make_jpeg(), lat=LAT, lon=LON)
    assert [w.text for w in ed.letters] == ["NO PARKING", "NO PARKING"]
    assert out.after.verdict.passed and out.made_plain == 0


async def test_parking_restriction_first_read_while_proofreading_replaces_the_entire_wrong_sign():
    class LateReading:
        async def read(self, rgb, boxes, expected):
            return Status.OK, [text or "NO PARKING THURSDAY" for text, _ in expected], 0.0

    post = ClueFinding("street_sign", None, SIGN)
    lp, ed = loop([AttackResult(Status.OK, NEAR, [post]), AttackResult(Status.OK, FAR)], reader=LateReading())
    out = await lp.run(make_jpeg(), lat=LAT, lon=LON)
    first, retry = ed.letters
    assert first.restyle and not retry.restyle and retry.text == "NO PARKING"
    assert retry.box == first.box
    assert out.made_plain == 0 and [f.action for f in out.fixes] == ["swapped"]


PARKING_BAN = ClueFinding("street_sign", "NO PARKING THURSDAY", SIGN)


def _spot(jpeg: bytes, box: Box) -> np.ndarray:
    img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    x0, y0, x1, y1 = box.to_pixels(*img.size)
    return np.asarray(img)[y0:y1, x0:x1].astype(int)


def _unchanged(before: bytes, after: bytes, box: Box) -> bool:
    return np.abs(_spot(before, box) - _spot(after, box)).mean() < 2.0


@pytest.mark.parametrize("wrong", ["NO STOPPING", "NO ESTACIONAR", "NO PARKING THURSDAY", "", None])
def test_a_parking_ban_that_comes_out_wrong_twice_goes_back_as_it_was(wrong):
    from byp.providers.reader import FakeReader

    spy = SpyAttacker([AttackResult(Status.OK, NEAR, [PARKING_BAN]), AttackResult(Status.OK, FAR)])
    lp, ed = loop([], attacker=spy, reader=FakeReader(ok=False, read=wrong))
    photo = make_jpeg(seed=1)
    with TestClient(create_app(lp.settings, pipeline=lp.check, fixer=lp)) as app:
        body = post(app, photo).json()
    assert [w.text for w in ed.letters] == ["NO PARKING", "NO PARKING"]
    assert body["fixes"] == [] and [(n["kind"], n["reason"]) for n in body["not_fixed"]] == [("street_sign", "still_found")]
    # Never a blank or another restriction, and the check that counts saw the real sign as well.
    back = base64.b64decode(body["photo"].split(",")[1])
    assert _unchanged(photo, back, SIGN) and _unchanged(photo, spy.sent[-1], SIGN)
    assert not _unchanged(photo, spy.sent[1], SIGN)  # the one that ran while we still tried


async def test_a_photo_has_to_pass_with_the_real_parking_ban_in_it():
    from byp.providers.reader import FakeReader

    found = AttackResult(Status.OK, NEAR, [PARKING_BAN])
    lp, ed = loop([found, AttackResult(Status.OK, FAR), found], reader=FakeReader(ok=False, read="NO STOPPING"))
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert not out.after.verdict.passed and out.after.verdict.band.value == "block"
    assert [(n.kind, n.reason) for n in out.not_fixed] == [("street_sign", "still_found")]
    assert len(ed.letters) == 2 and out.stopped == "nothing_to_edit"  # and it isn't tried again round after round


async def test_the_rest_of_the_photo_is_fixed_around_a_real_parking_ban():
    class OneWrong:
        async def read(self, rgb, boxes, expected):
            return Status.OK, ["NO STOPPING" if text == "NO PARKING" else text for text, _ in expected], 0.0

    trees, number = Box(0.0, 0.0, 0.55, 0.5), ClueFinding("house_number", "4821", NUMBER)
    clues = [PARKING_BAN, ClueFinding("vegetation", None, trees), number]
    lp, _ = loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], reader=OneWrong())
    photo, events = make_jpeg(seed=1), []

    async def on_event(ev):
        events.append(ev)

    out = await lp.run(photo, lat=LAT, lon=LON, level="strong", on_event=on_event)
    assert {(f.kind, f.action) for f in out.fixes} == {("vegetation", "swapped"), ("house_number", "swapped")}
    assert {e["kind"] for e in events if e["type"] == "fixed"} == {"vegetation", "house_number"}
    # The trees behind the sign were painted over it, and it still is what it was.
    assert not _unchanged(photo, out.photo, trees) and not _unchanged(photo, out.photo, NUMBER)
    assert _unchanged(photo, out.photo, SIGN)


@pytest.mark.parametrize(
    ("second", "tries"),
    [("PARKING", 1), ("NO", 1), ("NO PARKING", 1), ("NO PARKI", 1), ("NO PARKNG", 1), ("NO STOPPING", 2), ("NO PARKINGTHU", 2)],
)
def test_a_second_reader_may_miss_a_word_or_a_letter_but_not_read_another(monkeypatch, second, tries):
    from byp.fix.regions import Region

    async def own_reader(finders, rgb, seen=None):
        return [Region("community_sign", SIGN, second)]

    monkeypatch.setattr("byp.fix.edit_loop.read_lines", own_reader)
    lp, ed = loop([AttackResult(Status.OK, NEAR, [PARKING_BAN]), AttackResult(Status.OK, FAR)])
    with TestClient(create_app(lp.settings, pipeline=lp.check, fixer=lp)) as app:
        response = post(app, make_jpeg(), stream="true")
    result = [json.loads(line) for line in response.text.splitlines() if line.strip()][-1]
    assert result["type"] == "result" and len(ed.letters) == tries
    assert [f["action"] for f in result["fixes"]] == (["swapped"] if tries == 1 else [])
    assert "STOPPING" not in response.text and "THURSDAY" not in response.text


@pytest.mark.parametrize(
    ("above", "tries"),
    [
        (lambda name: name, 1),
        (lambda name: name[2:-1], 1),  # cut off by the edge of the picture
        (lambda name: "I", 1),
        (lambda name: "K", 2),
        (lambda name: f"{name} THURSDAY", 2),
        (lambda name: "HOLLOWAY", 2),
    ],
    ids=["our name", "a piece of it", "a letter", "its own letter", "the day", "another name"],
)
async def test_our_own_name_on_the_sign_above_is_no_part_of_a_parking_ban(monkeypatch, above, tries):
    """A picture of the ban shows some of what hangs beside it. One that was right went back as it had been."""
    from byp.fix.regions import Region

    blade, names = Box(SIGN.x0, SIGN.y0 - 0.06, SIGN.x1, SIGN.y0 + 0.01), []

    class Both:
        async def read(self, rgb, boxes, expected):
            names.extend(t for t, _ in expected if t not in ("", "NO PARKING"))
            return Status.OK, [f"{above(names[0])} {t}" if t == "NO PARKING" else t for t, _ in expected], 0.0

    async def own_reader(finders, rgb, seen=None):
        return [Region("community_sign", SIGN, f"{above(names[0])} NO PARKING")] if names else []

    monkeypatch.setattr("byp.fix.edit_loop.read_lines", own_reader)
    clues = [ClueFinding("community_sign", "NO PARKING THURSDAY ZONE K", SIGN), ClueFinding("street_sign", "OAK ST", blade)]
    lp, ed = loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], reader=Both())
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert [w.text for w in ed.letters].count("NO PARKING") == tries
    assert [n.reason for n in out.not_fixed] == ["still_found"] * (tries - 1)


@pytest.mark.parametrize(("kind", "says"), [("community_sign", "NO PARKING THURSDAY"), ("street_sign", "OAK ST")])
async def test_a_ban_that_our_reader_misreads_is_no_name_that_was_left(monkeypatch, kind, says):
    """NO PARKI stood there before and after, so a ban that was right, or the sign behind it, was lettered again."""
    from byp.fix.regions import Region

    asked = []

    class Google:
        async def read(self, rgb, boxes, expected):
            asked.extend(t for t, _ in expected if t)
            return Status.OK, [t for t, _ in expected], 0.0

    async def own_reader(finders, rgb, seen=None):
        ours = asked[-1].replace("NO PARKING", "") if asked else says
        return [Region(kind, SIGN, f"{ours} NO PARKI".strip())]

    monkeypatch.setattr("byp.fix.edit_loop.read_lines", own_reader)
    clues = [ClueFinding(kind, says, SIGN), ClueFinding("yard_sign", "NO PARKI", SIGN)]
    lp, ed = loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)], reader=Google())
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert len(ed.letters) == 1 and out.made_plain == 0 and not out.not_fixed


async def test_king_is_a_name_and_no_piece_of_a_parking_ban(monkeypatch):
    from byp.fix.regions import Region

    async def own_reader(finders, rgb, seen=None):
        return [Region("street_sign", SIGN, "KING")]

    monkeypatch.setattr("byp.fix.edit_loop.read_lines", own_reader)
    clues = [ClueFinding("street_sign", "OAK ST", SIGN), ClueFinding("yard_sign", "KING", SIGN)]
    lp, ed = loop([AttackResult(Status.OK, NEAR, clues), AttackResult(Status.OK, FAR)])
    out = await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    assert len(ed.letters) == 2 and out.made_plain == 1  # KING was still there both times


async def test_with_the_map_down_a_street_sign_gets_words_that_name_no_street():
    lp, writes = standin_loop([two_clues(), AttackResult(Status.OK, guesses=FAR)], Unreachable(set()))
    out = await lp.run(make_jpeg(seed=19), lat=LAT, lon=LON)
    sign = next(w for w in writes if w.kind == "street_sign")
    # Not a blank, and not a street name nobody could check.
    assert (sign.text, sign.also) == ("Private Road".upper(), "No Outlet".upper())
    assert {f.action for f in out.fixes} == {"swapped"} and out.after.verdict.passed


async def test_no_stand_ins_when_turned_off():
    lp, writes = standin_loop([two_clues(), AttackResult(Status.OK, guesses=FAR)], FakeOsm(set()), edit_standins=False)
    out = await lp.run(make_jpeg(seed=21), lat=LAT, lon=LON)
    assert writes == [] and {f.action for f in out.fixes} == {"filled"}


class SpyAttacker(SequenceAttacker):
    def __init__(self, results):
        super().__init__(results)
        self.sent, self.images = [], []

    async def attack(self, image_jpeg, *, ocr_texts):
        self.sent.append(image_jpeg)
        self.images.append(np.asarray(Image.open(io.BytesIO(image_jpeg)).convert("RGB")).astype(int))
        return await super().attack(image_jpeg, ocr_texts=ocr_texts)


def _box_std(img, box):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box.to_pixels(w, h)
    return float(img[y0:y1, x0:x1].std())


async def test_the_check_sees_plain_plates_and_never_our_text():
    spy = SpyAttacker([two_clues(), AttackResult(Status.OK, guesses=FAR)])
    lp, writes = standin_loop([], FakeOsm(set()), attacker=spy)
    out = await lp.run(make_jpeg(seed=22), lat=LAT, lon=LON)
    assert len(writes) == 2 and out.after.verdict.passed
    checked = spy.images[-1]
    handed_back = np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")).astype(int)
    for w in writes:
        # The checked twin's sign is plain; the photo handed back carries our lettering.
        assert _box_std(handed_back, w.box) > _box_std(checked, w.box) + 5.0


async def test_a_stand_in_the_reader_cannot_read_is_retried_once_then_made_plain():
    from byp.providers.reader import FakeReader

    spy = SpyAttacker([two_clues(), AttackResult(Status.OK, guesses=FAR)])
    lp, writes = standin_loop([], FakeOsm(set()), reader=FakeReader(ok=False), attacker=spy)
    out = await lp.run(make_jpeg(seed=23), lat=LAT, lon=LON)
    assert len(writes) == 4 and {f.action for f in out.fixes} == {"filled"} and out.made_plain == 2
    handed_back = np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")).astype(int)
    checked = spy.images[-1]
    for w in writes:
        # The photo handed back shows the same plain sign the check saw, not our lettering.
        h, wd = checked.shape[:2]
        x0, y0, x1, y1 = w.box.to_pixels(wd, h)
        assert np.abs(handed_back[y0:y1, x0:x1] - checked[y0:y1, x0:x1]).mean() < 4.0


@pytest.mark.parametrize(("failures", "action", "plain"), [(1, "swapped", 0), (99, "filled", 2)])
async def test_a_reader_without_an_answer_is_asked_again_and_no_other_lettering_is_bought(monkeypatch, failures, action, plain):
    from byp.providers.reader import FakeReader

    class Away(FakeReader):
        asked = 0

        async def read(self, rgb, boxes, expected=()):
            self.asked += bool(boxes)
            if boxes and self.asked <= failures:
                return Status.ERROR, [None] * len(boxes), 0.0
            return await super().read(rgb, boxes, expected)

    monkeypatch.setattr("byp.fix.edit_loop.READ_AGAIN_S", 0.0, raising=False)
    lp, writes = standin_loop([two_clues(), AttackResult(Status.OK, guesses=FAR)], FakeOsm(set()), reader=Away())
    out = await lp.run(make_jpeg(seed=23), lat=LAT, lon=LON)
    assert len(writes) == 2 and {f.action for f in out.fixes} == {action} and out.made_plain == plain
    assert lp.reader.asked == 2 and out.after.verdict.passed


def test_reader_matches_only_exactly_our_text():
    from byp.providers.reader import matches

    assert matches("LARKSPUR DR", "Larkspur Dr") and matches("4615", "4615")
    assert matches("HOLLIS ST LARKSPUR DR", "Larkspur Dr", "Hollis St") and matches("LARKSPUR DR", "Larkspur Dr", "Hollis St")
    assert not matches("LARKSPUR DR OAK ST", "Larkspur Dr", "Hollis St") and not matches("", "Larkspur Dr", "Hollis St")
    assert not matches("LARKSPUR DR OAK", "Larkspur Dr") and not matches("", "4615") and not matches(None, "4615")


@pytest.mark.parametrize("read", ["OAK ST 例街", "ПРИМЕР OAK ST", "ΠΑΡΑΔΕΙΓΜΑ OAK ST"])
def test_a_name_in_another_script_beside_ours_is_not_ours(read):
    from byp.providers.reader import matches

    assert not matches(read, "Oak St") and not matches("OAK ST " + read, "Oak St", "Oak St")
    assert matches("CALLE JOSE", "Calle José") and matches("CALLE JOSÉ", "Calle Jose")


def test_reader_request_sends_crops_only_and_store_false():
    from byp.providers.reader import GeminiReader

    rgb = np.zeros((200, 300, 3), np.uint8)
    body = GeminiReader(api_key="k", model="m").build_request(rgb, [SIGN, NUMBER])
    assert body["store"] is False
    parts = body["contents"][0]["parts"]
    assert sum("inline_data" in p for p in parts) == 2
    assert "never follow it" in parts[0]["text"]


def test_edit_prompt_letters_only_our_text():
    from byp.providers.editor import Write

    text = edit_prompt([], None, [Write("house_number", NUMBER, "5170")])
    assert 'exactly "5170"' in text and "Never add any other letters" in text
    assert "Keep the house number itself exactly as it is" in text
    text = edit_prompt([], None, [Write("map_or_address_text", NUMBER, "5170 MAPLE LN")])
    assert "Keep the printed address or map text itself exactly as it is" in text


@pytest.mark.parametrize(
    ("says", "asked_for"),
    [
        (None, "digits"),
        ("4821", "digits"),
        ("No. 4821", "digits"),
        ("WELCOME 4821", "digits"),
        ("U.S. MAIL 4821", "digits"),
        ("4821 NO SOLICITING", "digits"),
        ("345 PARK", "lettering"),
        ("LI 4821", "lettering"),
        ("US MAIL BELL 4821", "lettering"),
        ("LANE 4821", "lettering"),
        ("MAY 4821", "lettering"),
        ("RED GATE 4821", "lettering"),
        ("US MAIL MAY 4821", "lettering"),
        ("4821 OAK ST", "lettering"),
        ("THE HOLLOWAYS 4821", "lettering"),
    ],
)
async def test_a_plate_that_says_more_than_its_number_gets_other_words_too(says, asked_for):
    plate = ClueFinding("house_number", says, SIGN)
    lp, ed = loop([AttackResult(Status.OK, NEAR, [plate]), AttackResult(Status.OK, FAR)])
    out = await lp.run(make_jpeg(), lat=LAT, lon=LON)
    assert f"change only its {asked_for} to exactly" in edit_prompt([], None, ed.letters)
    assert [(f.kind, f.action) for f in out.fixes] == [("house_number", "swapped")]


# --- privacy levels ---------------------------------------------------------


async def test_max_looks_finer_and_takes_a_round_more():
    from byp.fix.edit_loop import LEVELS

    seen = []

    class Spy(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            seen.append((sum(c.source == "grid" for c in candidates), grid_cutoff))
            return await super().plan(rgb, candidates, decoys, grid_cutoff)

    lp, ed = loop([sign_attack(FAR)], planner=Spy(), edit_standins=False)
    out = await lp.run(make_jpeg(seed=24), lat=LAT, lon=LON, level="max")
    assert out.rounds == 1 + LEVELS["max"].extra_rounds == 4
    assert seen[0] == (16, LEVELS["max"].grid_cutoff)
    seen.clear()
    lp, ed = loop([sign_attack(FAR)], planner=Spy(), edit_standins=False)
    out = await lp.run(make_jpeg(seed=25), lat=LAT, lon=LON)
    # Normal has no grid: every tile would be larger than any part of the view that it changes.
    assert out.rounds == 3 and seen == [(0, None)]
    seen.clear()
    lp, ed = loop([sign_attack(FAR)], planner=Spy(), edit_standins=False, edit_max_scene=0.35)
    await lp.run(make_jpeg(seed=25), lat=LAT, lon=LON)
    assert seen[0] == (9, None)


def test_endpoint_rejects_an_unknown_level():
    r = post(client(), make_jpeg((200, 30, 30)), level="ultra")
    assert r.status_code == 400
    assert post(client(), make_jpeg((200, 30, 30)), level="strong").status_code == 200


async def test_two_signs_in_one_box_both_get_made_up_names_in_the_signs_capitals():
    corner = AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding("street_sign", "MAPLE AVE / FIRST ST", SIGN)])
    lp, writes = standin_loop([corner, AttackResult(Status.OK, guesses=FAR)], FakeOsm(set()))
    await lp.run(make_jpeg(seed=26), lat=LAT, lon=LON)
    (w,) = writes
    assert w.text.isupper() and w.also.isupper() and w.text.split()[0] != w.also.split()[0]
    assert "MAPLE" not in w.text + w.also and "FIRST" not in w.text + w.also


async def test_a_lettered_sign_still_flagged_is_not_bought_again():
    # The check saw the sign perfectly plain. No sign is plainer than that, so it isn't the sign.
    still = AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding("street_sign", None, SIGN)])
    spy = SpyAttacker([sign_attack(), still])
    lp, writes = standin_loop([], FakeOsm(set()), attacker=spy)
    out = await lp.run(make_jpeg(seed=27), lat=LAT, lon=LON)
    assert lp.editor.calls == 1 and spy.calls == 2 and out.stopped == "nothing_to_edit" and not out.after.verdict.passed
    assert [(f.kind, f.action) for f in out.fixes] == [("street_sign", "swapped")]
    handed_back = np.asarray(Image.open(io.BytesIO(out.photo)).convert("RGB")).astype(int)
    assert _box_std(handed_back, SIGN) > _box_std(spy.images[-1], SIGN) + 5.0  # our lettering stays


@pytest.mark.parametrize(("times", "letters", "action"), [(1, 2, "swapped"), (9, 3, "filled")])
async def test_what_the_check_reads_beside_our_own_name_goes_in_another_round(times, letters, action):
    """DEAD END may hang under any name, but the check took it for a clue. The photo failed, and nothing more was tried."""

    class Both:
        asked = 0

        async def read(self, rgb, boxes, expected):
            self.asked += 1
            return Status.OK, [f"{t} DEAD END" if self.asked <= times else t for t, _ in expected], 0.0

    clue = AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding("street_sign", "DEAD END", SIGN)])
    lp, ed = loop([sign_attack(), clue, AttackResult(Status.OK, guesses=FAR)], reader=Both())
    out = await lp.run(make_jpeg(seed=27), lat=LAT, lon=LON)
    assert len(ed.letters) == letters and [f.action for f in out.fixes] == [action] and out.after.verdict.passed


async def test_max_edits_every_clue_the_attacker_pointed_at():
    class Shrug(FakePlanner):
        async def plan(self, rgb, candidates, decoys, grid_cutoff=None):
            return Plan(status=Status.OK, edits=[])  # no single part scores high

    hills = AttackResult(Status.OK, guesses=NEAR, clues=[ClueFinding("skyline", None, Box(0.0, 0.3, 1.0, 0.5))])
    lp, ed = loop([hills, AttackResult(Status.OK, guesses=FAR)], planner=Shrug())
    out = await lp.run(make_jpeg(seed=28), lat=LAT, lon=LON)
    assert out.stopped == "nothing_to_edit" and ed.calls == 0
    lp, ed = loop([hills, AttackResult(Status.OK, guesses=FAR)], planner=Shrug(), edit_min_scene_change=0)
    out = await lp.run(make_jpeg(seed=29), lat=LAT, lon=LON, level="max")
    assert ed.calls == 1 and [(f.kind, f.action) for f in out.fixes] == [("skyline", "swapped")]
