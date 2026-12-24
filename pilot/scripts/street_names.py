"""Pick street names for our made-up signs that say little about the place, and measure how much they say.

    python scripts/street_names.py           # how much the names in the code say, as a table
    python scripts/street_names.py --pick    # pick the American ones again and write byp/fix/street_names.py

A sign only ever gets a name that no street within 25 miles has. Our code is public, so whoever knows it can turn that
round: "this home is not near an Otter St". One name says little if hardly any home is near one, and a lot if every
second home is. So this plays the attacker: it draws 600 homes the way Americans live, from the towns on the open map,
and asks the same map which names are free around each. Half of the homes pick the names, the other half try them.

Free, no key, no account. The first run fetches about 1 GB of the open map, which it keeps in a folder, and takes ten
minutes or so. More in docs/made-up-names.md.
"""

from __future__ import annotations

import argparse
import asyncio
import struct
import sys
import tempfile
import textwrap
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from byp.fix.edit_loop import DECOYS  # noqa: E402
from byp.fix.standins import US_STREETS, free_street_names  # noqa: E402
from byp.names import street  # noqa: E402
from byp.open_map import OpenMap  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "byp" / "fix" / "street_names.py"
HOMES, SEED, DRAWS = 600, 2026, 25
SEEN = (1, 2, 5, 10)  # names one attacker gets to see
US = (-172.0, 18.5, -66.9, 71.5)
UNTIL_NOW = "the names until Dec 24"

# Missing near at least 90 of 100 homes, so that it says little. Near at least 2 or 3 of 100, so that it is a street in
# many towns: one that only a single town has would point there.
SELDOM, SOMEWHERE = 0.90, 0.975
# More of the endings that American signs mostly have.
MOST = {"St": 40, "Ave": 40, "Rd": 40, "Dr": 40, "Ln": 40, "Ct": 30, "Way": 25, "Pl": 25, "Cir": 20, "Ter": 20}
LONGEST = 8  # letters in a word: the image model garbles long names on small signs

# What most towns have. These, with all ten endings, were the names until Dec 24.
ORDINARY = (
    "Oak Maple Pine Cedar Elm Walnut Willow Birch Spruce Chestnut Hickory Magnolia Cherry Laurel Dogwood Poplar "
    "Sycamore Aspen Locust Holly Juniper Linden Beech Hazel Ivy Rose Lilac "
    "Washington Lincoln Jefferson Madison Jackson Franklin Adams Monroe Harrison Grant Cleveland Wilson Taylor "
    "Clinton Marshall Warren Davis Clark Hamilton "
    "Lake Hill Ridge Valley Meadow Forest Spring River Brook Prospect Highland Sunset Sunrise Summit Woodland "
    "Garden Orchard Grove Hillside Riverside Fairview Lakeview Pleasant Green "
    "Park Church Center Mill School College Liberty Union Market Water Cottage Railroad Division Central"
).split()
# Just as ordinary, but fewer towns have them: plants, birds, first names and family names.
RARER = (
    "Alder Ash Clover Elder Fern Fir Hawthorn Heather Hemlock Larch Mulberry Myrtle Olive Orchid Plum Poppy Primrose "
    "Rowan Sage Sumac Tulip Violet Acorn Apple Berry Pear Peach Quince Thistle Daisy Iris Lily Marigold Aster Tansy "
    "Yarrow Bracken Heath Cliff Creek Dale Glen Hollow Pond Shore Stone Stream Bluff Pebble Timber Granite Linwood "
    "Edgewood Elmwood Glenwood Hilltop Lakeside Woodlawn Woodside Oakwood Pinewood Wildwood Rosewood "
    "Heron Wren Finch Robin Falcon Swan Lark Quail Crane Raven Dove Cardinal Bluebird Otter Badger Beaver Fox "
    "Fawn Plover Osprey Kestrel Grouse Thrush Starling Mallard Teal Curlew Oriole Tanager Pheasant "
    "Agnes Albert Alfred Alice Amos Anna Arthur Bertha Caleb Carl Carol Charles Clara Daniel David Edgar Edith Edward "
    "Edwin Eleanor Ella Elsie Emma Ernest Esther Ethel Eugene Eva Flora Francis Frank Fred George Grace Harold Helen "
    "Henry Herbert Hugh Irene James Jane Jesse John Joseph Julia Karl Laura Leon Louis Louise Lucy Luke Mabel Margaret "
    "Marie Marion Martha Mary Nancy Nathan Nora Oliver Oscar Otis Otto Paul Peter Philip Rachel Ralph Robert Roger Roy "
    "Abel Abner Ada Asa Cora Cyrus Della Effie Elijah Elmer Enoch Ezra Felix Gideon Goldie Hattie Hiram Homer Horace "
    "Isaac Jasper Joel Jonah Jonas Josiah Levi Linus Lottie Micah Miles Minnie Moses Nellie Nettie Noah Opal Pearl "
    "Ruby Selma Seth Thelma Ursula Vera Verna Viola Zelda "
    "Rufus Ruth Samuel Sarah Silas Simon Stella Theodore Thomas Victor Vincent Walter William Wilma "
    "Abbott Allen Ames Archer Atwood Avery Bacon Baker Barnes Bartlett Baxter Beckett Bennett Bishop Boyd Bradley Brewer "
    "Briggs Brooks Bryant Burke Burton Butler Byron Calvin Carson Carter Carver Cary Chandler Chapin Chase Clay Colby "
    "Cole Collins Colton Cooper Corbin Craig Crosby Curtis Cutler Dalton Dana Dean Dexter Dixon Douglas Doyle Drake "
    "Dudley Duncan Dwight Eaton Edwards Elliott Ellis Emerson Emery Erwin Evans Everett Farrell Fenton Ferris Fisher "
    "Fletcher Floyd Forbes Foster Fuller Gardner Gibson Gifford Gilbert Giles Goddard Gordon Graham Griffin Hadley Hale "
    "Hammond Hancock Harlan Harris Harvey Haskell Hawley Hayes Hobart Hobbs Hollis Holmes Hooper Horton Howard Howell "
    "Hoyt Hubbard Hunter Ingram Irving Jarvis Kendall Kent Kenyon Kimball Knox Lambert Landon Lathrop Lawrence Lawson "
    "Leland Leonard Lester Lewis Lloyd Lowell Lyman Martin Mason Mather Maxwell Mead Merrill Miller Mitchell Moody "
    "Morgan Morris Morse Murray Nash Neal Nelson Newton Nichols Noble Norton Osborne Owen Packard Paine Palmer "
    "Parker Parsons Pearson Percy Perkins Perry Phelps Phillips Pierce Pierson Porter Potter Powell Pratt Prentiss "
    "Prescott Preston Proctor Purdy Putnam Ramsey Randall Raymond Reed Reese Rice Riley Ripley Rogers Rowe Russell "
    "Sawyer Scott Seward Seymour Shaw Shelton Sheridan Sherman Sibley Simpson Slater Spencer Stanton Sterling Stevens "
    "Stewart Stiles Stratton Sumner Swift Talbot Tanner Tate Thayer Thompson Tilden Truman Trumbull Turner Tuttle Tyler "
    "Tyson Upton Vance Vaughn Vernon Wade Waite Walker Wallace Walton Ward Warner Watson Weaver Webster Welch Wells "
    "Wendell Wesley Weston Wheeler Whipple Whiting Whitney Wilbur Wilder Wiley Willard Wilmot Winslow Winthrop Wolcott "
    "Woodward Wright Wyatt Wyman"
).split()


def with_all_endings(words: list[str]) -> list[str]:
    return [f"{w} {e}" for w in dict.fromkeys(words) for e in MOST if (w, e) != ("Park", "Way")]


async def draw_homes(osm: OpenMap) -> list[tuple[float, float]]:
    """Towns on the open map, a big one more often: as likely as somebody living there."""
    tables = await osm._read("division", US, ("subtype", "country", "population", "geometry"))
    rows = [r for t in tables for r in t.to_pylist()]
    towns = [r for r in rows if r["country"] == "US" and r["subtype"] == "locality" and r["population"]]
    towns.sort(key=lambda r: (-r["population"], r["geometry"]))
    people = np.array([r["population"] for r in towns], float)
    picked = np.random.default_rng(SEED).choice(len(towns), HOMES, p=people / people.sum())
    at = [struct.unpack_from("<dd", r["geometry"], 5) for r in towns]
    return [(at[i][1], at[i][0]) for i in picked]


async def look_up(osm: OpenMap, names: list[str], homes: list[tuple[float, float]]) -> np.ndarray:
    """One row a home, one column a name: True where no street within 25 miles has it."""
    rows, at_once = {}, asyncio.Semaphore(4)

    async def one(home: tuple[float, float]) -> None:
        async with at_once:
            free = await free_street_names(osm, names, *home)
        if free is None:
            raise SystemExit("The open map didn't answer. Run this again: it goes on where it stopped.")
        free = set(free)
        rows[home] = np.array([n in free for n in names])
        if len(rows) % 50 == 0:
            print(f"{len(rows)} of {len(set(homes))} places looked up", file=sys.stderr)

    await asyncio.gather(*(one(h) for h in set(homes)))
    return np.array([rows[h] for h in homes])


def told(free: np.ndarray, seen: int) -> float:
    """How many bits ``seen`` names tell somebody who knows the list and the map. One bit rules out half of the homes."""
    rng, homes, size = np.random.default_rng(1), len(free), free.sum(axis=1).astype(float)
    if size.min() < seen:
        return float("nan")  # some home has no names left
    # The names are picked evenly from the free ones, so a home with fewer free ones is likelier for the same names.
    ways = sum(np.log(size - i) for i in range(seen))
    bits = []
    for home in range(homes):
        names = np.flatnonzero(free[home])
        for _ in range(DRAWS):
            fits = free[:, rng.choice(names, seen, replace=False)].all(axis=1)
            likely = np.exp(-ways[fits] + ways[fits].min())
            likely /= likely.sum()
            bits.append(np.log2(homes) + float(likely @ np.log2(likely)))
    return float(np.mean(bits))


def pick(names: list[str], free: np.ndarray) -> dict[str, list[str]]:
    """The words for each ending, those first that the fewest homes have."""
    missing = dict(zip(names, free.mean(axis=0)))
    out = {}
    for ending, most in MOST.items():
        fit = {}
        for name in names:
            word, last = name.split()
            readable = len(word) <= LONGEST and street(name).kind and street(name).core == word.lower()
            if last == ending and readable and SELDOM <= missing[name] <= SOMEWHERE:
                fit[word] = missing[name]
        out[ending] = sorted(sorted(fit, key=lambda w: -fit[w])[:most])
    return out


def write(picked: dict[str, list[str]]) -> None:
    lines = [
        '"""American street names for made-up signs. ``scripts/street_names.py --pick`` writes this: no edits by hand.',
        "",
        "Each is a real street in many towns, and yet at least 90 of 100 American homes have none within 25 miles.",
        "So a sign that carries one says next to nothing about where the photo was taken (docs/made-up-names.md).",
        '"""',
        "",
        "_WORDS = {",
    ]
    for ending, words in picked.items():
        lines.append(f'    "{ending}": (')
        rows = textwrap.wrap(" ".join(words), 106)
        lines += [f'        "{row}{" " if i < len(rows) - 1 else ""}"' for i, row in enumerate(rows)]
        lines.append("    ),")
    lines.append("}")
    lines.append('US_STREETS = tuple(f"{word} {ending}" for ending, words in _WORDS.items() for word in words.split())')
    OUT.write_text("\n".join(lines) + "\n")


def table(lists: dict[str, list[str]], names: list[str], free: np.ndarray) -> None:
    column = {n: i for i, n in enumerate(names)}
    print(f"{'':32}  names  fewest free  bits told by {', '.join(map(str, SEEN))} names (homes left, of {len(free)})")
    telling = []
    for name, some in lists.items():
        here = free[:, [column[n] for n in some]]
        bits = [told(here, k) for k in SEEN]
        cells = "  ".join(f"{b:4.2f} ({len(free) / 2**b:3.0f})" for b in bits)
        print(f"{name:32}  {len(some):5}  {here.sum(axis=1).min():11}  {cells}")
        if name != UNTIL_NOW:
            telling += [f"{n} ({share:.0%})" for n, share in zip(some, 1 - here.mean(axis=0)) if share > 0.15]
    print("near more than 15 of 100 homes, so better not used:", ", ".join(telling) or "none")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pick", action="store_true", help="pick the American names again and write them")
    parser.add_argument("--folder", type=Path, default=Path(tempfile.gettempdir()) / "byp-open-map")
    args = parser.parse_args()

    osm = OpenMap(folder=args.folder, answer_s=300)
    lists = {UNTIL_NOW: with_all_endings(ORDINARY), "American signs": list(US_STREETS)}
    lists |= {f"look-alike {d.key}": list(d.names) for d in DECOYS if d.names}
    choice = with_all_endings(ORDINARY + RARER)
    names = list(dict.fromkeys([*choice, *(n for some in lists.values() for n in some)]))
    homes = await draw_homes(osm)
    free = await look_up(osm, names, homes)
    if args.pick:
        picked = pick(choice, free[: HOMES // 2, : len(choice)])
        write(picked)
        lists["American signs"] = [f"{w} {e}" for e, words in picked.items() for w in words]
        print(f"{len(lists['American signs'])} names written to {OUT}")
    table(lists, names, free[HOMES // 2 :])


if __name__ == "__main__":
    asyncio.run(main())
