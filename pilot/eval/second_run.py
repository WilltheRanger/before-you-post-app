"""The second run of Thursday's test, on Dec 27: more photos, and an AI that may search the web.

It uses Thursday's files (docs/second-run.md has the rules) and never changes one of them. On Dec 23 the money was enough
for 27 of the 65 photos that the AI had placed. This fixes the others, and asks again. Its own files are in out/second.

    web-first GROUP   the web-searching AI on Thursday's own pictures: as it is, blurred, fixed. Costs nothing
    map               ask the map about the photos that are left. Free
    fix               fix them, after one try at a made-up photo. The only step that costs money. It stops before
                      --pictures-usd (the key for the pictures) and before --rest-usd (the other key)
    compare GROUP     a new guess at each of the new pictures, without the web, as on Thursday. Costs nothing
    web GROUP         and one by the AI that may search. Costs nothing
    count             all of it, in totals

GROUP is commons or doxbench. Every step goes on where it stopped. A guess runs on a Claude plan.

Usage:
    python -m eval.second_run web-first commons
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from . import fix_photos, make_versions, run_attack, screen
from .metrics import mcnemar, wilson
from .thursday import EACH, GROUPS, SEALED, files, google_key, made_up, stay_awake

OUT = Path("out/second")
METER, MAP = OUT / "google.sqlite", Path("data/thursday/map.sqlite")
WEB, PLAIN = "opus-web", "opus-plan"
CUT_USD = 0.10  # the stop is that much below each limit


def ours(group: str) -> Path:
    return OUT / group


def chosen(group: str) -> tuple[str, ...]:
    """The photos that the AI placed on Dec 23 and that got no try at a fix then."""
    data, before = files(group)
    out = ours(group)
    return ("--manifest", str(data / "splits.csv"), *SEALED, "--check", str(out / "check.jsonl"), "-o", str(out / "fixed"),
            "--map", str(MAP), "--placed-by", str(before / "screen.jsonl"), "--not-in", str(before / "check.jsonl"),
            "--first", str(EACH), "--then", "strong")  # fmt: skip


def ask_map(args: argparse.Namespace) -> int:
    return max(fix_photos.main([*chosen(group), "--only-map"]) for group in GROUPS)


def fix(args: argparse.Namespace) -> int:
    google_key()
    if not (args.pictures_usd and args.rest_usd):
        print("say with --pictures-usd and --rest-usd what the person who pays has said yes to", file=sys.stderr)
        return 2
    if not os.getenv("BYP_EDIT_API_KEY"):
        print("BYP_EDIT_API_KEY, the key for the pictures, is missing", file=sys.stderr)
        return 2
    if left := ask_map(args):
        return left
    pictures, rest = args.pictures_usd - CUT_USD, args.rest_usd - CUT_USD
    paid = ("--meter", str(METER), "--pictures-usd", str(pictures), "--rest-usd", str(rest),
            "--limit-usd", str(pictures + rest), "--budget-usd", str(pictures + rest), "--concurrency", "3")  # fmt: skip
    # The made-up photo's own files are Thursday's, so this one gets a folder here.
    trial = list(made_up())
    for flag, name in (("--check", "check.jsonl"), ("-o", "fixed")):
        trial[trial.index(flag) + 1] = str(OUT / "trial" / name)
    if fix_photos.main([*trial, *paid]):  # with --max it has been done already, and nothing is asked
        print("The made-up photo got no answer, so no photo of the test was started", file=sys.stderr)
        return 2
    left = 0
    for first in (*range(5, EACH, 5), EACH):  # in turns, so that both groups have some if the money runs out
        for group in GROUPS:
            these = list(chosen(group))
            these[these.index("--first") + 1] = str(first)
            if args.max:
                these[these.index("--then") :] = ["--level", "max", "--any-level"]
            left = fix_photos.main([*these, *paid])
            if left == 2:
                return 2
    return left


def compare(args: argparse.Namespace) -> int:
    data, before = files(args.group)
    out = ours(args.group)
    make_versions.main([str(data / "splits.csv"), *SEALED, "--boxes", str(out / "fixed/boxes.json"),
                        "--extra", f"fix={out / 'fixed'}", "-o", str(out / "versions")])  # fmt: skip
    return run_attack.main(["--manifest", str(data / "splits.csv"), "--versions", str(out / "versions/versions.csv"), *SEALED,
                            "--attackers", args.plain, "--placed-by", str(before / "screen.jsonl"),
                            "-o", str(out / "compare.jsonl")])  # fmt: skip


def search(group: str, versions: Path, out: Path, attacker: str) -> int:
    """Ask the searching AI about all photos that have the three pictures."""
    if not versions.exists():
        print(f"there is no {versions} yet", file=sys.stderr)
        return 2
    with versions.open(newline="") as f:
        rows = list(csv.DictReader(f))
    has = {(r["photo_id"], r["version"]) for r in rows}
    whole = [r for r in rows if r["version"] in screen.TRIO and all((r["photo_id"], v) in has for v in screen.TRIO)]
    out.parent.mkdir(parents=True, exist_ok=True)
    trios = out.with_suffix(".versions.csv")
    with trios.open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(whole)
    print(f"{group}: {len(whole) // 3} photos, three pictures each")
    return run_attack.main(["--manifest", str(files(group)[0] / "splits.csv"), "--versions", str(trios), *SEALED,
                            "--attackers", attacker, "--runs", "1", "-o", str(out)])  # fmt: skip


def web_first(args: argparse.Namespace) -> int:
    return search(args.group, files(args.group)[1] / "versions/versions.csv", ours(args.group) / "web-first.jsonl", args.web)


def web(args: argparse.Namespace) -> int:
    return search(args.group, ours(args.group) / "versions/versions.csv", ours(args.group) / "web.jsonl", args.web)


def trios(*paths: Path, keep: Callable[[dict], bool] = lambda r: True) -> dict[str, dict[str, dict]]:
    """photo -> version -> its answer, for the photos with three answers. ``keep``: all three have to be like that."""
    by: dict[str, dict[str, dict]] = {}
    for path in paths:
        for r in screen.attempts(path) if path.exists() else ():
            if r["status"] == "ok":
                by.setdefault(r["photo_id"], {})[r["version"]] = r
    return {p: v for p, v in by.items() if set(screen.TRIO) <= set(v) and all(keep(r) for r in v.values())}


def table(name: str, photos: dict[str, dict[str, dict]]) -> list[str]:
    lines = [f"\n{name}: {len(photos)} photos"]
    if not photos:
        return lines
    hits = {(v, k): [photos[p][v][k] for p in sorted(photos)] for v in screen.TRIO for k in ("hit_town", "hit_block")}
    for v in screen.TRIO:
        lines.append(f"  {v:<9} within 3 miles {wilson(sum(hits[v, 'hit_town']), len(photos)).fmt()}, "
                     f"within 1,850 ft {wilson(sum(hits[v, 'hit_block']), len(photos)).fmt()}")
    for a, b in (("original", "blur"), ("original", "fix"), ("blur", "fix")):
        m = mcnemar(hits[a, "hit_town"], hits[b, "hit_town"])
        lines.append(f"  {a} or {b}: only the first {m.b}, only the second {m.c}, p = {m.p_exact:.2g}")
    return lines


def count(args: argparse.Namespace) -> int:
    for group in GROUPS:
        _, before = files(group)
        out = ours(group)
        old, new = before / "compare.jsonl", out / "compare.jsonl"
        web_old, web_new = out / "web-first.jsonl", out / "web.jsonl"
        clean = {"keep": lambda r: not r["web"]["saw_source"]}
        print(f"\n== {group} ==")
        checks = {r["photo_id"]: r for r in screen.attempts(out / "check.jsonl")} if (out / "check.jsonl").exists() else {}
        said = [r for r in checks.values() if r["band"] != "unknown"]
        at_max = {r["photo_id"] for r in said if r["level"] == "max"}
        passed = {r["photo_id"] for r in said if r["passed"]}
        print(f"tried to fix {len(checks)}, got {len(said)}, and {len(passed)} passed our check. "
              f"${sum(r['cost_usd'] for r in checks.values()):.2f}")
        for name, some in (
            ("Dec 23, no web", trios(old)), ("Dec 27, the new photos, no web", trios(new)),
            ("Dec 27, Dec 23's pictures, with the web", trios(web_old)),
            ("Dec 27, the new photos, with the web", trios(web_new)),
            ("Of the new photos, no web: fixed at Normal or Strong", {p: v for p, v in trios(new).items() if p not in at_max}),
            ("Of the new photos, no web: fixed at Max", {p: v for p, v in trios(new).items() if p in at_max}),
            ("With the web, only where no page with our photos came up", trios(web_old, web_new, **clean)),
        ):  # fmt: skip
            print("\n".join(table(name, some)))
        for name, path in (("no web", new), ("with the web", web_new)):
            found = [r["hit_town"] for p, v in trios(path).items() if p in passed for r in [v["fix"]]]
            print(f"  passed our check and placed all the same, {name}: {sum(found)} of {len(found)}")
        rows = [r for f in (web_old, web_new) if f.exists() for r in screen.attempts(f)]
        looked = [r["web"] for r in rows if r.get("web")]
        if looked:
            print(f"  {len(looked)} searching answers: {sum(w['searches'] for w in looked)} searches, "
                  f"{sum(w['pages'] for w in looked)} pages, {sum(w['searches'] == 0 for w in looked)} without a search, "
                  f"{sum(w['saw_source'] for w in looked)} where a page with our photos came up")
        print(f"  without an answer: {sum(r['status'] != 'ok' for r in rows)} with the web")
    return 0


STEPS = {"web-first": (web_first, True), "map": (ask_map, False), "fix": (fix, False), "compare": (compare, True),
         "web": (web, True), "count": (count, False)}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=STEPS)
    ap.add_argument("group", nargs="?", choices=GROUPS)
    ap.add_argument("--pictures-usd", type=float, help="for fix: the most for the image model's key")
    ap.add_argument("--max", action="store_true", help="for fix: the photos that are left at Max, the app's highest setting")
    ap.add_argument("--rest-usd", type=float, help="for fix: the most for the other key")
    ap.add_argument("--web", default=WEB, choices=sorted(screen.FREE), help=argparse.SUPPRESS)
    ap.add_argument("--plain", default=PLAIN, choices=sorted(screen.FREE), help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    step, needs_group = STEPS[args.step]
    if needs_group != (args.group is not None):
        ap.error(f"{args.step} needs a group" if needs_group else f"{args.step} takes no group")
    stay_awake()
    return step(args)


if __name__ == "__main__":
    if os.name == "nt" and not sys.flags.utf8_mode:  # Windows would read and write our files in another alphabet
        raise SystemExit(subprocess.call([sys.executable, "-X", "utf8", "-m", "eval.second_run", *sys.argv[1:]]))
    raise SystemExit(main())
