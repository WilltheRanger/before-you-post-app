"""Which version of the code this is. ``/healthz`` says it: whether the server is up to date can't be seen from outside."""

from __future__ import annotations

import subprocess
from pathlib import Path


def commit(folder: Path = Path(__file__).parent) -> str:
    """The commit that ``folder`` is at, like 1a2b3c4, with a + if one of its files has been changed since. Nothing if
    this isn't a git checkout, or if there is no git, as on the server itself."""
    say = ["git", "describe", "--always", "--abbrev=7", "--dirty=+", "--exclude=*"]  # (never a tag's name)
    try:
        said = subprocess.run(say, cwd=folder, capture_output=True, encoding="utf-8", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return said.stdout.strip() if said.returncode == 0 else ""
