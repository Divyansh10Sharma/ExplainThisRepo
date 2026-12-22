"""Pydantic models for the request and the guide, plus the repo URL parser."""

import re

from pydantic import BaseModel, field_validator

GITHUB_URL = re.compile(r"^https://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)/?$")


def parse_repo_url(url: str) -> tuple[str, str]:
    """Turn https://github.com/owner/repo into ("owner", "repo")."""
    match = GITHUB_URL.match(url.strip())
    if not match:
        raise ValueError("repo_url must look like https://github.com/owner/repo")
    return match.group(1), match.group(2)


class ExplainRequest(BaseModel):
    repo_url: str

    @field_validator("repo_url")
    @classmethod
    def check_url(cls, value: str) -> str:
        parse_repo_url(value)
        return value


class KeyFile(BaseModel):
    path: str
    purpose: str


class RepoGuide(BaseModel):
    summary: str
    tech_stack: list[str]
    how_to_run: list[str]
    key_files: list[KeyFile]
    start_here: list[str]
    files_read: list[str]
