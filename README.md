<div align="center">

<img src="docs/assets/underdoc-header.png" alt="the underdoc." width="520">

Turns an approved post idea into a Substack draft in my voice that invents nothing.

[![CI](https://img.shields.io/github/actions/workflow/status/ricardoherediaj/underdoc/ci.yml?branch=main&style=flat-square&color=black)](https://github.com/ricardoherediaj/underdoc/actions/workflows/ci.yml)
![Python 3.14](https://img.shields.io/badge/python-3.14-black?style=flat-square)
[![License: MIT](https://img.shields.io/badge/license-MIT-black?style=flat-square)](LICENSE)

</div>

```mermaid
flowchart LR
    idea[Idea I approved] --> nova[Nova<br/>research.md<br/>one source per claim]
    nova --> proposal[Angle and structure]
    proposal --> approve{I approve<br/>MCP elicitation}
    approve -- revise --> proposal
    approve -- approved --> brown[Brown<br/>writes and reviews]
    voice[Voice rules and gates] -.-> brown
    brown --> draft[Substack draft]
    draft --> publish[I publish by hand]
```

## How it works

1. `post_angle_and_structure` loads the voice rules and the bucket's structure reference into the client LLM and starts the chain.
2. `interview_author` takes what my note already says and asks me, through MCP elicitation, only for what is missing: at most three questions. My answers are saved word for word.
3. The client LLM proposes an angle and a structure from my answers, and `approve_angle_and_structure` sends them to me the same way. Only `approved` lets the chain continue.
4. `write_brief` fills Brown's brief with the approved structure and my saved answers, which the client LLM cannot rewrite.
5. Brown writes the draft with the voice rules, and the gates in `voice/checks/check.py` check it: eight deterministic rules, stdlib only.
6. `create_substack_draft` uploads every image the body references and creates the draft. There is no publish method.

## What it does

- I pick the idea and write the brief: the angle, the structure and the sources.
- Nova researches it and writes `research.md`, with a source for every claim.
- I approve the angle and the structure in my MCP client before a paragraph exists.
- Brown writes and reviews the draft against the voice rules in `voice/`.
- The server uploads the images and creates the Substack draft. Publishing stays manual.

## Project Overview

I write The Underdoc, a newsletter about AI engineering, data and changing careers into tech. The posts have to sound like me, and a generic model does not sound like anyone. Underdoc is the writing system I built for myself, and it is also my capstone for the Agentic AI Engineering course (Part 4 certification).

The server, the 42 voice resources, the approval prompt, the Substack draft tool, Descope auth and the Cloud Run deployment are built and tested. Nobody has run a full post through the chain in an interactive client yet, and the Substack cookie has not been tried from the cloud. Evals and Opik tracing are planned. The list with commands and evidence is in [feature_list.json](feature_list.json).

## Architecture & System Design

Underdoc is three agent systems and one shared source of truth for the voice. The diagram style, its spec format and the command that regenerates the architecture image are in [docs/diagrams.md](docs/diagrams.md).

<div align="center">

<img src="docs/assets/underdoc-architecture.png" alt="The architecture of the Underdoc writing system" width="900">

</div>

The seven numbered steps in the diagram are the path the prose below describes: I write the brief, Nova researches it, the server proposes an angle and a structure, I approve them, Brown writes and reviews, the server creates the draft, and I publish by hand.

Nova (`packages/nova`) is the research agent, a FastMCP server imported from the course with git subtree. Its loop lives in `packages/nova/src/tools`: it turns a topic into search queries, runs web and Perplexity research, scrapes and cleans the sources, selects what to keep, processes GitHub repositories and YouTube transcripts, extracts the guideline URLs and writes `research.md`. Routers split tools, resources, prompts, downloads and UI routes. Research state is stored in Postgres through SQLAlchemy and Alembic, and the server supports Descope auth and Docker for deployment. I extend Nova and never rewrite it: `process_local_build` is a new tool that copies a local repo's README, its `docs/build-log/` and its git log (or its file tree when it has no docs) into the research, and every excerpt cites its file and lines or its commit. It reads committed files only and stays off until `LOCAL_BUILD_ROOT` is set, so a public server never reads its own disk.

Brown (`packages/brown`) is the writing workflow, a LangGraph system also imported with git subtree. Its graphs are `generate_article`, `edit_article` and `edit_selected_text`, and nodes such as the writer, the reviewer and the media generator form an evaluator-optimizer loop. `brown.mcp.server` exposes the same workflows over MCP. Brown reads its profile and its slop gate from `voice/`, so the canonical voice is an input, not a copy.

The Underdoc server (root `src/`) is the capstone FastMCP server and the part that ties the other two together. `src/server.py` builds the app, resolves transport, host and port from flags, environment and defaults, and registers three routers: resources, prompts and tools. The resources router turns every voice file into a `FileResource` and adds a `voice://corpus` index. The prompts router registers `post_angle_and_structure`. The tools router registers `interview_author`, `approve_angle_and_structure`, `write_brief` and `create_substack_draft`. `src/config/settings.py` is pydantic-settings reading `ENV_FILE_PATH`, with the API keys and the Substack cookie held as `SecretStr`.

`voice/` is the single source of truth for how the posts sound: `SKILL.md`, 13 reference files, the 26-post corpus, the brief template and `checks/check.py`, a stdlib-only gate suite with eight gates. Everything that writes, reviews or judges a draft reads from here.

The design choice is the same everywhere. I stay on the two decisions that matter, what the post argues and whether it goes out, and the machines handle everything between them under rules that can be checked.

## Project Structure

```
underdoc/
├── src/                    # FastMCP server: server, routers, tools, prompts, resources
├── packages/               # nova research agent and brown writing workflow (git subtrees)
├── voice/                  # skill rules, gates and brief template
├── docs/                   # capstone plan, ADRs, harness notes, MCP API
├── tests/ scripts/         # pytest suite and harness checks
├── .github/ .cursor/       # CI and the MCP client config
├── feature_list.json       # features, verification and evidence
├── Dockerfile init.sh      # container image and baseline script
└── Makefile                # `make help` lists every command
```

## Stack

| Layer | What it is |
| --- | --- |
| FastMCP | The `src/` server: the voice resources, the prompt and the tools. |
| LangGraph | Brown's writing workflow: generate, edit and selected-text graphs. |
| uv and Python 3.14 | One workspace, one lockfile, Python 3.14.0 from `.python-version`. |
| Postgres | Nova's research state, through SQLAlchemy and Alembic. |
| ruff, pre-commit, Docker | Lint, format and the container image. CI runs ruff. |
| Voice gate suite | `voice/checks/check.py`, eight deterministic checks, stdlib only. |
| MCP client | Cursor or Claude Code, from the configs in the repo. |

## Features

- Research: [packages/nova](packages/nova) turns the brief into `research.md` with a source per claim.
- Writing: [packages/brown](packages/brown) writes, reviews and edits the draft with the voice rules.
- Gates: [voice/checks/check.py](voice/checks/check.py) runs the eight deterministic checks on a draft.
- Server: [src/server.py](src/server.py) serves the prompt, the tools and the 42 resources over stdio or HTTP.
- Interview: [src/tools/interview.py](src/tools/interview.py) collects my words and writes the brief from them.
- Approval: [src/tools/approval.py](src/tools/approval.py) asks me to approve the angle and structure.
- Substack: [src/tools/substack_draft.py](src/tools/substack_draft.py) uploads images and creates a draft, never a post.

### Mandatory

| Item | Where | State |
| --- | --- | --- |
| FastMCP Python server | `src/server.py` | done |
| Organized `src/` layout explained in the README | this file, Project Structure | done |
| Public GitHub repository | `ricardoherediaj/underdoc` | done |
| uv project on Python 3.14 | `.python-version` | done, 3.14.0 |
| `.env.sample` with no secrets | `.env.sample` | done |
| Cursor MCP config | `.cursor/mcp.json` | done, runs `src.server` |
| Settings read `ENV_FILE_PATH` | `src/config/settings.py` | done |
| README template filled | this file | done, checked by `make cert-check` |
| At least one meaningful tool | `src/tools/substack_draft.py` | done (s3-004), a real Substack draft was created |
| MCP prompt chaining tools with a human approval step | `src/prompts/post_angle_prompt.py`, `src/tools/approval.py` | built and tested, manual run pending (s3-003) |

### Custom

The course asks for at least four. Every item has its feature id and evidence in [feature_list.json](feature_list.json).

| Feature | Where | State |
| --- | --- | --- |
| MCP resources | `src/resources/voice.py` | done (s3-002) |
| Custom domain data | `voice/corpus/`, `voice/analysis/` | done (s3-002) |
| Code quality: ruff, pre-commit, Docker | `.pre-commit-config.yaml`, `Dockerfile` | done (s4-001) |
| Human approval, workflow patterns, CAG | `src/tools/approval.py`, `src/prompts/post_angle_prompt.py` | built, manual run pending (s3-003) |
| Third-party API | `src/tools/substack_draft.py` | done (s3-004) |
| Observability (Opik) | `src/utils/observability.py`, Brown and Nova tracers | done (s3-006), one project `underdoc` |
| Evals | `packages/brown` evals | planned (s3-007) |
| Cloud deployment | `.github/workflows/deploy.yml`, `Dockerfile` | done (s4-003) |
| MCP server auth | `src/server.py`, `docs/runbooks/cloud-run.md` | done (s4-002), Descope gate on Cloud Run |

## Setup Instructions

You need git, [uv](https://docs.astral.sh/uv/) and GNU Make. uv installs Python 3.14 from `.python-version` when the machine does not have it. Node is needed only for `make inspect`. This is a uv workspace, so `uv sync --all-packages` installs the root server and both packages.

```bash
git clone https://github.com/ricardoherediaj/underdoc.git
cd underdoc
uv sync --all-packages
cp .env.sample .env   # then fill in the values
./init.sh
make help
```

`./init.sh` runs the baseline: the feature-list check, ruff, the root tests, Nova, the voice gate tests, Brown and the certification report. `./init.sh --quick` skips the sync.

## Environment Variables

`.env.sample` documents the variables and holds fake values only. Copy it to `.env`, which is gitignored, and fill in the real ones.

| Variable | Required | What it is |
| --- | --- | --- |
| `ENV_FILE_PATH` | yes | Path to the env file the settings load. Both MCP configs set it. |
| `UNDERDOC_HARNESS_PATH` | yes | Absolute path to `voice/`. `init.sh` sets it to `./voice` when unset. |
| `OPENCODE_API_KEY` | yes | OpenCode Go key for Brown's writer, reviewer and judges. |
| `SUBSTACK_PUBLICATION_URL` | no | Publication URL, needed only by the draft tool. |
| `SUBSTACK_SESSION_TOKEN` | no | Substack session cookie, needed only by the draft tool. |
| `SUBSTACK_USER_ID` | no | Numeric Substack user id, same purpose. |
| `OPIK_API_KEY`, `OPIK_WORKSPACE` | no | Opik tracing and evals. |

Nova keeps its own `.env.example` for running it standalone, with its model and search providers and Postgres. Never commit a real key.

## Running the Server

```bash
uv run python -m src.server                          # stdio, the default
uv run python -m src.server --transport http         # HTTP on http://127.0.0.1:8000
make run                                             # the stdio start, needs a local .env
make inspect                                         # open it in the MCP Inspector
```

Transport, host and port come from flags, then environment, then defaults: `UNDERDOC_TRANSPORT` (default `stdio`), `UNDERDOC_HOST` (default `127.0.0.1`) and `UNDERDOC_PORT`, falling back to `PORT`, default `8000`. Over stdio the server prints the FastMCP banner and exits cleanly on EOF. The Docker image serves HTTP on `0.0.0.0` and takes the port from `PORT`, so the same image runs on Cloud Run or any Docker host.

```bash
docker build -t underdoc-mcp .
docker run --rm -p 8080:8080 -e PORT=8080 underdoc-mcp
```

## Connecting from an MCP Client

The repo ships two configs: `.cursor/mcp.json` for Cursor and `.mcp.json` for Claude Code, which also starts Brown's server. Both run `uv run python -m src.server` over stdio with `ENV_FILE_PATH` pointing at the repo's `.env`. Copy the Cursor file if your client asks for JSON. The same config with absolute paths:

```json
{
  "mcpServers": {
    "underdoc": {
      "command": "uv",
      "args": ["run", "python", "-m", "src.server"],
      "cwd": "/absolute/path/to/underdoc",
      "env": {
        "ENV_FILE_PATH": "/absolute/path/to/underdoc/.env"
      }
    }
  }
}
```

Brown reads `packages/brown/configs/underdoc-luna.yaml` (GPT-6 Luna writes and edits); to fall back, set `CONFIG_FILE` in `.mcp.json` to `configs/underdoc-fallback.yaml` (DeepSeek V4 Pro) or `configs/underdoc-glm.yaml` and restart the server.

The prompt, the tools and their parameters are in [docs/mcp-api.md](docs/mcp-api.md). Start with `post_angle_and_structure`, which takes the post idea and stops for my approval before anything is written.

## Testing

```bash
uv run pytest -q      # root suite: server, tools, prompts, resources, settings, scripts
./init.sh --quick     # the full baseline, including Nova, the voice gates and Brown
make cert-check       # the strict Part 4 certification report
```

Each package keeps its own suite: `tests/`, `packages/nova/tests`, `voice/tests` and `packages/brown/tests`. The Substack and approval tests run offline, with a fake Substack client and FastMCP's in-memory client standing in for the network and the human. CI runs the same checks on GitHub Actions.

## License

MIT. See [LICENSE](LICENSE).
