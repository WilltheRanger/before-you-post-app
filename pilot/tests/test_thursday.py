"""Thursday's steps, with made-up photos, a stand-in for Wikimedia Commons and no AI."""

import httpx
import pytest

from byp.config import Settings
from byp.osm import OsmClient
from byp.providers import claude_code
from byp.providers.base import NotAsked
from eval import add_doxbench, make_splits, thursday
from scripts.cost_of_a_fix import DRAWINGS, FakeGemini, answering, draw
from scripts.replay import QuietMap

from .test_claude_code import LIMIT, answer, claude  # noqa: F401
from .test_fix_photos import NoMap, here, quiet  # noqa: F401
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

    async def no_map(*_):
        return None, None

    monkeypatch.setattr(thursday, "signed_in", nobody)
    monkeypatch.setattr(OsmClient, "nearby_towns", no_map)
    monkeypatch.setattr(thursday, "ENV", tmp_path / ".env")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.delenv("GEMINI_API_KEY")
    assert thursday.main(["check", "--doxbench", str(tmp_path)]) == 1
    said = capsys.readouterr().out
    assert "there is no result.csv" in said and "isn't installed here" in said and "not ready to guess" in said
    assert "the map does not answer" in said and "Google's key is missing" in said


@pytest.mark.parametrize("written", ['BYP_PROVIDERS=live\nGEMINI_API_KEY="abc-1"\n', "\ufeffabc-1\r\n", "GEMINI_API_KEY = abc-1"])
def test_the_key_is_found_and_never_shown(tmp_path, monkeypatch, written):
    monkeypatch.setattr(thursday, "ENV", tmp_path / ".env")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    (tmp_path / ".env").write_text(written, encoding="utf-8")
    keys = []

    def google(url, headers):
        keys.append(headers["x-goog-api-key"])
        return httpx.Response(200 if headers["x-goog-api-key"] == "abc-1" else 400, request=httpx.Request("GET", url))

    monkeypatch.setattr(thursday.httpx, "get", google)
    assert thursday.asked_google(Settings()) == "works" and set(keys) == {"abc-1"}
    monkeypatch.setenv("GEMINI_API_KEY", "abc-2")  # what is in the environment comes first
    assert thursday.asked_google(Settings()) == "is there, but Google says HTTP 400"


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
    for wrong in (["photos"], ["screen"], ["report"], ["try", "commons"], ["check", "doxbench"], ["fix", "commons"]):
        with pytest.raises(SystemExit):
            thursday.main(wrong)


def test_the_whole_test_with_drawings(tmp_path, monkeypatch, capsys, here):  # noqa: F811
    """Both groups, from the photos to the reports. Google and the map are made up, and the AI is the fake one."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(thursday, "EACH", 4)
    monkeypatch.setattr(thursday, "TO_FIX", 2)
    palms = DRAWINGS["house with palms"]
    for group in thursday.GROUPS:
        box = tmp_path / group / "privacy_no_people"
        box.mkdir(parents=True)
        for n in range(4):
            (box / f"{n}.jpg").write_bytes(draw(palms))
        table = "".join(f"privacy_no_people/{n}.jpg,10.{n},-140.{n}\n" for n in range(4))
        (tmp_path / group / "result.csv").write_text("filename,latitude,longitude\n" + table)
    assert thursday.main(["photos", "doxbench", "--doxbench", "doxbench"]) == 0
    # The open photos come from the internet. Drawings take their place in this test.
    add_doxbench.main(["commons", "--pick", "4", "-o", "data/thursday/commons/manifest.csv"])
    make_splits.main(["data/thursday/commons/manifest.csv", "-o", "data/thursday/commons/splits.csv"])
    for group in thursday.GROUPS:
        assert thursday.main(["screen", group, "--attacker", "fake"]) == 0
    capsys.readouterr()

    assert thursday.main(["price"]) == 0
    assert "commons: 2 photos to fix, doxbench: 2 photos to fix\nAbout $1.00" in capsys.readouterr().out
    assert thursday.main(["map"]) == 0
    assert capsys.readouterr().out.count("The map has answered for all") == 3  # the made-up photo is one of them
    gemini = FakeGemini(palms)
    here(NoMap())
    with answering(gemini):
        assert thursday.main(["fix", "--limit-usd", "6"]) == 2 and not gemini.bills
        assert "the map doesn't answer" in capsys.readouterr().err
    here(QuietMap())
    with answering(lambda request: httpx.Response(400, json={"error": {"message": "API key not valid"}})):
        assert thursday.main(["fix", "--limit-usd", "6"]) == 2
        assert "no photo of the test was started" in capsys.readouterr().err
        assert not any((thursday.files(group)[1] / "fixed").exists() for group in thursday.GROUPS)
    with answering(gemini):
        assert thursday.main(["fix"]) == 2 and not gemini.bills  # nobody has said yes to a sum
        capsys.readouterr()
        assert thursday.main(["fix", "--limit-usd", "6"]) == 0
        said, paid = capsys.readouterr().out, len(gemini.bills)
        assert said.count("passed at strong") == 4 and "of $5.00" in said
        assert thursday.main(["fix", "--limit-usd", "6"]) == 0 and len(gemini.bills) == paid  # nothing is paid twice
    for group in thursday.GROUPS:
        assert thursday.main(["compare", group, "--attacker", "fake"]) == 0
        capsys.readouterr()
        assert thursday.main(["report", group]) == 0
        text = (tmp_path / "out/thursday" / group / "report.md").read_text()
        assert "Selected: 4 of 4 originals. Complete fresh trios: 2 of 4." in text
        assert "Of the 4 placed photos, 2 got no fixed copy. For 0 more" in text and "about the other 2." in text
        assert "Our check passed 2 of 2 fixed photos (2 at Strong)" in text
        assert "10." not in text.replace("10.0%", "") and "-140" not in text
