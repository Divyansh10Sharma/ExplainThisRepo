"""Tests for the URL parser and the MCP server's file limits."""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.append(str(Path(__file__).resolve().parents[1]))

from mcp_server.server import MAX_CHARS, MAX_FILES, _keep  # noqa: E402
from graph import MAX_FILES_TO_READ, enforce_limit  # noqa: E402
from schemas import ExplainRequest, RepoGuide, parse_repo_url  # noqa: E402


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://github.com/pallets/flask", ("pallets", "flask")),
        ("https://github.com/pallets/flask/", ("pallets", "flask")),
        ("  https://github.com/pallets/flask  ", ("pallets", "flask")),
        ("https://github.com/tiangolo/fastapi.py", ("tiangolo", "fastapi.py")),
        ("https://github.com/my-org/my_repo", ("my-org", "my_repo")),
    ],
)
def test_parse_repo_url_accepts_good_urls(url, expected):
    assert parse_repo_url(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/pallets/flask",
        "https://github.com/pallets",
        "https://github.com/pallets/flask/tree/main",
        "https://gitlab.com/pallets/flask",
        "github.com/pallets/flask",
        "flask",
        "",
    ],
)
def test_parse_repo_url_rejects_bad_urls(url):
    with pytest.raises(ValueError):
        parse_repo_url(url)


def test_request_model_rejects_a_bad_url():
    with pytest.raises(ValidationError):
        ExplainRequest(repo_url="not a repo url")


def test_request_model_accepts_a_good_url():
    assert ExplainRequest(repo_url="https://github.com/pallets/flask").repo_url


def test_file_limits_match_the_spec():
    assert MAX_FILES == 300
    assert MAX_CHARS == 3000


@pytest.mark.parametrize(
    "path",
    [
        "README.md",
        "src/flask/app.py",
        "pyproject.toml",
        "dist.py",
        "src/vendored.js",
    ],
)
def test_keep_allows_source_files(path):
    assert _keep(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "node_modules/react/index.js",
        "dist/bundle.js",
        "vendor/autoload.php",
        ".git/config",
        "package-lock.json",
        "docs/pnpm-lock.yaml",
        "poetry.lock",
        "docs/logo.png",
        "docs/_static/flask-name.svg",
        "favicon.ICO",
    ],
)
def test_keep_skips_noise(path):
    assert _keep(path) is False


# --- the API endpoint ---------------------------------------------------------


@pytest.fixture
def client():
    """A test client with the agent replaced, so no key and no network are needed."""
    from fastapi.testclient import TestClient

    import main

    return TestClient(main.app), main


SAMPLE_GUIDE = {
    "summary": "A tiny library.",
    "tech_stack": ["Python"],
    "how_to_run": ["not found"],
    "key_files": [{"path": "src/lib.py", "purpose": "The whole library."}],
    "start_here": ["README.md"],
    "files_read": ["README.md", "src/lib.py"],
}


def test_explain_returns_a_guide(client, monkeypatch):
    test_client, main = client

    async def fake_explain(owner, repo):
        assert (owner, repo) == ("pallets", "flask")
        return RepoGuide(**SAMPLE_GUIDE)

    monkeypatch.setattr(main, "explain_repo", fake_explain)
    response = test_client.post(
        "/api/explain", json={"repo_url": "https://github.com/pallets/flask"}
    )

    assert response.status_code == 200
    assert response.json() == SAMPLE_GUIDE


def test_explain_rejects_a_bad_url_with_422(client):
    test_client, _ = client
    response = test_client.post("/api/explain", json={"repo_url": "https://gitlab.com/a/b"})

    assert response.status_code == 422


def test_explain_needs_a_repo_url(client):
    test_client, _ = client
    assert test_client.post("/api/explain", json={}).status_code == 422


def test_explain_turns_an_agent_failure_into_502(client, monkeypatch):
    test_client, main = client

    async def fake_explain(owner, repo):
        raise RuntimeError("Groq is down")

    monkeypatch.setattr(main, "explain_repo", fake_explain)
    response = test_client.post(
        "/api/explain", json={"repo_url": "https://github.com/pallets/flask"}
    )

    assert response.status_code == 502
    assert "Groq is down" in response.json()["detail"]


def test_cors_allows_the_vite_dev_server(client):
    test_client, _ = client
    response = test_client.options(
        "/api/explain",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


# --- the graph's six-file limit ----------------------------------------------


def test_limit_caps_at_six():
    available = [f"file{n}.py" for n in range(20)]
    wanted = available[:12]

    assert len(enforce_limit(wanted, available)) == MAX_FILES_TO_READ


def test_limit_drops_files_that_do_not_exist():
    available = ["README.md", "main.py"]
    wanted = ["README.md", "invented.py", "main.py", "also/made/up.txt"]

    assert enforce_limit(wanted, available) == ["README.md", "main.py"]


def test_limit_drops_duplicates():
    available = ["README.md", "main.py"]
    wanted = ["README.md", "README.md", "main.py", "README.md"]

    assert enforce_limit(wanted, available) == ["README.md", "main.py"]


def test_limit_keeps_the_models_order():
    available = ["a.py", "b.py", "c.py"]

    assert enforce_limit(["c.py", "a.py", "b.py"], available) == ["c.py", "a.py", "b.py"]


def test_limit_returns_nothing_when_every_path_is_invented():
    assert enforce_limit(["nope.py", "also-nope.py"], ["README.md"]) == []


def test_limit_counts_only_real_files_towards_the_cap():
    """An invented path must not use up one of the six slots."""
    available = [f"file{n}.py" for n in range(10)]
    wanted = ["ghost.py", *available[:6]]

    chosen = enforce_limit(wanted, available)
    assert chosen == available[:6]
    assert len(chosen) == MAX_FILES_TO_READ
