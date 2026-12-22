"""LangChain agent that reads a repo through MCP tools and returns a RepoGuide."""

import asyncio
import os
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain.mcp import MCPAdapter
from langchain_groq import ChatGroq

from schemas import RepoGuide, parse_repo_url

load_dotenv()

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


async def explain_repo(owner: str, repo: str) -> RepoGuide:
    """Read owner/repo through the MCP server and return the guide."""
    model = ChatGroq(model=GROQ_MODEL, temperature=0)

    async with MCPAdapter(MCP_URL) as adapter:
        tools = await adapter.list_tools()
        agent = create_agent(
            model,
            tools=tools,
            system_prompt=SYSTEM_PROMPT,
            # Ask for the guide as a tool call. Left to itself LangChain would use Groq's
            # JSON mode, and Groq refuses JSON mode together with tool calling.
            response_format=ToolStrategy(RepoGuide),
        )
        question = f"Explain the GitHub repo owner={owner} repo={repo}."
        result = await _invoke_once_more_on_rate_limit(agent, question)

    return result["structured_response"]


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
