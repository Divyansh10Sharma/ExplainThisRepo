# Explain This Repo: Build Spec

## Goal
I paste a public GitHub repo URL on a web page. An AI agent reads the important files through MCP tools and returns a short guide to the repo. The page shows it. Nothing is saved.

I am learning LangChain, MCP and FastAPI. Keep every file small and simple enough that I can explain it in an interview.

**Not building:** database, login, Docker, history, private repos, chat, tests beyond one file, retries beyond the one below, or any extra layers or "future use" code.

## Rules for Claude Code
1. Build only what is in this spec. If something seems missing, ask me. Do not add it.
2. Before coding, check the current official docs for `langchain` (`create_agent`, structured output, MCP support), `langchain-groq`, the MCP Python SDK and FastAPI. Show me the links. Do not code these APIs from memory.
3. Build one step at a time. After each step: run it, show me it works, explain it in simple words, then stop and wait for my OK.
4. Use only these packages: `fastapi`, `uvicorn`, `langchain`, `langchain-groq`, the MCP package, `httpx`, `python-dotenv`, `pytest`, and React + Vite. Ask before adding anything else. Pin versions.
5. Never commit `.env`. Never make up output.

## Folder structure
```
.env.example  .gitignore  README.md  SPEC.md
backend/
  requirements.txt
  main.py        FastAPI app, one endpoint
  agent.py       ChatGroq + create_agent + MCP tools + system prompt
  schemas.py     Pydantic models for the request and the guide
  test_tools.py  tests the URL parser and the file limits
mcp_server/
  server.py      MCP server with 2 tools that call the GitHub API
frontend/
  package.json  vite.config.js  index.html
  src/main.jsx  src/App.jsx  src/api.js  src/App.css
  src/components/RepoForm.jsx  src/components/RepoGuide.jsx
```

## How it works
```mermaid
flowchart LR
  A[React page] -->|POST repo_url| B[FastAPI]
  B --> C[LangChain agent with ChatGroq]
  C -->|list_files, read_file| D[MCP server]
  D --> E[GitHub API]
  C -->|guide| B --> A
```
1. The page sends the URL to FastAPI.
2. FastAPI gives the agent the owner and repo name.
3. The agent calls `list_files`, picks up to 6 important files (README, dependency file, entry point, core modules) and calls `read_file` on each.
4. The agent returns the guide as structured output (the `RepoGuide` model).
5. FastAPI returns it and the page shows it.

## MCP server (`mcp_server/server.py`)
- `list_files(owner, repo)`: returns up to 300 file paths from the default branch. It skips folders like `node_modules`, `dist`, `vendor` and `.git`, plus lock files and images.
- `read_file(owner, repo, path)`: returns the first 3,000 characters of one text file.
- Runs on `http://localhost:8001/mcp` (Streamable HTTP).
- Uses `GITHUB_TOKEN` from `.env` if it is set, otherwise works without one (60 GitHub requests an hour).

## Agent (`backend/agent.py`)
- `ChatGroq(model=GROQ_MODEL, temperature=0)`, created the same way as in my example code.
- `create_agent(model, tools=<MCP tools>, system_prompt=..., response_format=RepoGuide)`.
- System prompt: read at most 6 files; use only what the files say; write "not found" instead of guessing; keep it short.
- Groq's free plan allows only about 8K tokens a minute, so the 6-file and 3,000-character limits matter. If Groq says "rate limit", wait 20 seconds and try once more.

## Guide format (`backend/schemas.py`)
```python
class KeyFile(BaseModel):
    path: str
    purpose: str            # one sentence

class RepoGuide(BaseModel):
    summary: str            # 2-3 sentences
    tech_stack: list[str]
    how_to_run: list[str]   # steps, or ["not found"]
    key_files: list[KeyFile]
    start_here: list[str]   # up to 3 paths
    files_read: list[str]
```

## API (`backend/main.py`)
`POST /api/explain` with `{"repo_url": "https://github.com/pallets/flask"}` returns a `RepoGuide`:
```json
{"summary": "Flask is a lightweight Python web framework.", "tech_stack": ["Python"],
 "how_to_run": ["pip install flask"], "key_files": [{"path": "src/flask/app.py", "purpose": "Defines the Flask app class."}],
 "start_here": ["README.md"], "files_read": ["README.md", "pyproject.toml", "src/flask/app.py"]}
```
Errors are `{"detail": "..."}`: 422 if the URL is not `https://github.com/owner/repo`, 404 if the repo is not found, 502 if Groq or GitHub fails. Allow CORS from `http://localhost:5173`.

## Frontend
- `RepoForm.jsx`: URL input and an "Explain" button. Disabled while loading.
- `RepoGuide.jsx`: shows each section of the guide, with file paths linked to GitHub.
- `App.jsx`: holds the state (loading, error, guide) and shows the two components.
- `api.js`: one `explainRepo(url)` function. Plain CSS, no UI library.

## .env.example
```
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-20b
GITHUB_TOKEN=
MCP_URL=http://localhost:8001/mcp
```

## Steps
| # | Build | Done when |
|---|---|---|
| 1 | MCP server | A short script lists and reads files from `pallets/flask` through MCP |
| 2 | Agent in `agent.py`, run from the terminal | `python agent.py https://github.com/pallets/flask` prints a guide |
| 3 | FastAPI endpoint and `test_tools.py` | `/docs` returns a guide, and `pytest` passes |
| 4 | React page | At `localhost:5173` I paste a URL and see the guide |
| 5 | README | Following it, I can run all 3 parts in 3 terminals |

## README
What it does (2 sentences), how to get a free Groq key and an optional GitHub token, the commands to start the MCP server, backend and frontend, the diagram above, and why it uses MCP and an agent.