"""/healthz says which commit runs, so that anybody can see whether the server is up to date."""

import subprocess

import pytest
from fastapi.testclient import TestClient

from byp.app import create_app
from byp.config import Settings
from byp.version import commit


def git(folder, *words):
    who = ["-c", "user.name=Somebody", "-c", "user.email=somebody@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", *who, *words], cwd=folder, check=True, capture_output=True, encoding="utf-8").stdout


def test_the_version_is_the_commit_that_is_checked_out(tmp_path):
    (tmp_path / "server.py").write_text("one = 1\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "First")
    git(tmp_path, "tag", "v1")  # its name would say less
    now = git(tmp_path, "rev-parse", "HEAD")[:7]
    assert commit(tmp_path) == now
    (tmp_path / "server.py").write_text("one = 2\n")
    assert commit(tmp_path) == now + "+"  # what runs is not quite that commit


def test_without_git_there_is_no_version_and_no_error(tmp_path, monkeypatch):
    assert commit(tmp_path) == ""  # a folder that was only downloaded
    monkeypatch.setenv("PATH", str(tmp_path))
    assert commit() == ""  # the server has no git


@pytest.mark.parametrize("deployed, said", [("1a2b3c4", "1a2b3c4"), ("", None)])
def test_the_health_page_says_which_version_runs(deployed, said):
    app = create_app(Settings(providers="fake", version=deployed))
    assert TestClient(app).get("/healthz").json()["version"] == said
