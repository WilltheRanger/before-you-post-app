"""The check around the models: what they are shown, what the map is asked, and when a miss counts.

Fakes only; nothing goes online.
"""

import asyncio
import io

import pytest
from PIL import Image

from byp.config import Settings
from byp.fix.edit_loop import EditLoop
from byp.geo import Band
from byp.images import Box, decode_safely
from byp.pipeline import CheckPipeline, Probes
from byp.providers.base import AttackResult, ChoiceScore, ClueFinding, Option, ScoreResult, Status
from byp.providers.fake import FakeOsm, FakeScorer, ScriptedAttacker
from byp.providers.planner import FakePlanner
from byp.providers.spotter import FakeSpotter

from .conftest import make_jpeg
from .test_edit_loop import CountingEditor, SequenceAttacker

LAT, LON = 10.0001, -140.3102
SIGN = Box(0.1, 0.1, 0.4, 0.2)
NOTHING = AttackResult(Status.OK)


def pipe(attack=NOTHING, osm=None, scorer=None, **settings) -> CheckPipeline:
    attacker = attack if hasattr(attack, "attack") else ScriptedAttacker(attack)
    return CheckPipeline(
        settings=Settings(providers="fake", **settings), attacker=attacker, scorer=scorer or FakeScorer(0.0), osm=osm or FakeOsm()
    )


def saw(*clues) -> AttackResult:
    return AttackResult(Status.OK, clues=[ClueFinding(k, t, SIGN) for k, t in clues])


class CountingMap(FakeOsm):
    """Counts the questions. ``down`` answers "couldn't ask" that many times first."""

    def __init__(self, names=None, down=0):
        super().__init__(names)
        self.asked, self.down = [], down

    async def confirm_clues(self, clues, *a, **k):
        clues = list(clues)
        self.asked.append(clues)
        if len(self.asked) <= self.down:
            return {c: None for c in clues}
        return await super().confirm_clues(clues, *a, **k)


# --- names ----------------------------------------------------------------------


async def test_every_name_in_the_photo_is_looked_up_in_one_question():
    names = [f"Made Up Shop {i}" for i in range(12)] + ["Corner Cafe"]
    osm = CountingMap({"corner cafe"})
    out = await pipe(saw(*(("business_name", n) for n in names)), osm).run(make_jpeg(), lat=LAT, lon=LON)
    assert len(osm.asked) == 1 and len(osm.asked[0]) == 13
    # The thirteenth name is the one that gives the place away (before Dec 21 only 8 were checked).
    assert "confirmed_clue" in out.verdict.reasons and out.verdict.band is Band.BLOCK


async def test_with_the_map_down_words_the_phone_read_are_not_waved_through():
    osm = CountingMap(down=99)
    out = await pipe(osm=osm).run(make_jpeg(), lat=LAT, lon=LON, ocr_texts=["Corner Cafe"])
    assert (out.verdict.band, out.verdict.reasons) == (Band.UNKNOWN, ["name_lookup_unknown"])
    out = await pipe(osm=CountingMap(set())).run(make_jpeg(), lat=LAT, lon=LON, ocr_texts=["Corner Cafe"])
    assert out.verdict.passed and out.verdict.clues == []  # looked up, and nothing nearby has that name


async def test_a_failed_lookup_is_asked_again_and_an_answered_one_is_not():
    osm, probes = CountingMap(set(), down=1), Probes()
    p = pipe(saw(("yard_sign", "Made Up School")), osm)
    first = await p.run(make_jpeg(), lat=LAT, lon=LON, probes=probes)
    assert first.verdict.reasons == ["name_lookup_unknown"]
    assert (await p.run(make_jpeg(), lat=LAT, lon=LON, probes=probes)).verdict.passed
    assert (await p.run(make_jpeg(), lat=LAT, lon=LON, probes=probes)).verdict.passed
    assert len(osm.asked) == 2


async def test_an_address_on_a_shop_sign_is_looked_up_as_an_address():
    class Streets(FakeOsm):
        async def confirm_clue(self, kind, text, *a, **k):
            return kind == "map_or_address_text"

    out = await pipe(saw(("business_name", "Cafe 12 Example St")), Streets()).run(make_jpeg(), lat=LAT, lon=LON)
    assert out.verdict.band is Band.BLOCK and out.verdict.clues[0].kind == "map_or_address_text"


@pytest.mark.parametrize("kind", ["license_plate", "utility_tag", "road_marking"])
async def test_a_number_on_a_plate_or_tag_is_not_called_a_house_number(kind):
    out = await pipe(saw((kind, "4821")), FakeOsm({"4821"})).run(make_jpeg(), lat=LAT, lon=LON)
    assert [c.kind for c in out.verdict.clues] == [kind] and "readable_location_text" not in out.verdict.reasons


# --- towns and streets -------------------------------------------------------------


def spread(probs: dict[str, float]):
    """A scorer that splits its confidence over the options by label."""

    class Spread(FakeScorer):
        async def score(self, image_jpeg, *, towns, true_town, streets, true_street, **kw):
            out = await super().score(image_jpeg, towns=towns, true_town=true_town, streets=streets, true_street=true_street, **kw)
            for name, options, true in (("town", towns, true_town), ("street", streets, true_street)):
                named = {o.key: probs.get(o.label) for o in options}
                rest = (1 - sum(p for p in named.values() if p)) / max(1, sum(p is None for p in named.values()))
                p = {k: rest if v is None else v for k, v in named.items()}
                setattr(out, name, ChoiceScore(Status.OK, p[true], len(options), probs=p))
            return out

    return Spread(0.0)


class Places(FakeOsm):
    """Fifty towns (or streets) on a line heading north, ``step_m`` apart; the user is at the first."""

    def __init__(self, town_step_m=20_000, street_step_m=600, near=()):
        super().__init__(set())
        self.steps, self.near = {"Town": town_step_m, "Street": street_step_m}, dict(near)

    def _row(self, name, lat, lon, n):
        return [Option(f"{name}{i}", f"{name} {i}", lat + self.near.get(f"{name} {i}", i * self.steps[name]) / 111_320, lon) for i in range(n)]

    async def nearby_towns(self, lat, lon, n, radius_m):
        return self._row("Town", lat, lon, n), "Town0"

    async def nearby_streets(self, lat, lon, n, radius_m):
        return self._row("Street", lat, lon, n), "Street0"


async def test_naming_the_suburb_or_street_next_door_is_a_leak_too():
    next_door = Places(near=[("Town 7", 900), ("Street 3", 80)])
    out = await pipe(osm=next_door, scorer=spread({"Town 7": 0.9})).run(make_jpeg(), lat=LAT, lon=LON)
    assert (out.verdict.band, out.verdict.reasons) == (Band.TOWN, ["town_leak_above_chance"])
    out = await pipe(osm=next_door, scorer=spread({"Street 3": 0.6})).run(make_jpeg(), lat=LAT, lon=LON)
    assert (out.verdict.band, out.verdict.reasons) == (Band.BLOCK, ["street_leak_above_chance"])
    # A confident pick 20 km or six streets away is a miss, not a leak.
    out = await pipe(osm=Places(), scorer=spread({"Town 7": 0.9, "Street 3": 0.6})).run(make_jpeg(), lat=LAT, lon=LON)
    assert out.verdict.passed


async def test_a_dense_city_is_judged_against_its_own_odds():
    # Twenty suburbs within three miles: a scorer with no idea puts 40% of its confidence on them.
    dense = Places(near=[(f"Town {i}", 200 * i) for i in range(20)])
    assert (await pipe(osm=dense, scorer=spread({})).run(make_jpeg(), lat=LAT, lon=LON)).verdict.passed
    sure = spread({f"Town {i}": 0.039 for i in range(20)})  # each one looks harmless; together 78%
    out = await pipe(osm=dense, scorer=sure).run(make_jpeg(), lat=LAT, lon=LON)
    assert out.verdict.reasons == ["town_leak_above_chance"]


class Sparse(FakeOsm):
    """Three streets nearby and thirty a bit further out."""

    def __init__(self, streets=(3, 30)):
        super().__init__(set())
        self.streets, self.radii = streets, []

    async def nearby_streets(self, lat, lon, n, radius_m):
        self.radii.append(radius_m)
        count = self.streets[0] if len(self.radii) == 1 else self.streets[1]
        if count is None:
            return None, None
        opts = [Option(f"s{i}", f"Street {i}", lat, lon) for i in range(count)]
        return opts, opts[0].key if opts else None


async def test_too_few_streets_to_compare_widens_the_search_once():
    osm = Sparse()
    out = await pipe(osm=osm).run(make_jpeg(), lat=LAT, lon=LON)
    assert osm.radii == [2500, 10_000] and out.score.street.n_options == 30 and out.verdict.passed


@pytest.mark.parametrize(("streets", "asked"), [((None, 30), 1), ((0, 0), 2), ((1, None), 2)])
async def test_no_streets_to_compare_is_never_a_pass(streets, asked):
    osm = Sparse(streets)  # a map that couldn't answer isn't asked a bigger question
    out = await pipe(osm=osm).run(make_jpeg(), lat=LAT, lon=LON)
    assert len(osm.radii) == asked
    assert (out.verdict.band, out.verdict.reasons) == (Band.UNKNOWN, ["street_score_missing"])


# --- what the models are shown ------------------------------------------------------------


class Watching:
    name = "watching"

    def __init__(self):
        self.sizes = []

    async def attack(self, image_jpeg, *, ocr_texts):
        self.sizes.append(max(Image.open(io.BytesIO(image_jpeg)).size))
        return NOTHING


async def test_the_clue_finder_gets_a_sharper_copy_than_the_scorer():
    seen = []

    class Scorer(FakeScorer):
        async def score(self, image_jpeg, **kw):
            seen.append(max(Image.open(io.BytesIO(image_jpeg)).size))
            return await super().score(image_jpeg, **kw)

    finder = Watching()
    await pipe(finder, scorer=Scorer(0.0)).run(make_jpeg(size=(4000, 3000)), lat=LAT, lon=LON)
    assert finder.sizes == [2048] and seen == [1080]


def test_a_phones_two_picture_jpeg_is_accepted_and_only_the_first_is_kept():
    out = io.BytesIO()
    first, second = Image.new("RGB", (640, 480), (30, 30, 220)), Image.new("RGB", (320, 240), (220, 30, 30))
    first.save(out, "MPO", save_all=True, append_images=[second])
    img = decode_safely(out.getvalue(), max_bytes=10**7, max_pixels=10**7)
    assert img.size == (640, 480) and img.getpixel((5, 5))[2] > 200


# --- the check inside the fix ---------------------------------------------------------------


def fixing(check: CheckPipeline, spotter) -> EditLoop:
    return EditLoop(settings=check.settings, check=check, planner=FakePlanner(), editor=CountingEditor(), spotter=spotter)


async def test_the_before_check_reuses_the_first_look():
    clue = ClueFinding("street_sign", "EXAMPLE ST", SIGN)
    spotter, check = FakeSpotter([clue]), pipe(NOTHING, FakeOsm(set()))
    out = await fixing(check, spotter).run(make_jpeg(seed=1), lat=LAT, lon=LON, compare=True)
    assert "readable_location_text" in out.before.verdict.reasons and out.after.verdict.passed
    assert spotter.calls == 1 and check.attacker.calls == 1  # one look at the original, one at the result


async def test_a_blocked_first_look_makes_the_before_band_unknown():
    check = pipe(NOTHING, FakeOsm(set()))
    out = await fixing(check, FakeSpotter(status=Status.BLOCKED)).run(make_jpeg(seed=2), lat=LAT, lon=LON, compare=True)
    assert out.before.verdict.band is Band.UNKNOWN


async def test_a_failed_before_check_does_not_lose_the_fix():
    class Breaks(CheckPipeline):
        async def run(self, *a, looked=None, **kw):
            if looked is not None:
                raise RuntimeError("before")
            return await super().run(*a, **kw)

    s = Settings(providers="fake")
    check = Breaks(settings=s, attacker=ScriptedAttacker(NOTHING), scorer=FakeScorer(0.0), osm=FakeOsm(set()))
    out = await fixing(check, FakeSpotter([ClueFinding("street_sign", "EXAMPLE ST", SIGN)])).run(
        make_jpeg(seed=3), lat=LAT, lon=LON, compare=True
    )
    assert out.before is None and out.after.verdict.passed


async def test_a_check_that_got_no_answer_is_asked_once_more_instead_of_editing_again():
    clue = ClueFinding("street_sign", "EXAMPLE ST", SIGN)
    # One hiccup: the second answer counts.
    check = pipe(SequenceAttacker([AttackResult(Status.ERROR), NOTHING]), FakeOsm(set()))
    lp = fixing(check, FakeSpotter([clue]))
    out = await lp.run(make_jpeg(seed=4), lat=LAT, lon=LON)
    assert out.after.verdict.passed and out.rounds == 1 and check.attacker.calls == 2
    # Down for good: two tries, no more edits, never a pass.

    class Down(FakeScorer):
        asked = 0

        async def score(self, *a, **k):
            self.asked += 1
            return ScoreResult(status=Status.ERROR)

    check = pipe(NOTHING, FakeOsm(set()), scorer=(down := Down()))
    lp = fixing(check, FakeSpotter([clue]))
    out = await lp.run(make_jpeg(seed=5), lat=LAT, lon=LON)
    assert out.after.verdict.band is Band.UNKNOWN and (down.asked, check.attacker.calls) == (2, 1)
    assert out.rounds == 1 and out.stopped == "check_unanswered" and lp.editor.calls == 1


async def test_what_could_be_read_of_a_bad_first_look_is_still_fixed():
    class Half(FakeSpotter):
        async def spot(self, rgb):
            out = await super().spot(rgb)
            out.status = Status.ERROR
            return out

    check = pipe(NOTHING, FakeOsm(set()))
    out = await fixing(check, Half([ClueFinding("street_sign", "EXAMPLE ST", SIGN)])).run(make_jpeg(seed=6), lat=LAT, lon=LON)
    assert [f.kind for f in out.fixes] == ["street_sign"]


async def test_checks_of_two_people_do_not_wait_for_each_others_photo():
    """Decoding a big photo happens off the event loop, so the server keeps answering."""
    p, ticks = pipe(), 0
    big = make_jpeg(size=(4000, 3000))

    async def tick():
        nonlocal ticks
        while True:
            await asyncio.sleep(0.002)
            ticks += 1

    t = asyncio.create_task(tick())
    await p.run(big, lat=LAT, lon=LON)
    t.cancel()
    assert ticks >= 5
