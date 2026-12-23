"""Stand-ins that point nowhere, also when a clue turns up late, a plate was only read in part or the map is down."""

import random

import pytest

from byp.config import Settings
from byp.fix.cast import Cast
from byp.fix.edit_loop import EditLoop
from byp.fix.standins import EVERY_TOWN, lettering_leaks, plate_for
from byp.images import Box
from byp.pipeline import CheckPipeline
from byp.providers.base import AttackResult, ClueFinding, Status
from byp.providers.fake import FakeOsm, FakeScorer
from byp.providers.planner import FakePlanner
from byp.providers.spotter import FakeSpotter

from .conftest import make_jpeg
from .test_edit_loop import CountingEditor, SequenceAttacker

LAT, LON = 10.0001, -140.3102
CORNER, LABEL = Box(0.1, 0.1, 0.3, 0.14), Box(0.6, 0.6, 0.8, 0.66)


async def test_an_address_found_after_a_sign_got_its_name_gets_no_number():
    # "4821 Oak St" is somebody's address in some town, whichever of the two was found first.
    c = Cast(None, None, None, random.Random(0))
    c.see([ClueFinding("street_sign", "EXAMPLE ST", CORNER)])
    assert (await c.write("street_sign", CORNER))[0].title() in EVERY_TOWN
    c.see([ClueFinding("map_or_address_text", "350 EXAMPLE ST", LABEL)])
    text, also = await c.write("map_or_address_text", LABEL)
    assert text and not any(ch.isdigit() for ch in text + also)


class Counted(random.Random):
    """Gives up on a search that would never end."""

    draws = 0

    def choice(self, seq):
        self.draws += 1
        assert self.draws < 50_000, "no plate found"
        return super().choice(seq)


@pytest.mark.parametrize("read", ["CA", "CA 12", "7CA"])
def test_a_plate_read_as_the_letters_every_plate_there_has_still_gets_a_stand_in(read):
    # Plates around Cape Town all begin with CA. One from elsewhere, read only as far as "CA 12", shares that
    # with each of them.
    made = plate_for("za", read, Counted(0))
    assert not lettering_leaks("license_plate", made, read)


class Map(FakeOsm):
    """Says ``found`` about any name it is asked for. None: it can't be reached."""

    def __init__(self, found):
        super().__init__(set())
        self.found = found

    async def confirm_clue(self, *a, **k):
        return self.found


class Reads:
    """Reads our own text back as it was lettered, and ``made_up`` where the image model chose the words."""

    name = "reads"

    def __init__(self, made_up):
        self.made_up = made_up

    async def read(self, rgb, boxes, expected=()):
        return Status.OK, [f"{t} {a}".strip() or self.made_up for t, a in expected], 0.0


@pytest.mark.parametrize(("found", "ours"), [(False, False), (True, True), (None, True)], ids=["absent", "near", "map down"])
async def test_wording_the_image_model_made_up_stays_only_if_the_map_says_no_such_place_is_near(found, ours):
    s = Settings(providers="fake")
    check = CheckPipeline(
        settings=s, attacker=SequenceAttacker([AttackResult(Status.OK)]), scorer=FakeScorer(0.0), osm=Map(found)
    )
    ed = CountingEditor()
    lp = EditLoop(
        settings=s,
        check=check,
        planner=FakePlanner(),
        editor=ed,
        spotter=FakeSpotter([ClueFinding("yard_sign", "WRENFIELD ROWERS", LABEL)]),
        reader=Reads("OAKDALE GARDENERS"),
        rng=random.Random(3),
    )
    await lp.run(make_jpeg(seed=1), lat=LAT, lon=LON)
    # Lettered once in the model's own words and, unless the map vouches for them, once more in everyday ones of ours.
    assert [w.generic for w in ed.letters] == ([True, False] if ours else [True])
