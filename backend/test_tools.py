"""Tests for the URL parser and the MCP server's file limits."""

import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.append(str(Path(__file__).resolve().parents[1]))

from mcp_server.server import MAX_CHARS, MAX_FILES, _keep  # noqa: E402
from schemas import ExplainRequest, parse_repo_url  # noqa: E402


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
