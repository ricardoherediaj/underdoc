# Underdoc

Turns an approved post idea into a Substack draft in Ricardo's voice that invents nothing. Capstone project for the Agentic AI Engineering course (Part 4 certification).

## Project Overview

Underdoc is the writing system for The Underdoc newsletter. It takes a topic Ricardo approves, researches it with Nova, writes it with Brown against a measured voice, and prepares the Substack draft through its own MCP server. It is a uv workspace on Python 3.14, published at [ricardoherediaj/underdoc](https://github.com/ricardoherediaj/underdoc).

The pipeline is the product:

1. Ricardo picks an idea and produces an article guideline: the brief with the angle, the structure and the sources.
2. Nova researches the brief and writes `research.md`, keeping a source for every claim.
3. Brown writes and reviews the draft with the voice rules and the deterministic gates in `voice/`.
4. The Underdoc MCP server exposes the voice as resources today; the human-in-the-loop prompt that approves the angle and structure as a diff, and the Substack draft with its images, are planned (s3-003 and s3-004). Publishing stays manual: the Substack tools will create drafts only.

Status: early. The workspace, the MCP server skeleton and the voice resources are in place. The HITL prompt, the Substack draft tool, auth, deployment, observability and evals are planned in [feature_list.json](feature_list.json).

### Working on this repo

Agents and contributors start from [AGENTS.md](AGENTS.md) (rules and session routine), then read [progress.md](progress.md) (current state and next step) and [feature_list.json](feature_list.json) (features, verification and evidence). `./init.sh` installs and runs the baseline verification; `make help` lists every command.

## Architecture & System Design

Underdoc is three cooperating agent systems plus one shared source of truth for the voice.

**Nova** (`packages/nova`) is the research agent, a FastMCP server imported from the course with git subtree. Its research loop lives in `src/tools`: it turns a topic into search queries, runs web and Perplexity research, scrapes and cleans the sources, selects what to keep, processes GitHub repositories and YouTube transcripts, extracts the guideline URLs and writes `research.md`. Routers split tools, resources, prompts, downloads and UI routes; research state is stored in Postgres through SQLAlchemy and Alembic, and the server supports Descope auth and Docker for deployment. Underdoc extends Nova and never rewrites it: the planned build-reading tool (s2-001) is a new tool that reads a repo's README, `docs/build-log/`, git log and tree and cites a source for every claim.

**Brown** (`packages/brown`) is the writing workflow, a LangGraph system also imported with git subtree. Its graphs are `generate_article`, `edit_article` and `edit_selected_text`; nodes such as the article writer, the reviewer and the media generator form an evaluator-optimizer loop, and `brown.mcp.server` exposes the same workflows over MCP. Brown reads its profiles and its slop gate from `voice/`, so the canonical voice is an input rather than a copy.

**The Underdoc MCP server** (root `src/`) is the capstone FastMCP server. `src/server.py` builds the app and registers three routers: tools, resources and prompts. Today the resources router turns every voice file into a `FileResource` and adds a `voice://corpus` index (42 resources); the tools and prompts routers register nothing yet, because the HITL prompt is s3-003 and the Substack tool is s3-004. `src/config/settings.py` is pydantic-settings reading `ENV_FILE_PATH`, with the API keys held as `SecretStr` so they never appear in a representation.

`voice/` is the single source of truth for how the posts sound: `SKILL.md`, 13 reference files, the 26-post corpus, the brief template in `pipeline/`, and `checks/check.py`, a stdlib-only gate suite. Everything that writes, reviews or judges reads from here, which is why the rules live in exactly one place.

What is planned: the HITL approval prompt (s3-003), Substack drafts with images (s3-004), the Mermaid black-and-white theme (s3-005), Opik observability (s3-006), offline evals (s3-007), section-survival metrics (s3-008), Descope auth (s4-002) and Cloud Run deployment (s4-003).

## Project Structure

`(planned: <id>)` marks something that does not exist yet; the id is its feature in `feature_list.json`.

```
underdoc/
├── src/                        # the capstone FastMCP server (course template layout)
│   ├── server.py               #   creates the FastMCP app and registers the routers
│   ├── routers/                #   tools.py, resources.py, prompts.py
│   ├── resources/voice.py      #   the voice files exposed as MCP resources
│   ├── config/settings.py      #   pydantic-settings, reads the env file from ENV_FILE_PATH
│   └── tools/ prompts/ app/ utils/
├── tests/                      # pytest suite for src/ and scripts/
├── scripts/                    # harness checks (feature list, certification) and the Stop hook
├── docs/
│   ├── product/                # capstone plan
│   ├── build-log/              # one ADR per decision
│   └── harness.md              # how the agent harness layers fit
├── packages/nova/              # research agent MCP server (course code, git subtree)
├── packages/brown/             # LangGraph writing workflow (course code, git subtree)
├── voice/                      # canonical voice: skill rules, gates, brief template, 26-post corpus
├── evals/                      # dataset, judges and metrics (planned: s3-007)
├── drafts/<slug>/              # per-post working files and snapshots (gitignored, created by the first post)
├── .github/workflows/          # CI on GitHub Actions; deployment planned (s4-003)
├── .cursor/mcp.json            # MCP client config for Cursor (.mcp.json for Claude Code)
├── .claude/settings.json       # Claude Code Stop hook
├── AGENTS.md                   # agent rules and session routine (CLAUDE.md imports it)
├── feature_list.json           # features, verification commands, status and evidence
├── progress.md                 # current verified state and session log
├── init.sh                     # install and baseline verification
└── Makefile                    # `make help` lists every command
```

It is a uv workspace: every folder under `packages/` is its own project, and all of them share one `uv.lock`.

## Features

Every feature has an id, a user-visible behavior, verification commands and recorded evidence in [feature_list.json](feature_list.json). The lists below cover the Part 4 certification.

### Mandatory

| Certification item | Status |
| --- | --- |
| FastMCP Python server | OK: the Underdoc server in root `src/` (s3-001) |
| Organized `src/` layout explained in the README | OK (s3-001) |
| Public GitHub repository | OK (cert-003) |
| uv project on Python 3.14 | OK: `.python-version` is 3.14.0 (cert-003) |
| `.env.sample` with no secrets | OK |
| Cursor MCP config | OK: `.cursor/mcp.json` runs `src.server` |
| Settings read `ENV_FILE_PATH` | OK: `src/config/settings.py` |
| README template fully filled | OK (cert-001) |
| At least one meaningful tool | Planned: Substack draft tool (s3-004) |
| MCP prompt chaining tools with a human approval step | Planned: HITL prompt (s3-003) |

### Custom

The course asks for at least 4 custom features. Two are passing today, both delivered by s3-002; the rest are planned and listed with their feature id.

Passing:

- MCP resources: the voice rules, references, corpus and brief template exposed as resources (s3-002).
- Custom domain data: the 26-post corpus and the voice analysis behind the gates (s3-002).

Planned:

- HITL generation-to-validation UX: approve the angle and structure as a diff (s3-003).
- Workflow patterns: sequential pipeline, evaluator-optimizer and conditional routing by post bucket (s3-003).
- CAG: the prompt loads the voice resources into context (s3-003).
- Third-party APIs: Substack draft creation with image upload (s3-004).
- Observability: Opik traces across Nova, Brown and Underdoc (s3-006).
- Evals: the labeled dataset with LLM judges (s3-007).
- Structured outputs: Pydantic models for judges and pipeline outputs (s3-007).
- Code quality: ruff, pre-commit and Docker (s4-001).
- Auth: Descope (s4-002).
- Cloud deployment: Cloud Run (s4-003).

## Setup Instructions

Prerequisites: git, [uv](https://docs.astral.sh/uv/) and GNU Make. uv installs Python 3.14 from `.python-version` when the machine does not have it. Node is needed only for `make inspect`.

```bash
git clone https://github.com/ricardoherediaj/underdoc.git
cd underdoc
uv sync --all-packages
cp .env.sample .env   # then fill in the values, see Environment Variables
./init.sh
make help
```

- `uv sync --all-packages` installs the root server and both workspace packages.
- `./init.sh` runs `uv sync` again and then the baseline: the feature-list check, ruff, the root pytest suite, Nova, the voice gate tests, Brown and the certification report. Use `./init.sh --quick` to skip `uv sync`.
- `make help` lists the available targets.

## Environment Variables

`.env.sample` documents the workspace variables. Copy it to `.env`, which is gitignored, and fill in the values.

| Variable | Required | What it is |
| --- | --- | --- |
| `ENV_FILE_PATH` | Required | Path to the env file that the settings load. It defaults to `.env` in the working directory, and both MCP client configs set it. |
| `UNDERDOC_HARNESS_PATH` | Required | Absolute path to this repo's `voice/` folder. The voice resources and Brown's slop gate read it; `init.sh` sets it to `./voice` when it is unset. |
| `OPENCODE_API_KEY` | Required | OpenCode Go key used by Brown's writer, reviewer and judges. |
| `OPIK_API_KEY` | Optional | Opik observability key, needed only for tracing and evals. |
| `OPIK_WORKSPACE` | Optional | Opik workspace for the same. |

`packages/nova` keeps its own `.env.example` for running Nova standalone (its model and search providers, and Postgres). Never commit a real key: `.env` stays local and only fake values live in `.env.sample`.

## Running the Server

```bash
uv run python -m src.server                          # stdio, the default
uv run python -m src.server --transport http         # HTTP on http://127.0.0.1:8000
uv run python -m src.server --transport http --host 0.0.0.0 --port 8080
make run                                            # the stdio start, needs a local .env
make inspect                                        # open the server in the MCP Inspector
```

Transport, host and port are flags first, then environment variables, then defaults:
`UNDERDOC_TRANSPORT` (default `stdio`), `UNDERDOC_HOST` (default `127.0.0.1`) and
`UNDERDOC_PORT` (falling back to `PORT`, default `8000`).

The same image serves HTTP for Cloud Run or any Docker host: the Dockerfile defaults to
HTTP on `0.0.0.0` and takes the port from `PORT`.

```bash
docker build -t underdoc-mcp .
docker run --rm -p 8080:8080 -e PORT=8080 underdoc-mcp   # MCP over HTTP at http://localhost:8080/mcp
```

The server prints the FastMCP banner and `Starting MCP server 'underdoc' with transport 'stdio'`. Over stdio it exits cleanly on EOF, for example with stdin from `/dev/null`.

## Connecting from an MCP Client

The repo ships two client configs: `.cursor/mcp.json` for Cursor and `.mcp.json` for Claude Code (which also starts Brown's MCP server). Cursor replaces `${workspaceFolder}` with the open project root. This is the real `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "underdoc": {
      "command": "uv",
      "args": ["run", "python", "-m", "src.server"],
      "cwd": "${workspaceFolder}",
      "env": {
        "ENV_FILE_PATH": "${workspaceFolder}/.env"
      }
    }
  }
}
```

For any other MCP client, start `uv run python -m src.server` over stdio with `ENV_FILE_PATH` pointing at the env file.

## Testing

```bash
uv run pytest -q      # root suite: server, voice resources, settings and harness scripts
./init.sh --quick     # the full baseline: root, Nova, voice gates, Brown and the certification report
make cert-check       # the strict Part 4 certification report
```

Each package keeps its own suite: the root `tests/`, `packages/nova/tests`, `voice/tests` (stdlib unittest for the gates) and `packages/brown/tests`. CI runs the same checks on GitHub Actions, so a green `./init.sh` locally and a green CI run mean the same thing.

## License

MIT. See [LICENSE](LICENSE).
