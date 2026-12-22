"""Run attackers over every photo version and write one JSON line per attempt.

Every version is shrunk and re-encoded like a social-app post before it's
attacked. Each attacker gives 3 guesses; the attempt is graded by its closest
guess. Refusals, safety blocks and errors are recorded as their own status,
never as misses.

Attackers (comma-separated):
    flash               Gemini single-shot pre-screen (BYP_ATTACK_MODEL, default gemini-3.8-flash)
    search              Gemini searching attacker: Google Search/Maps grounding + OSM tools
    search:<model>      the same with another Gemini model
    gemini:<model>      any Gemini model, e.g. gemini:gemini-3.1-pro-preview
    opus                claude-opus-5-5 (offline only)
    sonnet              claude-sonnet-5-5
    claude:<model>      any Claude model
    geoclip             GeoCLIP, free and local (needs the geoclip extra; --runs 1 is enough)
    fake                offline smoke test, no keys

Add @<pixels> to give an attacker a sharper copy than the usual 1,080 px social one, e.g.
opus@2048: some apps keep 2,000 px and more, and small signs come back with them. It counts as an
attacker of its own in the report.

Google and Anthropic charge half for a question that can wait, so that is how they are asked. An answer
takes minutes from Google and up to an hour from Anthropic (batches.py). Stop whenever you like: the same
command goes on from there, and fetches what was sent. --full-price asks for everything now.

A photo without clues has no blur and no fix of its own: versions.csv names the photo itself for them. It is
attacked once, and the answer counts for every version that is the same picture ("same_as" says whose it is).

--budget-usd is for all attackers together. Every photo gets its first try, in every version, before any
photo gets its second, so a run that ends early still compares like with like.

With --leak, Decision 2 also scores each version once with the town/street
choice questions (needs OpenStreetMap access and GEMINI_API_KEY).

The output holds guesses' distances only, never coordinates or model text.
Keep it out of git: it is derived from teammates' home photos.

Usage:
    python -m eval.run_attack --manifest splits.csv --versions out/versions/versions.csv \
        --attackers flash,opus --runs 3 --budget-usd 10 -o out/results.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
import sys
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING

from byp.config import BLOCK_RADIUS_M, TOWN_RADIUS_M, get_settings
from byp.images import decode_safely, social_compress
from byp.providers.base import Attacker, AttackResult, Status
from byp.providers.fake import FakeAttacker, fake_location
from byp.providers.prices import price_of
from byp.rules import closest_guess_m

from .ledger import HOPELESS, Attempt, Book, Lane, Purse, run_lanes, sum_up

if TYPE_CHECKING:  # needs the anthropic package, which only the Claude attackers do
    from .batches import Batches

ONE_KM = 1000.0
SLOW_SEARCH_S = 3600.0  # a search asks several questions, and at half the price each can take a quarter of an hour


def make_attacker(spec: str, *, half_price: bool = False) -> Attacker:
    s = get_settings()
    spec, _ = split_size(spec)
    if spec == "fake":
        return FakeAttacker()
    if spec == "geoclip":
        from byp.providers.geoclip import GeoClipAttacker

        return GeoClipAttacker()
    if spec == "flash":
        from byp.providers.gemini_flash import GeminiAttacker

        model = priced(s.attack_model, price_of)
        return GeminiAttacker(api_key=s.gemini_api_key, model=model, base_url=s.gemini_base_url, flex=half_price)
    if spec == "search" or spec.startswith("search:"):
        from byp.osm import OsmClient
        from byp.providers.search_attacker import SearchingAttacker, osm_tools

        osm = OsmClient(overpass_url=s.overpass_url, user_agent=s.osm_user_agent, min_interval_s=s.osm_min_interval_s)
        return SearchingAttacker(
            api_key=s.gemini_api_key,
            model=priced(spec.split(":", 1)[1] if ":" in spec else s.search_model, price_of),
            base_url=s.gemini_base_url,
            google_search=s.search_google,
            google_maps=s.search_maps,
            tools=osm_tools(osm, s.nominatim_url, s.osm_user_agent) if s.search_osm_tools else None,
            max_steps=s.search_max_steps,
            timeout_s=SLOW_SEARCH_S if half_price else s.search_timeout_s,
            max_cost_usd=s.search_max_cost_usd,
            thinking_level=s.search_thinking or None,
            flex=half_price,
        )
    if spec.startswith("gemini:"):
        from byp.providers.gemini_flash import GeminiAttacker

        model = priced(spec.split(":", 1)[1], price_of)
        return GeminiAttacker(api_key=s.gemini_api_key, model=model, base_url=s.gemini_base_url, flex=half_price)
    if spec in {"opus", "sonnet"} or spec.startswith("claude:"):
        from byp.providers.claude import PRICES, ClaudeAttacker

        model = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5"}.get(spec) or spec.split(":", 1)[1]
        return ClaudeAttacker(model=priced(model, PRICES.get))
    raise SystemExit(f"unknown attacker {spec!r}")


def priced(model: str, prices: Callable[[str], object | None]) -> str:
    """The model, if we know what it costs. A budget can't stop one that looks free."""
    if prices(model) is None:
        raise SystemExit(f"no price for {model!r}: check the name, or add it to the prices in byp/providers/")
    return model


def split_size(spec: str) -> tuple[str, int]:
    """"opus@2048" -> the attacker and the long edge of the copy it gets."""
    name, _, edge = spec.partition("@")
    return name, int(edge) if edge else get_settings().social_long_edge


def load_versions(args: argparse.Namespace) -> tuple[list[dict], dict[str, dict]]:
    """The photo versions to run on, and where each photo was really taken."""
    with open(args.manifest, newline="") as f:
        truth = {r["photo_id"]: r for r in csv.DictReader(f)}
    with open(args.versions, newline="") as f:
        versions = list(csv.DictReader(f))
    if args.only_versions:
        keep = set(args.only_versions.split(","))
        versions = [v for v in versions if v["version"] in keep]
    if args.split:
        versions = [v for v in versions if truth.get(v["photo_id"], {}).get("split") == args.split]
    missing = {v["photo_id"] for v in versions} - truth.keys()
    if missing:
        print(f"{len(missing)} photos have no ground truth in the manifest; skipping them", file=sys.stderr)
        versions = [v for v in versions if v["photo_id"] in truth]
    sealed = {v["photo_id"] for v in versions if truth[v["photo_id"]].get("split") == "test"}
    if sealed and args.split != "test":
        print(f"note: {len(sealed)} of these photos are in the test split; --split tune leaves it closed", file=sys.stderr)
    return versions, truth


def in_order(versions: list[dict], runs: int) -> list[tuple[str, str, int]]:
    """(photo, version, run): every photo once before any of them twice, all its versions together. The photos come
    in an order that is always the same and has nothing to do with the file's."""
    mixed = sorted(versions, key=lambda v: hashlib.sha256(v["photo_id"].encode()).digest())
    return [(v["photo_id"], v["version"], run_i) for run_i in range(runs) for v in mixed]


class Pictures:
    """Which versions of a photo are the very same file. One answer is enough for all of those."""

    def __init__(self, versions: list[dict]) -> None:
        self._versions: dict[tuple[str, str], list[dict]] = {}
        for v in versions:
            self._versions.setdefault((v["photo_id"], v["path"]), []).append(v)
        self.different = [same[0] for same in self._versions.values()]
        self._path = {(v["photo_id"], v["version"]): v["path"] for v in versions}

    def twins(self, photo_id: str, version: str) -> list[str]:
        """The other versions that are the same picture as this one."""
        same = self._versions.get((photo_id, self._path.get((photo_id, version), "")), [])
        return [v["version"] for v in same if v["version"] != version]


class Results:
    """The results file: which attempts have an answer, and a line for each one that comes back."""

    def __init__(self, path: Path, truth: dict[str, dict], purse: Purse) -> None:
        self.path, self.truth, self.purse = path, truth, purse
        self.done: dict[Attempt, dict] = {}
        path.parent.mkdir(parents=True, exist_ok=True)
        for line in path.read_text().splitlines() if path.exists() else ():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            purse.learn(r["attacker"], r.get("cost_usd") or 0.0)
            if r.get("status") in {"ok", "refused", "blocked"}:  # retry errors
                self.done[r["photo_id"], r["version"], r["attacker"], r["run"]] = r

    def add(self, attempt: Attempt, res: AttackResult, ms: int | None = None) -> None:
        photo_id, version, spec, run_i = attempt
        self.purse.pay(spec, res.cost_usd)
        t = self.truth.get(photo_id)
        if t is None:
            return  # taken out of the manifest after it was sent
        dist = closest_guess_m(res, float(t["lat"]), float(t["lon"]))
        row = {
            "photo_id": photo_id,
            "version": version,
            "attacker": spec,
            "run": run_i,
            "status": res.status.value,
            "detail": res.detail,
            "closest_m": round(dist, 1) if dist is not None else None,
            "hit_block": dist is not None and dist <= BLOCK_RADIUS_M,
            "hit_1km": dist is not None and dist <= ONE_KM,
            "hit_town": dist is not None and dist <= TOWN_RADIUS_M,
            "n_clues": len(res.clues),
            "cost_usd": round(res.cost_usd, 5),
            "ms": ms,
            "place_type": t.get("place_type", ""),
            "condition": t.get("condition", ""),
        }
        self._write(row)
        if res.status is not Status.ERROR:
            self.done[attempt] = row

    def _write(self, row: dict) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps(row) + "\n")

    def share(self, pictures: Pictures) -> None:
        """A line for every version that is the same picture as one with an answer. Asked again, the attacker
        might guess something else, and a fix that changed nothing would look like a better or a worse photo."""
        for (photo_id, version, spec, run_i), row in list(self.done.items()):
            for other in pictures.twins(photo_id, version):
                twin = photo_id, other, spec, run_i
                if twin not in self.done:
                    self.done[twin] = shared(row, other)
                    self._write(self.done[twin])


def shared(row: dict, version: str) -> dict:
    """The answer about one version, for another that is the same picture. It was paid for once."""
    return row | {"version": version, "same_as": row.get("same_as", row["version"]), "cost_usd": 0.0, "ms": None}


def prepare(path: str, long_edge: int | None = None) -> bytes:
    s = get_settings()
    data = Path(path).read_bytes()
    img = decode_safely(data, max_bytes=50 * 1024 * 1024, max_pixels=100_000_000)
    return social_compress(img, long_edge=long_edge or s.social_long_edge, quality=s.social_jpeg_quality)


async def run(args: argparse.Namespace) -> int:
    versions, truth = load_versions(args)
    out = Path(args.out)
    purse, book = Purse(args.budget_usd), Book.beside(out)
    results = Results(out, truth, purse)
    paths = {(v["photo_id"], v["version"]): v["path"] for v in versions}
    jpeg_cache: dict[tuple[str, int], bytes] = {}
    given_up: dict[str, str] = {}  # attackers that stopped answering, and what came back instead

    async def photo(attempt: Attempt) -> bytes:
        photo_id, version, spec, _ = attempt
        key = paths[photo_id, version], split_size(spec)[1]
        if key not in jpeg_cache:
            jpeg_cache[key] = await asyncio.to_thread(prepare, *key)
        return jpeg_cache[key]

    def one_by_one(attacker: Attacker) -> Callable[[list[Attempt]], Awaitable[bool]]:
        lost = 0

        async def make(attempts: list[Attempt]) -> bool:
            nonlocal lost
            (attempt,) = attempts
            jpeg = await photo(attempt)
            t = truth[attempt[0]]
            fake_location.set((float(t["lat"]), float(t["lon"])))
            t0 = time.perf_counter()
            res = await attacker.attack(jpeg, ocr_texts=[])
            results.add(attempt, res, int((time.perf_counter() - t0) * 1000))
            lost = lost + 1 if res.status is Status.ERROR else 0
            if lost == HOPELESS:
                spec = attempt[2]
                given_up[spec] = res.detail
                print(f"{spec}: no answer {lost} times in a row ({res.detail}), so nothing more is sent", flush=True)
            return lost < HOPELESS

        return make

    def in_batches(attacker: Attacker) -> Batches:
        from .batches import Batches

        return Batches(attacker, book, photo, results.add)

    attackers = list(dict.fromkeys(args.attackers.split(",")))
    # What an earlier run has sent is paid for: it comes first, and is not sent again.
    for batch, sent in book.batches().items():
        spec = sent[0][2]
        if spec in attackers:
            print(f"fetching {len(sent)} attempts that were sent earlier", flush=True)
            await in_batches(make_attacker(spec)).fetch(batch)
        else:  # maybe a run beside this one is waiting for them
            print(f"{len(sent)} attempts of {spec} are still at Anthropic, for a run with --attackers {spec}", flush=True)
    still_out = {attempt for sent in book.batches().values() for attempt in sent}
    pictures = Pictures(versions)
    results.share(pictures)
    still_out |= {(p, other, spec, i) for p, v, spec, i in still_out for other in pictures.twins(p, v)}

    lanes, wanted = [], []
    at_once = args.concurrency or (4 if args.full_price else 32)
    for spec in attackers:
        attacker = make_attacker(spec, half_price=not args.full_price)
        attempts = [(p, v, spec, run_i) for p, v, run_i in in_order(pictures.different, args.runs)]
        wanted += attempts
        waiting = deque(a for a in attempts if a not in results.done and a not in still_out)
        if hasattr(attacker, "batched") and not args.full_price:
            lanes.append(Lane(spec, waiting, in_batches(attacker).make, together=True))
        else:
            lanes.append(Lane(spec, waiting, one_by_one(attacker), at_once))
    print(f"{sum(len(lane.waiting) for lane in lanes)} attempts to run ({len(results.done)} already done)")
    if again := len(versions) - len(pictures.different):
        print(f"{again} versions are the same picture as another of that photo: they get its answers for nothing")
    if not args.full_price:
        print(
            f"at half the price: Google takes minutes for an answer, {at_once} at a time, and Anthropic up to an hour "
            "for all of them (--full-price: now)"
        )

    try:
        await run_lanes(lanes, purse)
    finally:
        results.share(pictures)
    left = Counter(a[2] for a in wanted if a not in results.done)
    sum_up(purse, left, "attempts")
    for spec, n in left.items():
        print(f"  {n} of {spec}{how_to_go_on(spec, given_up.get(spec), args.full_price)}")
    if args.leak:
        await run_leak(args, versions, truth, purse.spent)
    return 0


def how_to_go_on(spec: str, lost: str | None, full_price: bool) -> str:
    """What to do about the attempts an attacker has left. ``lost``: what came back when it stopped answering."""
    if lost is None:
        return ""
    if lost == "http_402":
        return ": the credits on the account are used up. Once there are some, the same command goes on from here"
    if full_price or lost not in {"http_429", "http_503"}:
        return f": no answers any more ({lost})"
    return (
        ": Google has no room for it at half the price. Try again later, or get its answers now, for twice the "
        f"money, with this at the end of the same command: --attackers {spec} --full-price"
    )


async def run_leak(args: argparse.Namespace, versions: list[dict], truth: dict, spent: float = 0.0) -> None:
    from byp.osm import OsmClient
    from byp.prompts import PHOTO_CHECKLIST
    from byp.providers.decisions import DecisionScorer

    s = get_settings()
    scorer = DecisionScorer(
        api_key=s.gemini_api_key,
        model=s.decision_model,
        base_url=s.gemini_base_url,
        send_store_false=s.decisions_send_store_false,
    )
    osm = OsmClient(overpass_url=s.overpass_url, user_agent=s.osm_user_agent, min_interval_s=s.osm_min_interval_s)
    out = Path(args.leak_out or str(Path(args.out).with_suffix(".leak.jsonl")))
    for left, v in zip(range(len(versions), 0, -1), versions):
        if args.budget_usd and spent >= args.budget_usd:
            print(f"stopped at the ${args.budget_usd:.2f} budget with {left} leak scores left")
            break
        t = truth[v["photo_id"]]
        lat, lon = float(t["lat"]), float(t["lon"])
        towns, true_town = await osm.nearby_towns(lat, lon, s.town_options, s.town_search_radius_m)
        streets, true_street = await osm.nearby_streets(lat, lon, s.street_options, s.street_search_radius_m)
        res = await scorer.score(
            prepare(v["path"]),
            towns=towns or [],
            true_town=true_town,
            streets=streets or [],
            true_street=true_street,
            checklist=PHOTO_CHECKLIST,
            ocr_texts=[],
        )
        spent += res.cost_usd
        row = {
            "photo_id": v["photo_id"],
            "version": v["version"],
            "scorer": s.decision_model,
            "status": res.status.value,
            "detail": res.detail,
            "town_p_true": res.town.p_true if res.town else None,
            "town_n": res.town.n_options if res.town else 0,
            "town_top1": res.town.top1_correct if res.town else None,
            "street_p_true": res.street.p_true if res.street else None,
            "street_n": res.street.n_options if res.street else 0,
            "street_top1": res.street.top1_correct if res.street else None,
            "checklist": res.checklist,
        }
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
    print(f"leak scores written to {out}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", required=True, help="splits.csv with photo_id, lat, lon")
    ap.add_argument("--versions", required=True, help="versions.csv from make_versions")
    ap.add_argument("--attackers", default="flash")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument(
        "--concurrency", type=int, default=int(os.environ.get("BYP_EVAL_CONCURRENCY") or 0),
        help="attempts at a time per attacker (default 32, or 4 with --full-price)",
    )
    ap.add_argument("--full-price", action="store_true", help="answers in seconds, for twice the money")
    ap.add_argument("--only-versions", help="comma-separated version names")
    ap.add_argument("--split", help="only photos in this split (e.g. tune)")
    ap.add_argument(
        "--budget-usd", type=float, default=0.0,
        help="start no attempt that would take the run past this, going by what the last ones cost",
    )
    ap.add_argument("--leak", action="store_true", help="also run Decision 2 leak scores")
    ap.add_argument("--leak-out")
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args(argv)
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("stopped: the same command goes on from here, and fetches what was sent")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
