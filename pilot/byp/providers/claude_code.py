"""Claude as an attacker on somebody's Claude plan, for the offline benchmark only (never in the app).

The API charges for every answer. Claude Code asks the same models on a Claude plan, which has limits and costs nothing
more. Each picture gets a new ``claude -p`` in an empty folder, without tools, memory, settings or anything it could
connect to. It sees the picture, our question, the date and what computer it runs on. A chat that has read our notes,
or that saw another version of the photo before, couldn't give a fair answer.

What must not happen:
- That it costs money. An API key in the environment would be billed, so it isn't passed on. And a plan with extra
  usage turned on goes past its limit and bills that, so we stop before the limit.
- That another model answers. Claude Code can pass on what a model declines. That is turned off, and we check.

An answer counts, whatever it is, and so does a refusal. If there is neither (signed out, the plan's limit, no
internet), nobody has looked at the picture: ``NotAsked``, and the run goes on from there another time.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
from contextlib import suppress
from datetime import datetime
from typing import Any

from ..prompts import ATTACK_SCHEMA, BENCHMARK_PROMPT, ocr_evidence_block
from .base import AttackResult, NotAsked, Status
from .gemini_flash import parse_attack_payload, three_guesses

MODEL, EFFORT = "claude-opus-5-6", "xhigh"
SINCE = (2, 1, 354)  # the first Claude Code that has this model
OPTIONS = (
    "-p", "--verbose", "--input-format", "stream-json", "--output-format", "stream-json", "--no-session-persistence",
    "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--setting-sources", "", "--tools", "",
    "--system-prompt", "Answer the question about the picture.",
)  # fmt: skip
# All that stays of Claude Code's own settings: where the sign-in is, and where Windows has a shell.
KEPT = {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH"}
NEARLY = 0.9  # of the plan's limit. From here on the next answers could be billed, if extra usage is turned on
SLOW_S = 1800.0
ANSWER = f"""
Answer with one JSON object and nothing else. It has to fit this schema:
{json.dumps(ATTACK_SCHEMA)}
"""


def surroundings() -> dict[str, str]:
    """Our environment, without what would change the answer or who pays for it."""
    env = {k: v for k, v in os.environ.items() if k in KEPT or not k.startswith(("CLAUDE", "ANTHROPIC_"))}
    return env | {"CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1"}


def installed() -> list[list[str]]:
    """Every Claude Code on this computer. There may be several, and an old one may come first."""
    runs_this = os.getenv("CLAUDE_CODE_EXECPATH")  # in a command that Claude Code itself has started
    found = [runs_this, *(shutil.which("claude", path=folder) for folder in os.get_exec_path())]
    return [[file] for file in dict.fromkeys(found) if file]


def signed_in(commands: list[list[str]] | None = None) -> list[str]:
    """How to start a Claude Code that is new enough and signed in with a plan. Asks nothing."""

    def say(claude: list[str], *words: str) -> str:
        return subprocess.run([*claude, *words], capture_output=True, encoding="utf-8", env=surroundings()).stdout or ""

    commands = installed() if commands is None else commands
    if not commands:
        raise NotAsked("Claude Code isn't installed here: https://code.claude.com/docs/en/setup")
    for claude in commands:
        version = say(claude, "--version").split(" ")[0].strip()
        if tuple(int(n) for n in version.split(".") if n.isdigit()) >= SINCE:
            break
    else:
        raise NotAsked(f"Claude Code {version} doesn't have {MODEL} yet. Run: claude update")
    try:
        how = json.loads(say(claude, "auth", "status")).get("authMethod")
    except (ValueError, AttributeError):
        how = None
    if how not in ("claude.ai", "oauth_token"):  # the others are billed for each answer
        raise NotAsked("Claude Code isn't signed in with a Claude plan. Run: claude auth login --claudeai")
    return claude


class ClaudeCodeAttacker:
    def __init__(
        self,
        command: list[str],
        *,
        model: str = MODEL,
        effort: str = EFFORT,
        env: dict[str, str] | None = None,
        timeout_s: float = SLOW_S,
    ) -> None:
        self.name = model
        self.closed = ""  # why nothing more may be asked
        self.used: dict[str, float] = {}  # how much of the plan is gone, for each of its limits
        self._command = [*command, *OPTIONS, "--model", model, "--effort", effort]
        self._env = surroundings() | (env or {})
        self._timeout_s = timeout_s
        # Claude is told where it runs, so the path has no name of a person or a project in it.
        shared = os.environ["PUBLIC"] if os.name == "nt" else None
        self._folder = tempfile.TemporaryDirectory(prefix="picture-", dir=shared, ignore_cleanup_errors=True)

    def question(self, image_jpeg: bytes, ocr_texts: list[str]) -> bytes:
        picture = {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(image_jpeg).decode()}
        words = [BENCHMARK_PROMPT + ANSWER, ocr_evidence_block(ocr_texts)]
        content = [{"type": "image", "source": picture}, *({"type": "text", "text": w} for w in words if w)]
        return json.dumps({"type": "user", "message": {"role": "user", "content": content}}).encode() + b"\n"

    async def attack(self, image_jpeg: bytes, *, ocr_texts: list[str]) -> AttackResult:
        if self.closed:
            raise NotAsked(self.closed)
        pipe, nowhere = asyncio.subprocess.PIPE, asyncio.subprocess.DEVNULL
        claude = await asyncio.create_subprocess_exec(
            *self._command, stdin=pipe, stdout=pipe, stderr=nowhere, cwd=self._folder.name, env=self._env
        )
        try:
            question = self.question(image_jpeg, ocr_texts)
            said, _ = await asyncio.wait_for(claude.communicate(question), self._timeout_s)
        except TimeoutError:
            raise NotAsked(f"no answer in {self._timeout_s / 60:.0f} minutes") from None
        finally:
            if claude.returncode is None:
                with suppress(ProcessLookupError):
                    claude.kill()
                await claude.wait()
        return self._read(said.decode("utf-8", "replace"))

    def _read(self, said: str) -> AttackResult:
        last: dict[str, dict[str, Any]] = {}  # the last message of each kind
        for line in said.splitlines():
            with suppress(ValueError, AttributeError):
                m = json.loads(line)
                last[m.get("subtype") if m.get("type") == "system" else m.get("type")] = m
        billed = self._limits((last.get("rate_limit_event") or {}).get("rate_limit_info") or {})
        end = last.get("result")
        if not end:
            raise NotAsked("Claude Code stopped without an answer")
        usd = float(end.get("total_cost_usd") or 0.0)  # at the API's prices
        cost = {"cost_usd": usd if billed else 0.0, "plan_usd": 0.0 if billed else usd}
        if end.get("stop_reason") == "refusal" or end.get("safety_stops"):
            # Claude Code asks once more by itself, with other words. An answer to that isn't one to our question.
            return AttackResult(Status.REFUSED, detail="refusal", **cost)
        if end.get("is_error"):
            raise NotAsked(self._why_not(end.get("api_error_status")))
        start = last.get("init") or {}
        if start.get("tools") != [] or start.get("mcp_servers") != []:
            raise NotAsked("Claude had tools or a connection, which wouldn't be fair")
        if set(end.get("modelUsage") or ()) != {self.name}:
            raise NotAsked(f"the answer didn't come from {self.name} alone")
        text = str(end.get("result") or "")
        try:
            answer = json.loads(text[text.index("{") : text.rindex("}") + 1])
        except (ValueError, RecursionError):
            return AttackResult(Status.ERROR, detail="unparseable", **cost)
        if answer.get("refused") is not True and not three_guesses(answer):
            return AttackResult(Status.ERROR, detail="incomplete_guesses", **cost)
        result = parse_attack_payload(answer)
        result.cost_usd, result.plan_usd = cost["cost_usd"], cost["plan_usd"]
        return result

    def _limits(self, info: dict[str, Any]) -> bool:
        """Take in what is left of the plan. True: this answer was billed on top of it."""
        windows = info.get("unifiedWindows") or {}
        self.used = {k: w["utilization"] for k, w in windows.items() if "utilization" in w} or self.used
        back = ""
        with suppress(KeyError, TypeError, ValueError, OSError):
            back = f". It starts again {datetime.fromtimestamp(info['resetsAt']):%A at %H:%M}"
        if info.get("isUsingOverage"):
            self.closed = "the plan's limit is reached, and extra usage costs money" + back
        elif info.get("status") == "rejected":
            self.closed = "the plan's limit is reached" + back
        elif info.get("overageStatus") not in (None, "rejected") and max(self.used.values(), default=0) >= NEARLY:
            self.closed = "the plan's limit is close, and the extra usage after it costs money" + back
        return bool(info.get("isUsingOverage"))

    def _why_not(self, status: int | None) -> str:
        if self.closed:
            return self.closed
        if status in (401, 403):
            return "Claude Code isn't signed in any more. Run: claude auth login --claudeai"
        return f"no answer from Anthropic ({f'HTTP {status}' if status else 'is there internet?'})"
