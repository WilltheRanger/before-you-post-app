"""What only our own reader saw, and half trusts, when the map can't be asked about it.

A number can be a house or a shirt, and in a check alone the map says which. A map that gave no answer has not
said "a shirt".
"""

import pytest

from byp.config import Settings
from byp.fix.regions import Region
from byp.geo import Band
from byp.images import Box
from byp.pipeline import MAX_NAMES, CheckPipeline, Probes
from byp.providers.base import AttackResult, Status
from byp.providers.fake import FakeScorer

from .test_edit_loop import LAT, LON, SequenceAttacker
from .test_fix import busy_photo
from .test_own_reader import DOOR, NUMBER, Reads
from .test_pipeline import CountingMap

SHOP = Region("business_name", DOOR, "OLMEDO BAKERY")
PLATE = Region("license_plate", Box(0.5, 0.5, 0.8, 0.56), "KXR 4821")


def check(osm, *read) -> CheckPipeline:
    return CheckPipeline(
        settings=Settings(providers="fake"), attacker=SequenceAttacker([AttackResult(Status.OK)]),
        scorer=FakeScorer(0.0), osm=osm, finders=[Reads(*read)],
    )  # fmt: skip


@pytest.mark.parametrize(
    ("read", "reason", "band"),
    [(NUMBER, "readable_location_text", Band.BLOCK), (SHOP, "name_lookup_unknown", Band.UNKNOWN)],
)
async def test_a_number_or_name_the_map_could_not_be_asked_about_is_never_a_pass(read, reason, band):
    photo = busy_photo([DOOR])
    out = await check(CountingMap(set(), down=99), read).run(photo, lat=LAT, lon=LON)
    assert not out.verdict.passed and (out.verdict.band, out.verdict.reasons) == (band, [reason])
    assert [(c.kind, c.box, c.confirmed) for c in out.verdict.clues] == [(read.kind, DOOR, None)]
    # Asked, and nothing nearby is called that: a shirt.
    out = await check(CountingMap(set()), read).run(photo, lat=LAT, lon=LON)
    assert out.verdict.passed and out.verdict.clues == []


async def test_it_is_asked_about_again_in_the_next_round_and_then_the_answer_counts():
    osm, probes, photo = CountingMap(set(), down=1), Probes(), busy_photo([DOOR])
    p = check(osm, NUMBER)
    assert not (await p.run(photo, lat=LAT, lon=LON, probes=probes)).verdict.passed
    assert (await p.run(photo, lat=LAT, lon=LON, probes=probes)).verdict.passed
    assert len(osm.asked) == 2


async def test_a_number_past_what_one_photo_may_look_up_is_not_called_a_shirt():
    probes = Probes(names={("street_sign", f"made up {i}"): False for i in range(MAX_NAMES)})
    osm = CountingMap(set())
    out = await check(osm, NUMBER).run(busy_photo([DOOR]), lat=LAT, lon=LON, probes=probes)
    assert osm.asked == [] and not out.verdict.passed and [c.kind for c in out.verdict.clues] == ["house_number"]


async def test_without_a_place_to_ask_about_it_is_still_left_out():
    out = await check(CountingMap(set(), down=99), NUMBER, SHOP).run(busy_photo([DOOR]), lat=None, lon=None)
    assert out.verdict.clues == [] and out.read == [] and out.verdict.reasons == ["no_location"]


@pytest.mark.parametrize("before", [0, MAX_NAMES])
async def test_no_map_knows_a_plate_so_no_answer_about_one_changes_nothing(before):
    probes = Probes(names={("street_sign", f"made up {i}"): False for i in range(before)})
    osm = CountingMap(set(), down=99)
    out = await check(osm, PLATE).run(busy_photo([PLATE.box]), lat=LAT, lon=LON, probes=probes)
    assert osm.asked == ([] if before else [[("license_plate", "KXR 4821")]])
    assert out.verdict.passed and out.verdict.clues == []
