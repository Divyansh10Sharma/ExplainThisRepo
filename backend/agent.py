"""LangChain agent that reads a repo through MCP tools and returns a RepoGuide."""

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain.mcp import MCPAdapter
from langchain_groq import ChatGroq

from schemas import RepoGuide, parse_repo_url

load_dotenv()

log = logging.getLogger("explain")

MCP_URL = os.getenv("MCP_URL", "http://localhost:8001/mcp")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

SYSTEM_PROMPT = """You explain a public GitHub repo to a developer seeing it for the first time.

Steps:
1. Call list_files once to see the file paths.
2. Pick at most 6 important files: the README, the dependency file, the entry point, and
   the core modules. Call read_file on each one.
3. Write the guide.

Rules:
- Read at most 6 files. Never call read_file more than 6 times.
- Use only what the files actually say. Never guess and never use what you remember
  about this project from elsewhere.
- If the files do not say how to run it, put "not found" in how_to_run.
- Keep every part short.
- files_read must list exactly the paths you called read_file on.
"""


def _build_agent(tools):
    """The same agent for both the plain call and the streaming one."""
    model = ChatGroq(model=GROQ_MODEL, temperature=0)
    return create_agent(
        model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        # Ask for the guide as a tool call. Left to itself LangChain would use Groq's
        # JSON mode, and Groq refuses JSON mode together with tool calling.
        response_format=ToolStrategy(RepoGuide),
    )


async def explain_repo(owner: str, repo: str) -> RepoGuide:
    """Read owner/repo through the MCP server and return the guide."""
    async with MCPAdapter(MCP_URL) as adapter:
        tools = await adapter.list_tools()
        agent = _build_agent(tools)
        question = f"Explain the GitHub repo owner={owner} repo={repo}."
        result = await _invoke_once_more_on_rate_limit(agent, question)

    return result["structured_response"]


async def explain_repo_steps(owner: str, repo: str) -> AsyncIterator[tuple[str, object]]:
    """The same work, but reporting each step as it happens.

    Yields ("status", text) while the agent works, then ("guide", RepoGuide) at the end.
    """
    log.info("Explaining %s/%s", owner, repo)
    yield "status", "Connecting to the MCP server..."

    async with MCPAdapter(MCP_URL) as adapter:
        tools = await adapter.list_tools()
        log.info("MCP tools: %s", [tool.name for tool in tools])
        agent = _build_agent(tools)
        question = f"Explain the GitHub repo owner={owner} repo={repo}."

        guide = None
        files_read = 0

        async for event in agent.astream_events({"messages": [{"role": "user", "content": question}]}):
            kind = event["event"]
            name = event.get("name")
            data = event.get("data") or {}

            if kind == "on_tool_start" and name == "list_files":
                log.info("list_files %s/%s", owner, repo)
                yield "status", f"Listing the files in {owner}/{repo}..."

            elif kind == "on_tool_end" and name == "list_files":
                yield "status", "Picking the important files..."

            elif kind == "on_tool_start" and name == "read_file":
                files_read += 1
                path = (data.get("input") or {}).get("path", "a file")
                log.info("read_file %s (%s of up to 6)", path, files_read)
                yield "status", f"Reading {path} ({files_read} of up to 6)"

            elif kind == "on_chat_model_start" and files_read:
                yield "status", "Deciding what to read next..."

            found = (data.get("output") or {})
            if isinstance(found, dict) and isinstance(found.get("structured_response"), RepoGuide):
                guide = found["structured_response"]

    if guide is None:
        raise RuntimeError("The agent finished without returning a guide.")

    log.info("Guide ready: %s files read", len(guide.files_read))
    yield "status", "Writing the guide..."
    yield "guide", guide


async def _invoke_once_more_on_rate_limit(agent, question: str) -> dict:
    """Run the agent. If Groq says rate limit, wait 20 seconds and try once more."""
    for attempt in (1, 2):
        try:
            return await agent.ainvoke({"messages": [{"role": "user", "content": question}]})
        except Exception as error:
            if attempt == 2 or "rate limit" not in str(error).lower():
                raise
            print("Groq rate limit. Waiting 20 seconds, then trying once more.", file=sys.stderr)
            await asyncio.sleep(20)
    raise RuntimeError("unreachable")


def main() -> None:
    if len(sys.argv) != 2:
        print("usage: python agent.py https://github.com/owner/repo", file=sys.stderr)
        raise SystemExit(2)

    owner, repo = parse_repo_url(sys.argv[1])
    guide = asyncio.run(explain_repo(owner, repo))
    print(guide.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
