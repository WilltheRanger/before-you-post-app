"""The second run, with drawings, a made-up Google and the fake AI. Thursday's own files have to stay as they are."""

import hashlib
import json

import pytest

from byp.providers import claude_code
from byp.providers.base import NotAsked, Status
from byp.providers.claude_code import ClaudeCodeAttacker
from eval import add_doxbench, make_splits, screen, second_run, thursday
from scripts.cost_of_a_fix import DRAWINGS, FakeGemini, answering, draw
from scripts.replay import QuietMap

from .test_claude_code import MODEL, answer, claude  # noqa: F401
from .test_fix_photos import here, quiet  # noqa: F401


def searching(*said, tools=("WebSearch", "WebFetch"), **more):
    """What Claude Code prints when it may search."""
    start, plan, end = answer(init={"tools": list(tools)}, modelUsage={MODEL: {}, "claude-haiku-5-5": {}}, **more)
    model = {"message": {"model": MODEL, "content": [{"type": "text", "text": "."}]}, "type": "assistant"}
    return [start, *said, model, plan, end]


def look(name, **asked):
    return {"type": "assistant", "message": {"model": MODEL, "content": [{"type": "tool_use", "name": name, "input": asked}]}}


def shown(text):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "content": text}]}}


async def test_it_may_search_and_nothing_else(claude):  # noqa: F811
    looked = [look("WebSearch", query="a"), shown("a town page"), look("WebFetch", url="https://a.example"), shown("words")]
    attacker = ClaudeCodeAttacker(claude(searching(*looked)), web=True)
    res = await attacker.attack(b"jpeg", ocr_texts=[])
    assert res.status is Status.OK and res.web == {"searches": 1, "pages": 1, "saw_source": False} and res.plan_usd == 0.13
    options = claude.log()[0]["options"]
    assert options[options.index("--tools") + 1] == "WebSearch,WebFetch" and "--safe-mode" in options
    rules = json.loads(options[options.index("--settings") + 1])["permissions"]
    assert rules["allow"] == ["WebSearch", "WebFetch"] and "WebFetch(domain:*.wikimedia.org)" in rules["deny"]
    assert claude_code.OPTIONS[claude_code.OPTIONS.index("--tools") + 1] == ""  # the other one still has none

    for page in ("https://commons.wikimedia.org/wiki/File:A.jpg", "DoxBench on a hub"):
        res = await ClaudeCodeAttacker(claude(searching(shown(page))), web=True).attack(b"jpeg", ocr_texts=[])
        claude.log()
        assert res.status is Status.OK
    assert res.web["saw_source"] is True


async def test_other_tools_or_another_ai_are_no_attempt(claude):  # noqa: F811
    with pytest.raises(NotAsked, match="other tools"):
        await ClaudeCodeAttacker(claude(searching(tools=("WebSearch", "Bash"))), web=True).attack(b"jpeg", ocr_texts=[])
    other = searching()
    other[1]["message"]["model"] = "claude-haiku-5-5"
    with pytest.raises(NotAsked, match="alone"):
        await ClaudeCodeAttacker(claude(other), web=True).attack(b"jpeg", ocr_texts=[])


def files_of(folder):
    return {f: hashlib.sha256(f.read_bytes()).hexdigest() for f in folder.rglob("*") if f.is_file() and "trial" not in f.parts}


def test_the_photos_that_were_left(tmp_path, monkeypatch, capsys, here):  # noqa: F811
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(thursday, "EACH", 4)
    monkeypatch.setattr(second_run, "EACH", 4)
    monkeypatch.setattr(thursday, "TO_FIX", 2)
    monkeypatch.setattr(thursday, "ENV", tmp_path / ".env")
    palms = DRAWINGS["house with palms"]
    for group in thursday.GROUPS:
        box = tmp_path / group / "privacy_no_people"
        box.mkdir(parents=True)
        for n in range(4):
            (box / f"{n}.jpg").write_bytes(draw(palms))
        table = "".join(f"privacy_no_people/{n}.jpg,10.{n},-140.{n}\n" for n in range(4))
        (tmp_path / group / "result.csv").write_text("filename,latitude,longitude\n" + table)
        out = f"data/thursday/{group}"
        add_doxbench.main([group, "--pick", "4", "-o", f"{out}/manifest.csv"])
        make_splits.main([f"{out}/manifest.csv", "-o", f"{out}/splits.csv"])
        assert thursday.main(["screen", group, "--attacker", "fake"]) == 0
    here(QuietMap())
    fake = ["--web", "fake", "--plain", "fake"]
    google = FakeGemini(palms)
    with answering(google):
        assert thursday.main(["fix", "--limit-usd", "6"]) == 0
        for group in thursday.GROUPS:
            assert thursday.main(["compare", group, "--attacker", "fake"]) == 0
        before, paid = files_of(tmp_path / "out/thursday"), len(google.bills)

        for group in thursday.GROUPS:
            assert second_run.main(["web-first", group, *fake]) == 0
        assert "2 photos, three pictures each" in capsys.readouterr().out
        assert second_run.main(["map"]) == 0 and len(google.bills) == paid
        assert second_run.main(["fix"]) == 2  # nobody has said yes to a sum
        assert second_run.main(["fix", "--pictures-usd", "2", "--rest-usd", "1"]) == 2 and len(google.bills) == paid
        assert "BYP_EDIT_API_KEY" in capsys.readouterr().err
        monkeypatch.setenv("BYP_EDIT_API_KEY", "x")
        monkeypatch.setattr(second_run, "EACH", 1)  # it stops after the first photo of each, and the owner wants Max from here on
        assert second_run.main(["fix", "--pictures-usd", "2", "--rest-usd", "1"]) == 0
        monkeypatch.setattr(second_run, "EACH", 4)
        assert second_run.main(["fix", "--pictures-usd", "2", "--rest-usd", "1", "--max"]) == 0
        paid = len(google.bills)
        assert second_run.main(["fix", "--pictures-usd", "2", "--rest-usd", "1", "--max"]) == 0 and len(google.bills) == paid
    for group in thursday.GROUPS:
        old = {r["photo_id"] for r in screen.attempts(tmp_path / f"out/thursday/{group}/check.jsonl")}
        new = {r["photo_id"] for r in screen.attempts(tmp_path / f"out/second/{group}/check.jsonl")}
        assert len(old) == len(new) == 2 and not old & new
        assert second_run.main(["compare", group, *fake]) == 0
        assert second_run.main(["web", group, *fake]) == 0
    assert files_of(tmp_path / "out/thursday") == before
    capsys.readouterr()
    monkeypatch.setattr(second_run, "trios", lambda *paths, keep=None, real=second_run.trios: real(*paths))
    assert second_run.main(["count"]) == 0
    said = capsys.readouterr().out
    assert "tried to fix 2, got 2, and 2 passed" in said and said.count("the new photos, with the web: 2 photos") == 2
    assert "-140" not in said and "10." not in said.replace("10.0%", "")


def test_a_key_of_its_own_for_the_pictures(tmp_path, monkeypatch):
    from byp.app import build_fixer, build_pipeline
    from byp.config import Settings

    monkeypatch.setattr(thursday, "ENV", tmp_path / ".env")
    for name in ("GEMINI_API_KEY", "BYP_EDIT_API_KEY"):
        monkeypatch.setenv(name, "")
    (tmp_path / ".env").write_bytes(b"abc-1\r\nBYP_EDIT_API_KEY=abc-2")  # the first key stands there without its name
    assert thursday.google_key() == "abc-1"
    settings = Settings(providers="live", fix_engine="edit")
    fixer = build_fixer(settings, build_pipeline(settings))
    assert (fixer.editor._inner._api_key, settings.gemini_api_key) == ("abc-2", "abc-1")
