# Explain This Repo

Paste a public GitHub repo URL on a web page and an AI agent reads the important files and
writes you a short guide to the project. Nothing is saved: every answer is built fresh.

## How it works

```mermaid
flowchart LR
  Page[React page] -->|POST repo_url| API[FastAPI]
  API --> L

  subgraph Graph["LangGraph &mdash; backend/graph.py"]
    L[list_files] --> P[pick_files]
    P --> R[read_files]
    R --> W[write_guide]
  end

  L -. list_files .-> MCP[MCP server]
  R -. read_file .-> MCP
  MCP --> GH[(GitHub API)]

  P -. "which files?" .-> Groq{{ChatGroq}}
  W -. "write the guide" .-> Groq

  W -->|RepoGuide| API
  API -.->|live progress| Page

  style P fill:#fff3cd,stroke:#d9a406
  style W fill:#fff3cd,stroke:#d9a406
```

The two shaded nodes are the only ones that call the model. The other two are plain Python.

1. The page sends the URL to FastAPI, which checks its shape and rejects a bad one with a
   422 before any work starts.
2. **`list_files`** asks the MCP server for the repo's file paths, filtered and capped at 300.
   No model call.
3. **`pick_files`** asks the model which files matter. `enforce_limit` then cuts that answer
   down to at most 6 paths that really exist in the repo.
4. **`read_files`** reads each chosen file through the MCP server, 3,000 characters each.
   No model call.
5. **`write_guide`** asks the model for the guide, validated against the `RepoGuide` model.
6. Every step is sent to the page as it happens, so you can watch it work. The guide arrives
   last.

One request costs **two** calls to Groq, whichever repo you point it at.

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

## Two implementations: the agent loop, and the graph

The same job is done twice in this repo, and both work. The API uses the graph; swap one
import in `main.py` to use the other.

**`agent.py` — `create_agent`.** The model drives. It is given both tools and decides for
itself what to call and when to stop. The six-file limit is a line in the system prompt.

**`graph.py` — an explicit LangGraph `StateGraph`.** Four nodes, in a fixed order:

```
START -> list_files -> pick_files -> read_files -> write_guide -> END
```

Only two of those ask the model anything. `pick_files` asks which files matter, and
`write_guide` writes the guide. Listing and reading are ordinary Python.

### Why the graph is better here

Measured on `pallets/itsdangerous`, the same repo, back to back:

| | `agent.py` | `graph.py` |
| --- | --- | --- |
| Calls to Groq | **7** | **2** |
| Time | 36s | **11s** |
| Six-file limit | asked for in the prompt | enforced in code |
| Invented file paths | would be read | dropped before reading |

The seven calls are the whole story. `create_agent` goes back to the model after *every
single file*, just to ask what to do next — and each of those calls resends the entire
conversation so far, which is why the free plan's 8K tokens a minute kept being hit. The
graph already knows what comes after reading a file: another file, then the guide. So it
does not need to ask.

### What "enforced in code" buys

`pick_files` gets a list of paths back from the model, and then `enforce_limit` decides what
actually happens:

```python
def enforce_limit(wanted: list[str], available: list[str]) -> list[str]:
    real = set(available)
    chosen: list[str] = []
    for path in wanted:
        if path in real and path not in chosen:
            chosen.append(path)
        if len(chosen) == MAX_FILES_TO_READ:
            break
    return chosen
```

Three guarantees the prompt could only ask for politely:

- **Never more than six files.** Not "usually six".
- **Never a file that does not exist.** If the model invents `src/main.py` in a repo that has
  no such file, it is dropped before `read_file` is ever called.
- **An invented path does not use up one of the six slots.** Tested explicitly.

It also makes the progress message honest. The agent version could only say "Reading
README.md (1 of up to 6)", because nothing knew how many files were coming. The graph says
"(1 of 6)", because the count was decided before any reading started.

### What it costs

The model no longer chooses to stop early, or to go back and read a seventh file after
seeing something surprising. For this task that freedom was never used well — it mostly
produced extra round-trips. On a task where the next step genuinely depends on what the last
step found, `create_agent` would be the right choice. That is the real trade: a graph is
better when you already know the shape of the work.

## What happens when you press Explain, in detail

Here is one whole request, from the click to the guide on screen. Three processes are
involved, and they only ever talk over HTTP.

**1. The page collects the URL.** `App.jsx` keeps four pieces of state: the URL you typed,
whether a request is in flight, the latest status line, and the finished guide. Pressing
**Explain** calls `handleExplain`, which clears any old guide and error first, so you are never
looking at a stale answer while a new one loads.

**2. `api.js` posts it to the backend.** It sends `{"repo_url": "..."}` to
`http://localhost:8000/api/explain/stream`. This is the only place in the frontend that knows a
backend exists.

**3. FastAPI checks the URL before doing any work.** `ExplainRequest` in `schemas.py` has a
`field_validator` that runs `parse_repo_url`. That function is one regular expression,
`^https://github\.com/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)/?$`. If the URL does not match,
Pydantic raises, FastAPI turns that into a **422** automatically, and nothing else runs. No
model is called and no GitHub request is made, so a typo costs nothing.

**4. The backend connects to the MCP server.** `explain_repo_steps` in `agent.py` opens an
`MCPAdapter` pointed at `http://localhost:8001/mcp` and calls `list_tools()`. The MCP server
replies with its two tools and their JSON schemas, and `MCPAdapter` converts each one into a
LangChain `StructuredTool`. This is the step that keeps the backend clean: `agent.py` never
imports `httpx` and never mentions GitHub. It just receives two callable tools.

**5. The agent is built.** `_build_agent` creates `ChatGroq(model=GROQ_MODEL, temperature=0)` —
temperature 0 so the same repo gives a stable answer — and hands it to `create_agent` with the
two tools, the system prompt, and `response_format=ToolStrategy(RepoGuide)`. At this point the
model has **three** things it can call: `list_files`, `read_file`, and the `RepoGuide` schema
itself.

**6. The agent loop runs.** Instead of `ainvoke`, the streaming path uses `astream_events`,
which emits an event for everything the agent does. The loop goes:

- the model reads the system prompt and decides to call `list_files`
- the MCP server fetches the repo's default branch, then its whole file tree in one call, filters
  it, and returns up to 300 paths
- the model reads that list and picks files by name — `README.md`, the dependency file, the
  entry point, a few core modules
- it calls `read_file` on each, one at a time, getting the first 3,000 characters of each
- after at most 6 files, it calls the `RepoGuide` schema with its answer

**7. Each step is reported as it happens.** The backend watches for `on_tool_start` events,
which carry the tool's name and its real arguments — including the exact path being read. It
turns each into a line of text and sends it as a server-sent event:

```
data: {"status": "Reading src/itsdangerous/signer.py (5 of up to 6)"}
```

`api.js` reads the response as a stream rather than waiting for it to finish, splits it on blank
lines, and calls `onStatus` for each one. That is why the page can say what it is doing right
now instead of just spinning.

**8. The guide comes back validated.** Because `RepoGuide` was given as the response format,
LangChain validates the model's answer against the Pydantic model before handing it over. If a
field is missing or the wrong type, it fails there rather than reaching the page. The backend
sends it as a final event, `{"guide": {...}}`, and `App.jsx` renders it.

**9. Nothing is stored.** No database, no cache, no session. Ask twice and it does the work
twice.

### Why the limits are what they are

| Limit | Value | Reason |
| --- | --- | --- |
| Files listed | 300 | A big repo has thousands of paths. The whole list goes into the prompt, so it has to be capped. |
| Files read | 6 | Each file costs up to 3,000 characters of prompt. Six is enough to understand a repo. |
| Characters per file | 3,000 | Groq's free plan allows about 8K tokens a minute. This is the single biggest lever on staying under it. |
| Temperature | 0 | Same repo, same answer. Useful when demoing. |

The skip list matters more than it looks. Measured on `reduxjs/redux`: the raw tree has **400**
files, of which **68** are images and **9** are lock files. Filtering those out and dropping
`node_modules`, `dist`, `vendor` and `.git` is the difference between a usable file list and one
that wastes the whole token budget on noise.

## How this was built, and what went wrong

Built in five steps, each one run and checked before starting the next, so that when something
broke it was obvious which part broke.

| Step | Built | Proven by |
| --- | --- | --- |
| 1 | MCP server | A script listed and read files from `pallets/flask` over MCP |
| 2 | The agent, from the terminal | `python agent.py <url>` printed a real guide |
| 3 | The API and the tests | `POST /api/explain` returned 200; `pytest` passed |
| 4 | The React page | A guide rendered in the browser |
| 5 | This README | Three terminals, from scratch |

Everything was checked against the current official docs before being written, not from memory.
That caught three breaking changes straight away.

### Problem 1: the library had been renamed

The MCP Python SDK is at 2.x, where `FastMCP` is now `MCPServer`, and the transport settings
moved off the constructor onto `run()` — `MCPServer("x", port=8001)` is a `TypeError`. The
response fields are snake_case now too, so the first client script failed with:

```
AttributeError: 'Tool' object has no attribute 'inputSchema'. Did you mean: 'input_schema'?
```

**Lesson:** half the published examples for this SDK are for 1.x. Check the installed version's
own source, not a blog post.

### Problem 2: tool errors were being swallowed

Asking for a repo that does not exist returned this, and nothing more:

```
Error executing tool list_files
```

The reason the message was missing turned out to be deliberate. The SDK treats any unexpected
exception as a crash and hides its text from the client, so a bug can't leak internals to a
model. A failure you *expect* has to say so by raising `ToolError`:

```python
raise ToolError(f"Repo not found: {owner}/{repo}")
```

With that change the agent sees `Repo not found: pallets/does-not-exist-xyz` and can act on it.

### Problem 3: Groq refused the structured output

This is the real one. The obvious code — passing the Pydantic model straight in as
`response_format=RepoGuide` — failed on the very first run with a live key:

```
groq.BadRequestError: Error code: 400 - {'error': {'message':
'json mode cannot be combined with tool/function calling',
'type': 'invalid_request_error', 'param': 'response_format'}}
```

What happened: when you hand `create_agent` a bare schema, LangChain picks a strategy for you.
Groq advertises native JSON mode, so LangChain chose `ProviderStrategy`, which switches the API
into JSON mode. But this agent must also call `list_files` and `read_file`, and Groq will not
run JSON mode and tool calling in the same request. The two requirements are mutually exclusive
on this provider.

The fix is to ask for the structured output as a tool call instead, so everything travels the
same channel:

```python
response_format=ToolStrategy(RepoGuide)
```

**Lesson, and the useful thing to understand here:** the automatic strategy is chosen from what
the *provider* supports, not from what your *agent* needs. Any agent that has tools **and**
structured output on a provider whose JSON mode excludes tool calling will hit this. It is the
clearest reason `ToolStrategy` and `ProviderStrategy` exist as separate things.

### Problem 4: it worked, then crashed on `print`

The very next run produced a correct guide and then died:

```
UnicodeEncodeError: 'charmap' codec can't encode character '\u2011' in position 889
```

The agent had done its job perfectly. The guide described Flask's `__init__.py` as "Public API
re‑exports" using a non-breaking hyphen, and the Windows console's default code page cannot
print it. Nothing was wrong with the code — only with the terminal. Fixed by setting
`PYTHONIOENCODING=utf-8` for that command rather than changing the program, since the API and
the web page were never affected: JSON over HTTP is always UTF-8.

**Lesson:** read the traceback's last frame before changing anything. This one pointed at
`print`, not at the agent.

### Problem 5: the rate limit was real, and invisible

Adding console logging immediately showed something that had been happening unseen:

```
16:50:40  POST https://api.groq.com/... "HTTP/1.1 429 Too Many Requests"
16:50:40  Retrying request to /openai/v1/chat/completions in 4.000000 seconds
16:50:45  POST https://api.groq.com/... "HTTP/1.1 200 OK"
```

The free plan's limit is being hit on ordinary runs, and the Groq SDK quietly retries before the
app's own 20-second retry ever fires. Without logs this only looked like "it's a bit slow".

**Lesson:** a slow request and a silently-retried request look identical from the outside. Log
the boundaries you don't control.

### Problem 6: the model answered in prose instead of calling the tool

Rebuilding as a graph, the file-picking step used `with_structured_output(FileChoice)`, which
defaults to function calling. Groq rejected it:

```
groq.BadRequestError: Error code: 400 - {'error': {'message':
'Tool choice is required, but model did not call a tool',
'code': 'tool_use_failed', 'failed_generation':
'README.md\npyproject.toml\nsrc/itsdangerous/__init__.py\n...'}}
```

Look at `failed_generation`: the model had the right answer. It simply wrote the paths out as
text rather than putting them in a tool call, and a smaller model does that often when the
schema is as simple as "a list of strings".

Fixed with `method="json_schema"`, Groq's native structured output. Worth noting *why* that is
available here and was not available in `agent.py`: these nodes bind **no tools**, so there is
no JSON-mode-versus-tools conflict to run into. Splitting the work into nodes removed the
constraint that caused Problem 3.

### Problem 7: a valid JSON answer that was still the wrong shape

Then the writing step failed validation:

```
OutputParserException: Failed to parse RepoGuide from completion
  {... "how_to_run": "not found" ...}
Got: 1 validation error for RepoGuide
how_to_run
  Input should be a valid list [type=list_type, input_value='not found', input_type=str]
```

The model sent `"not found"` where the schema wants `["not found"]`. The JSON was valid; the
types were not. Fixed with `strict=True`, so Groq enforces the schema itself, plus a line in
the prompt saying which fields are lists.

**Lesson:** "structured output" is a spectrum. Function calling, JSON mode and strict JSON
schema give different guarantees, and the weaker ones still let a wrong-typed answer through.
Pydantic catching it is the safety net, not the mechanism.

### Decisions, and why

**The MCP server is a separate process, not a module.** Importing two functions would have been
less work. Keeping them behind MCP means the backend has no GitHub code at all, the same server
works unchanged in any other MCP client such as Claude Desktop, and swapping GitHub for GitLab
touches one file. That is the whole point of the project.

**The agent chooses the files; there is no hardcoded list.** Which files explain a repo depends
on the repo. Flask wants `pyproject.toml` and `src/flask/app.py`; Express wants `package.json`
and `lib/express.js`. A fixed list would need a rule per ecosystem. This was confirmed in
practice — the same unchanged code produced a Python stack for Flask and a Node stack for
Express.

**`MCPAdapter` instead of wrapping the tools by hand.** Hand-wrapping would have avoided one
dependency and cost about 25 lines of conversion code. The adapter is the documented path and
keeps `agent.py` small enough to read in one sitting. It is still beta, and it warns about that
on import, which is a fair trade here but would need thinking about in production.

**No 404 for a missing repo.** An earlier version checked GitHub from `main.py` before calling
the agent, purely so the API could return a clean 404. It worked, but it put GitHub knowledge
back into the backend and undid the separation above. It was removed deliberately. Now a missing
repo reaches the agent, `list_files` fails, the agent reads that failure as a tool result, and
the guide says "not found". The honest trade: a cleaner backend, a less precise status code.

**Streaming is a second endpoint, not a replacement.** `/api/explain` still returns a plain
`RepoGuide`, exactly as specified, and the tests cover it. `/api/explain/stream` was added
beside it. Rewriting the original would have broken its contract and its tests to serve a
feature the page alone needs.

**`how_to_run` is allowed to say "not found".** The agent reports `["not found"]` for libraries
like `requests` and `express`, and `["flask run"]` for Flask. At first this looked like a bug,
since Express's README does contain `npm install express`. Checking the actual bytes showed that
command sits at character 1,900 of the README, well inside the 3,000-character window — so the
agent read it and chose not to call it a *run* step, because a library is not something you run.
It is being conservative in the direction the prompt asks for: say "not found" rather than
guess. Left as is, on purpose.

### What changed from the original plan

| Planned | Final | Why |
| --- | --- | --- |
| `response_format=RepoGuide` | `response_format=ToolStrategy(RepoGuide)` | Groq rejects JSON mode alongside tools |
| `raise ValueError` in the tools | `raise ToolError` | Otherwise the message never reaches the agent |
| 404 when a repo is missing | No 404 | Keeping GitHub out of the backend was worth more |
| One endpoint | A streaming one beside it | A 90-second wait with no feedback looks broken |
| Tests for the parser and limits | Those, plus the endpoint and the limit | 30 tests became 41 |
| `create_agent` only | A LangGraph graph beside it, used by default | 7 model calls became 2 |

### How long it actually takes

Using the graph, which is what the API runs:

| Repo | Files after filtering | Time | Groq calls |
| --- | --- | --- | --- |
| `pallets/itsdangerous` | 47 | **11s** | 2 |
| `pallets/click` | 174 | **15s** | 2 |

The earlier `create_agent` version, for comparison:

| Repo | Time | Groq calls |
| --- | --- | --- |
| `pallets/itsdangerous` | 36s | 7 |
| `psf/requests` | 1m 31s | — |
| `pallets/flask` | 2m 34s | — |

Most of that is the model thinking between six sequential tool calls, not network time. Smaller
repos are much faster, which is why `itsdangerous` is the one to demo.

## Files

```
mcp_server/server.py   two MCP tools: list_files and read_file
backend/agent.py       the create_agent version: the model drives the whole loop
backend/graph.py       the LangGraph version: four nodes, used by the API
backend/schemas.py     the request model, the RepoGuide model, the URL parser
backend/main.py        the FastAPI app and its one endpoint
backend/test_tools.py  41 tests: URL parser, file limits, the endpoint, the six-file cap
frontend/src/          the React page
```
