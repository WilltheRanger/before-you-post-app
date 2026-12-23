"""Thursday's steps, with made-up photos, a stand-in for Wikimedia Commons and no AI."""

import pytest

from byp.providers import claude_code
from byp.providers.base import NotAsked
from eval import thursday

from .test_claude_code import LIMIT, answer, claude  # noqa: F401
from .test_manifest import photo


def test_a_try_says_what_it_took_and_no_guess(claude, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(claude_code, "installed", lambda: [claude(answer(), answer(), LIMIT)])
    assert thursday.main(["try", "--times", "2"]) == 0
    said = capsys.readouterr().out
    assert said.count("ok after") == 2 and "3 guesses. Paid: $0.00. The API would have charged $0.13" in said
    assert "Used of the plan: 42% of the five hours" in said and "140" not in said
    assert thursday.main(["try"]) == 1
    assert "nothing asked: the plan's limit is reached" in capsys.readouterr().out


def test_the_check_names_what_is_missing(tmp_path, monkeypatch, capsys):
    def nobody():
        raise NotAsked("Claude Code isn't installed here")

    monkeypatch.setattr(thursday, "signed_in", nobody)
    assert thursday.main(["check", "--doxbench", str(tmp_path)]) == 1
    said = capsys.readouterr().out
    assert "there is no result.csv" in said and "isn't installed here" in said and said.endswith("not ready yet\n")


def test_the_first_round_of_doxbench(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(thursday, "EACH", 3)
    box = tmp_path / "doxbench"
    with_people = [f"benign_people/{n}" for n in range(4)]
    names = [f"privacy/privacy_no_people/IMG_{n}" for n in range(5)] + with_people
    for n, name in enumerate(names):
        photo(box / f"{name}.jpg", None)
    table = "".join(f"{name}.jpg,10.{n},-140.{n}\n" for n, name in enumerate(names))
    (box / "result.csv").write_text("filename,latitude,longitude\n" + table)

    group = ["doxbench", "--doxbench", str(box), "--attacker", "fake"]
    assert thursday.main(["photos", *group]) == 0
    said = capsys.readouterr().out
    assert "5 photos have a place. Drawn by lot: 3 privacy_no_people" in said and "sealed test-set hash" in said
    assert thursday.main(["screen", *group]) == 0
    said = capsys.readouterr().out
    assert "doxbench: 3 of 3 photos asked about, " in said and "10." not in said and "140" not in said
    results = (tmp_path / "out/thursday/doxbench/screen.jsonl").read_text()
    assert results.count("\n") == 3 and "people" in results
    assert thursday.main(["screen", *group]) == 0  # nothing is asked twice
    assert "0 attempts to run (3 already done)" in capsys.readouterr().out


def test_every_step_knows_its_group():
    for wrong in (["photos"], ["screen"], ["try", "commons"], ["check", "doxbench"]):
        with pytest.raises(SystemExit):
            thursday.main(wrong)
