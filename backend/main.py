"""FastAPI app with one endpoint: POST /api/explain."""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from agent import explain_repo
from schemas import ExplainRequest, RepoGuide, parse_repo_url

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
