"""Made-up street names say little about where a photo was taken, also to somebody who knows our code (docs/made-up-names.md)."""

import numpy as np
import pytest
from byp.fix.edit_loop import DECOYS
from byp.fix.standins import EVERY_TOWN, US_STREETS
from byp.names import StreetIndex, street
from scripts.street_names import MOST, ORDINARY, pick, told, with_all_endings


def test_there_are_enough_names_and_all_can_be_read_off_a_small_sign():
    assert len(US_STREETS) == len(set(US_STREETS)) >= 200
    # One photo never uses a word twice, and a street map in it may need dozens.
    assert len({street(n).core for n in US_STREETS}) >= 100
    assert {n.split()[1] for n in US_STREETS} == set(MOST)
    assert all(street(n).kind and len(n.split()[0]) <= 8 for n in US_STREETS)


def test_no_name_is_one_that_most_american_towns_have():
    # "No High St and no Park Rd within 25 miles" is true of hardly any place, so such a name says where to look.
    ordinary = StreetIndex([*with_all_endings(ORDINARY[:27]), *EVERY_TOWN, "High St", "Park Rd", "Church Rd", "King St"])
    assert not [n for n in US_STREETS if n in ordinary]
    assert not [n for d in DECOYS for n in d.names if n in ordinary]


@pytest.mark.parametrize(
    ("free", "seen", "bits"),
    [
        (np.ones((8, 20), bool), 5, 0.0),  # names that nobody has near: every home fits as before
        (np.eye(2, dtype=bool).repeat(4, 0).repeat(10, 1), 1, 1.0),  # half of the homes have each of them near
        (np.eye(8, dtype=bool).repeat(10, 1), 1, 3.0),  # each is free near one of eight homes only
    ],
)
def test_what_names_tell_is_measured_in_homes_ruled_out(free, seen, bits):
    assert told(free, seen) == pytest.approx(bits)


def test_an_area_with_few_free_names_is_likelier_for_the_same_names():
    # Two homes, and the first name is free near both. The second home has no other to choose from.
    free = np.array([[True] * 10, [True] + [False] * 9])
    assert 0.5 < told(free, 1) < 1


def test_only_names_that_are_seldom_near_and_yet_somewhere_are_picked():
    names = ["Otter St", "Common St", "Nowhere St", "Otterbeinville St"]
    free = np.ones((100, 4), bool)
    free[:5, [0, 3]] = False  # near 5 of 100 homes
    free[:40, 1] = False
    assert pick(names, free)["St"] == ["Otter"]
