"""The same job as agent.py, but as an explicit LangGraph graph.

    list_files  ->  pick_files  ->  read_files  ->  write_guide

agent.py lets the model drive the whole loop, which costs one model call after every
file it reads. Here only two steps ask the model anything: which files to read, and
what the guide says. Listing and reading are plain Python, so the six-file limit is
enforced in code instead of being asked for in a prompt.
"""

import asyncio
import logging
import os
import sys

from dotenv import load_dotenv
from langchain.mcp import MCPAdapter
from langchain_groq import ChatGroq
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from typing_extensions import TypedDict

from schemas import RepoGuide, parse_repo_url

load_dotenv()

log = logging.getLogger("explain")

MCP_URL = os.getenv("MCP_URL", "http://localhost:8001/mcp")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

MAX_FILES_TO_READ = 6


class FileChoice(BaseModel):
    """The files the model wants to read."""

    paths: list[str] = Field(description="Repo file paths, most important first")


class State(TypedDict):
    """What the graph carries from one step to the next."""

    owner: str
    repo: str
    files: list[str]
    chosen: list[str]
    contents: dict[str, str]
    guide: RepoGuide | None


PICK_PROMPT = """You are shown every file in a GitHub repo.

Choose up to {limit} that best explain it to someone seeing it for the first time:
the README, the dependency file, the entry point, and the main source files.
Skip tests, examples, CI config and documentation pages.

Copy the paths exactly as they appear. Most important first.

Files:
{files}"""

WRITE_PROMPT = """Write a short guide to the GitHub repo {owner}/{repo}.

Use only what these files say. Never guess, and never use anything you remember about
this project from elsewhere. Keep every part short.

how_to_run, tech_stack, start_here and files_read are lists of strings, never a bare
string. If the files do not say how to run it, how_to_run is exactly ["not found"].

{contents}"""


def _text(blocks) -> str:
    """MCP tools answer with content blocks. Join them into plain text."""
    if isinstance(blocks, str):
        return blocks
    return "".join(block.get("text", "") for block in blocks if isinstance(block, dict))


def _paths(blocks) -> list[str]:
    """list_files answers with one block per path."""
    if isinstance(blocks, str):
        return [line for line in blocks.splitlines() if line.strip()]
    return [block["text"] for block in blocks if isinstance(block, dict) and block.get("text")]


def enforce_limit(wanted: list[str], available: list[str]) -> list[str]:
    """Cut the model's choice down to files that really exist, at most MAX_FILES_TO_READ.

    The limit lives here, in code, rather than only being asked for in a prompt. This
    also drops any path the model invented, so read_file is never called on a guess.
    """
    real = set(available)
    chosen: list[str] = []

    for path in wanted:
        if path in real and path not in chosen:
            chosen.append(path)
        if len(chosen) == MAX_FILES_TO_READ:
            break

    return chosen


def build_graph(tools: dict):
    """Build the four-step graph. `tools` holds the MCP tools by name."""
    model = ChatGroq(model=GROQ_MODEL, temperature=0)

    async def list_files(state: State) -> dict:
        say = get_stream_writer()
        say({"status": f"Listing the files in {state['owner']}/{state['repo']}..."})

        answer = await tools["list_files"].ainvoke(
            {"owner": state["owner"], "repo": state["repo"]}
        )
        files = _paths(answer)

        log.info("list_files -> %d paths", len(files))
        say({"status": f"Found {len(files)} files. Choosing which to read..."})
        return {"files": files}

    async def pick_files(state: State) -> dict:
        wanted = await model.with_structured_output(
            FileChoice, method="json_schema", strict=True
        ).ainvoke(
            PICK_PROMPT.format(limit=MAX_FILES_TO_READ, files="\n".join(state["files"]))
        )

        chosen = enforce_limit(wanted.paths, state["files"])
        if not chosen:
            raise RuntimeError("The model picked no file that exists in this repo.")

        log.info("picked %d files: %s", len(chosen), chosen)
        return {"chosen": chosen}

    async def read_files(state: State) -> dict:
        say = get_stream_writer()
        contents: dict[str, str] = {}

        for number, path in enumerate(state["chosen"], start=1):
            say({"status": f"Reading {path} ({number} of {len(state['chosen'])})"})
            answer = await tools["read_file"].ainvoke(
                {"owner": state["owner"], "repo": state["repo"], "path": path}
            )
            contents[path] = _text(answer)
            log.info("read_file %s -> %d chars", path, len(contents[path]))

        return {"contents": contents}

    async def write_guide(state: State) -> dict:
        say = get_stream_writer()
        say({"status": "Writing the guide..."})

        joined = "\n\n".join(
            f"--- {path} ---\n{text}" for path, text in state["contents"].items()
        )
        guide = await model.with_structured_output(RepoGuide, method="json_schema", strict=True).ainvoke(
            WRITE_PROMPT.format(owner=state["owner"], repo=state["repo"], contents=joined)
        )

        # The agent is told to report what it read, so take it from what we actually read.
        guide.files_read = list(state["contents"])
        log.info("guide ready from %d files", len(guide.files_read))
        return {"guide": guide}

    builder = StateGraph(State)
    builder.add_node("list_files", list_files)
    builder.add_node("pick_files", pick_files)
    builder.add_node("read_files", read_files)
    builder.add_node("write_guide", write_guide)

    builder.add_edge(START, "list_files")
    builder.add_edge("list_files", "pick_files")
    builder.add_edge("pick_files", "read_files")
    builder.add_edge("read_files", "write_guide")
    builder.add_edge("write_guide", END)

    return builder.compile()


async def explain_repo(owner: str, repo: str) -> RepoGuide:
    """Read owner/repo through the MCP server and return the guide."""
    async with MCPAdapter(MCP_URL) as adapter:
        tools = {tool.name: tool for tool in await adapter.list_tools()}
        graph = build_graph(tools)
        final = await _run_once_more_on_rate_limit(graph, owner, repo)

    return final["guide"]


async def explain_repo_steps(owner: str, repo: str):
    """The same work, reporting each step: ("status", text), then ("guide", RepoGuide)."""
    log.info("Explaining %s/%s", owner, repo)
    yield "status", "Connecting to the MCP server..."

    async with MCPAdapter(MCP_URL) as adapter:
        tools = {tool.name: tool for tool in await adapter.list_tools()}
        graph = build_graph(tools)

        guide = None
        async for kind, data in graph.astream(
            {"owner": owner, "repo": repo},
            stream_mode=["custom", "updates"],
        ):
            if kind == "custom":
                yield "status", data["status"]
            elif kind == "updates":
                for step in data.values():
                    if step and step.get("guide") is not None:
                        guide = step["guide"]

    if guide is None:
        raise RuntimeError("The graph finished without producing a guide.")

    yield "guide", guide


async def _run_once_more_on_rate_limit(graph, owner: str, repo: str) -> dict:
    """Run the graph. If Groq says rate limit, wait 20 seconds and try once more."""
    for attempt in (1, 2):
        try:
            return await graph.ainvoke({"owner": owner, "repo": repo})
        except Exception as error:
            if attempt == 2 or "rate limit" not in str(error).lower():
                raise
            print("Groq rate limit. Waiting 20 seconds, then trying once more.", file=sys.stderr)
            await asyncio.sleep(20)
    raise RuntimeError("unreachable")


def main() -> None:
    if len(sys.argv) != 2:
        print("usage: python graph.py https://github.com/owner/repo", file=sys.stderr)
        raise SystemExit(2)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    owner, repo = parse_repo_url(sys.argv[1])
    guide = asyncio.run(explain_repo(owner, repo))
    print(guide.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
