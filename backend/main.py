"""FastAPI app with one endpoint: POST /api/explain."""

import json
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

# The graph in graph.py is the one the API uses. agent.py holds the earlier
# create_agent version, which still works: swap the import to compare them.
from graph import explain_repo, explain_repo_steps
from schemas import ExplainRequest, RepoGuide, parse_repo_url

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("explain")

app = FastAPI(title="Explain This Repo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["POST"],
    allow_headers=["*"],
)


@app.post("/api/explain", response_model=RepoGuide)
async def explain(request: ExplainRequest) -> RepoGuide:
    """Read the repo through the MCP tools and return a short guide."""
    owner, repo = parse_repo_url(request.repo_url)

    try:
        return await explain_repo(owner, repo)
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"The agent failed: {error}") from error


@app.post("/api/explain/stream")
async def explain_stream(request: ExplainRequest) -> StreamingResponse:
    """The same guide, but sending each step as it happens (server-sent events)."""
    owner, repo = parse_repo_url(request.repo_url)

    async def events():
        try:
            async for kind, payload in explain_repo_steps(owner, repo):
                if kind == "guide":
                    yield _sse({"guide": payload.model_dump()})
                else:
                    yield _sse({"status": payload})
        except Exception as error:
            log.error("Failed: %s", error)
            yield _sse({"error": f"The agent failed: {error}"})

    return StreamingResponse(events(), media_type="text/event-stream")


def _sse(payload: dict) -> str:
    """One server-sent event: a line of JSON, then a blank line."""
    return f"data: {json.dumps(payload)}\n\n"
