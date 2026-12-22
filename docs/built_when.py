"""How much of this repository was written before ForgeHacks opened for building, and how much since.

Building opened on December 20, 2026 at 12:00 PM Eastern. For every line of today's text files, git says
which commit last changed it; lines that only moved keep their old date. Generated files, pictures and
licence texts are left out. Run it from anywhere in a full clone:

    python docs/built_when.py
"""

import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

OPENED = "2026-12-20T17:00:00Z"
SKIP = (".png", ".jpg", ".webp", ".ico", ".svg", ".woff2", ".onnx", ".wasm", ".txt", "package-lock.json")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, errors="replace", check=True).stdout


def lines_by_commit(path: str) -> Counter:
    commits, sha = Counter(), ""
    for line in git("blame", "-w", "-M", "-C", "--line-porcelain", "HEAD", "--", path).splitlines():
        if line.startswith("\t"):
            commits[sha] += bool(line.strip())
        elif len(line) > 41 and line[40] == " " and not set(line[:40]) - set("0123456789abcdef"):
            sha = line[:40]
    return commits


ROOT = "."
ROOT = git("rev-parse", "--show-toplevel").strip()
before = set(git("rev-list", f"--before={OPENED}", "HEAD").split())
files = [f for f in git("ls-files").splitlines() if not f.endswith(SKIP)]
with ThreadPoolExecutor() as pool:
    lines = sum(pool.map(lines_by_commit, files), Counter())
total, old = lines.total(), sum(n for sha, n in lines.items() if sha in before)
commits = [int(git("rev-list", "--count", "--no-merges", *when, "HEAD")) for when in ([], [f"--before={OPENED}"])]
print(f"commits: {commits[0]}, {commits[1]} of them before building opened")
print(f"lines:   {total:,}, {old:,} of them ({old / total:.0%}) last changed before building opened")
