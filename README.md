# Explain This Repo

Paste a public GitHub repo URL on a web page and an AI agent reads the important files and
writes you a short guide to the project. Nothing is saved: every answer is built fresh.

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
3. The agent calls `list_files`, picks up to 6 important files (README, dependency file,
   entry point, core modules) and calls `read_file` on each.
4. The agent returns the guide as structured output (the `RepoGuide` model).
5. FastAPI returns it and the page shows it.

## Keys you need

**A Groq API key (required).** Sign in at [console.groq.com/keys](https://console.groq.com/keys)
and create one. The free plan is enough, but it allows only about 8K tokens a minute, which is
why the agent reads at most 6 files and 3,000 characters of each.

**A GitHub token (optional).** Without one, GitHub allows 60 requests an hour, which is fine for
trying a few repos. With one you get 5,000. Make a token with no scopes at all at
[github.com/settings/tokens](https://github.com/settings/tokens) — this only reads public repos.

Copy `.env.example` to `.env` and fill it in:

```
GROQ_API_KEY=your_key_here
GROQ_MODEL=openai/gpt-oss-20b
GITHUB_TOKEN=
MCP_URL=http://localhost:8001/mcp
```

`.env` is in `.gitignore`. Never commit it.

## Install

Python 3.11 or newer, and Node 20 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS or Linux: source .venv/bin/activate
pip install -r backend/requirements.txt

cd frontend
npm install
cd ..
```

## Run it: three terminals

**Terminal 1 — the MCP server**

```bash
.venv\Scripts\activate
python mcp_server/server.py
```

Serves two tools at `http://localhost:8001/mcp`.

**Terminal 2 — the backend**

```bash
.venv\Scripts\activate
cd backend
uvicorn main:app --reload
```

Serves `POST /api/explain` at `http://localhost:8000`, with interactive docs at
`http://localhost:8000/docs`.

**Terminal 3 — the page**

```bash
cd frontend
npm run dev
```

Open `http://localhost:5173`, paste a repo URL such as `https://github.com/pallets/flask`,
and press **Explain**.

## Trying the parts on their own

Run the agent straight from the terminal, without the API or the page. The MCP server in
terminal 1 must be running:

```bash
cd backend
python agent.py https://github.com/pallets/flask
```

On Windows, set the output encoding first, or printing the guide can fail with
`UnicodeEncodeError` when a repo's text contains a character the console's default code page
does not have:

```bash
set PYTHONIOENCODING=utf-8      # PowerShell: $env:PYTHONIOENCODING = "utf-8"
```

This affects only this terminal command. The API and the web page are unaffected, because JSON
over HTTP is always UTF-8.

Run the tests:

```bash
cd backend
pytest
```

They cover the repo URL parser and the MCP server's file limits. They need no API key.

## The API

`POST /api/explain`

```json
{ "repo_url": "https://github.com/pallets/flask" }
```

returns a `RepoGuide`:

```json
{
  "summary": "Flask is a lightweight Python web framework.",
  "tech_stack": ["Python"],
  "how_to_run": ["pip install flask"],
  "key_files": [{ "path": "src/flask/app.py", "purpose": "Defines the Flask app class." }],
  "start_here": ["README.md"],
  "files_read": ["README.md", "pyproject.toml", "src/flask/app.py"]
}
```

Errors come back as `{"detail": "..."}`:

| Status | When |
| --- | --- |
| 422 | The URL is not `https://github.com/owner/repo` |
| 502 | Groq or GitHub failed |

If GitHub does not have the repo, the backend does not check for that itself. The agent's
`list_files` call fails, the agent reads that failure as a tool result, and the guide comes back
saying "not found".

## Why MCP, and why an agent

**Why MCP.** The two tools that touch GitHub live in their own process behind a standard
protocol, so `backend/agent.py` never imports `httpx` or mentions the GitHub API. Swapping
GitHub for GitLab would mean editing one file in `mcp_server/` and nothing in the backend. The
same server would also work, unchanged, in any other MCP client such as Claude Desktop.

**Why an agent, and not a fixed script.** Which files explain a repo depends on the repo. A
Python library wants `pyproject.toml` and the package's `__init__.py`; a React app wants
`package.json` and `src/main.jsx`. A fixed script would need a rule for every ecosystem. The
agent sees the real file list and decides, then reads only what it chose. `response_format`
keeps that freedom from leaking out: however it got there, the answer always comes back in the
shape of `RepoGuide`, so the React page can rely on the fields.

## Files

```
mcp_server/server.py   two MCP tools: list_files and read_file
backend/agent.py       ChatGroq + create_agent + the MCP tools + the system prompt
backend/schemas.py     the request model, the RepoGuide model, the URL parser
backend/main.py        the FastAPI app and its one endpoint
backend/test_tools.py  tests for the URL parser and the file limits
frontend/src/          the React page
```
