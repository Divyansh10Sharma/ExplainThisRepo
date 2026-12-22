"""MCP server with two tools that read a public GitHub repo."""

import logging
import os

import httpx
from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

load_dotenv()

GITHUB_API = "https://api.github.com"
MAX_FILES = 300
MAX_CHARS = 3000

SKIP_DIRS = {"node_modules", "dist", "vendor", ".git"}
SKIP_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Pipfile.lock",
    "Cargo.lock",
    "composer.lock",
}
SKIP_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp")

log = logging.getLogger("mcp-server")

mcp = MCPServer("github-repo-reader")


def _headers(accept: str) -> dict[str, str]:
    """GitHub headers. The token is optional: without it you get 60 calls an hour."""
    headers = {"Accept": accept}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _keep(path: str) -> bool:
    """True if this path looks like a source file worth showing the agent."""
    parts = path.split("/")
    if any(part in SKIP_DIRS for part in parts[:-1]):
        return False
    if parts[-1] in SKIP_NAMES:
        return False
    return not path.lower().endswith(SKIP_SUFFIXES)


@mcp.tool()
async def list_files(owner: str, repo: str) -> list[str]:
    """List up to 300 source file paths in a public GitHub repo's default branch."""
    async with httpx.AsyncClient(timeout=30) as client:
        info = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}",
            headers=_headers("application/vnd.github+json"),
        )
        if info.status_code == 404:
            raise ToolError(f"Repo not found: {owner}/{repo}")
        info.raise_for_status()
        branch = info.json()["default_branch"]

        tree = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/{branch}",
            params={"recursive": "1"},
            headers=_headers("application/vnd.github+json"),
        )
        tree.raise_for_status()

    log.info("list_files %s/%s on branch %s", owner, repo, branch)

    paths = [
        item["path"]
        for item in tree.json()["tree"]
        if item["type"] == "blob" and _keep(item["path"])
    ]
    log.info("list_files -> %d files kept of %d", len(paths[:MAX_FILES]), len(paths))
    return paths[:MAX_FILES]


@mcp.tool()
async def read_file(owner: str, repo: str, path: str) -> str:
    """Read the first 3000 characters of one text file in a public GitHub repo."""
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/contents/{path}",
            headers=_headers("application/vnd.github.raw"),
            follow_redirects=True,
        )
    if response.status_code == 404:
        raise ToolError(f"File not found: {path}")
    response.raise_for_status()
    log.info("read_file %s/%s %s -> %d chars", owner, repo, path, len(response.text[:MAX_CHARS]))
    return response.text[:MAX_CHARS]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    mcp.run(transport="streamable-http", host="localhost", port=8001)
