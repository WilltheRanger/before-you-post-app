"""Thursday's steps, with made-up photos, a stand-in for Wikimedia Commons and no AI."""

from byp.providers import claude_code
from byp.providers.base import NotAsked
from eval import thursday

from .test_claude_code import LIMIT, answer, claude  # noqa: F401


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
