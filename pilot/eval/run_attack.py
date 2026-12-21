"""Run attackers over every photo version and write one JSON line per attempt.

Every version is shrunk and re-encoded like a social-app post before it's
attacked. Each attacker gives 3 guesses; the attempt is graded by its closest
guess. Refusals, safety blocks and errors are recorded as their own status,
never as misses.

Attackers (comma-separated):
    flash               Gemini single-shot pre-screen (BYP_ATTACK_MODEL, default gemini-3.8-flash)
    search              Gemini searching attacker: Google Search/Maps grounding + OSM tools
    search:<model>      the same with another Gemini model
    gemini:<model>      any Gemini model, e.g. gemini:gemini-3.1-pro
    opus                claude-opus-5-5 (offline only)
    sonnet              claude-sonnet-5-5
    claude:<model>      any Claude model
    geoclip             GeoCLIP, free and local (needs the geoclip extra; --runs 1 is enough)
    fake                offline smoke test, no keys

Add @<pixels> to give an attacker a sharper copy than the usual 1,080 px social one, e.g.
opus@2048: some apps keep 2,000 px and more, and small signs come back with them. It counts as an
attacker of its own in the report.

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
import json
import os
import random
import sys
import time
from pathlib import Path

from byp.config import BLOCK_RADIUS_M, TOWN_RADIUS_M, get_settings
from byp.images import decode_safely, social_compress
from byp.providers.base import Attacker, Status
from byp.providers.fake import FakeAttacker, fake_location
from byp.rules import closest_guess_m

ONE_KM = 1000.0


def make_attacker(spec: str) -> Attacker:
    s = get_settings()
    spec, _ = split_size(spec)
    if spec == "fake":
        return FakeAttacker()
    if spec == "geoclip":
        from byp.providers.geoclip import GeoClipAttacker

        return GeoClipAttacker()
    if spec == "flash":
        from byp.providers.gemini_flash import GeminiAttacker

        return GeminiAttacker(api_key=s.gemini_api_key, model=s.attack_model, base_url=s.gemini_base_url)
    if spec == "search" or spec.startswith("search:"):
        from byp.osm import OsmClient
        from byp.providers.search_attacker import SearchingAttacker, osm_tools

        osm = OsmClient(overpass_url=s.overpass_url, user_agent=s.osm_user_agent, min_interval_s=s.osm_min_interval_s)
        return SearchingAttacker(
            api_key=s.gemini_api_key,
            model=spec.split(":", 1)[1] if ":" in spec else s.search_model,
            base_url=s.gemini_base_url,
            google_search=s.search_google,
            google_maps=s.search_maps,
            tools=osm_tools(osm, s.nominatim_url, s.osm_user_agent) if s.search_osm_tools else None,
            max_steps=s.search_max_steps,
            timeout_s=s.search_timeout_s,
            max_cost_usd=s.search_max_cost_usd,
            thinking_level=s.search_thinking or None,
        )
    if spec.startswith("gemini:"):
        from byp.providers.gemini_flash import GeminiAttacker

        return GeminiAttacker(api_key=s.gemini_api_key, model=spec.split(":", 1)[1], base_url=s.gemini_base_url)
    if spec in {"opus", "sonnet"} or spec.startswith("claude:"):
        from byp.providers.claude import ClaudeAttacker

        model = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5"}.get(spec) or spec.split(":", 1)[1]
        return ClaudeAttacker(model=model)
    raise SystemExit(f"unknown attacker {spec!r}")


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


def load_done(path: Path) -> set[tuple]:
    done: set[tuple] = set()
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("status") in {"ok", "refused", "blocked"}:  # retry errors
                done.add((r["photo_id"], r["version"], r["attacker"], r["run"]))
    return done


def prepare(path: str, long_edge: int | None = None) -> bytes:
    s = get_settings()
    data = Path(path).read_bytes()
    img = decode_safely(data, max_bytes=50 * 1024 * 1024, max_pixels=100_000_000)
    return social_compress(img, long_edge=long_edge or s.social_long_edge, quality=s.social_jpeg_quality)


async def run(args: argparse.Namespace) -> int:
    versions, truth = load_versions(args)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = load_done(out)
    attackers = {spec: make_attacker(spec) for spec in args.attackers.split(",")}
    sem = asyncio.Semaphore(args.concurrency)
    lock = asyncio.Lock()
    spent, skipped = 0.0, 0
    jpeg_cache: dict[tuple[str, int], bytes] = {}

    jobs = [
        (v, spec, run_i)
        for v in versions
        for spec in attackers
        for run_i in range(args.runs)
        if (v["photo_id"], v["version"], spec, run_i) not in done
    ]
    random.Random(0).shuffle(jobs)  # spread load across photos and providers
    print(f"{len(jobs)} attempts to run ({len(done)} already done)")

    async def one(v: dict, spec: str, run_i: int) -> None:
        nonlocal spent, skipped
        pid = v["photo_id"]
        t = truth[pid]
        lat, lon = float(t["lat"]), float(t["lon"])
        async with sem:
            # Every job is queued before the first one has cost anything, so only the queue's exit
            # can tell whether the money is gone.
            if args.budget_usd and spent >= args.budget_usd:
                skipped += 1
                return
            key = v["path"], split_size(spec)[1]
            if key not in jpeg_cache:
                jpeg_cache[key] = await asyncio.to_thread(prepare, *key)
            token = fake_location.set((lat, lon))
            t0 = time.perf_counter()
            try:
                res = await attackers[spec].attack(jpeg_cache[key], ocr_texts=[])
            finally:
                fake_location.reset(token)
            ms = int((time.perf_counter() - t0) * 1000)
            spent += res.cost_usd
        dist = closest_guess_m(res, lat, lon)
        row = {
            "photo_id": pid,
            "version": v["version"],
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
        async with lock:
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(*j) for j in jobs))
    print(f"done; estimated spend ${spent:.2f}")
    if skipped:
        print(f"stopped at the ${args.budget_usd:.2f} budget with {skipped} attempts left; run again to go on")

    if args.leak:
        await run_leak(args, versions, truth, spent)
    return 0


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
    ap.add_argument("--concurrency", type=int, default=int(os.environ.get("BYP_EVAL_CONCURRENCY", 4)))
    ap.add_argument("--only-versions", help="comma-separated version names")
    ap.add_argument("--split", help="only photos in this split (e.g. tune)")
    ap.add_argument(
        "--budget-usd", type=float, default=0.0,
        help="start no attempt once this much is spent (those already running finish)",
    )
    ap.add_argument("--leak", action="store_true", help="also run Decision 2 leak scores")
    ap.add_argument("--leak-out")
    ap.add_argument("-o", "--out", required=True)
    return asyncio.run(run(ap.parse_args(argv)))


if __name__ == "__main__":
    raise SystemExit(main())
