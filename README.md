<div align="center">

# Underdoc

**An approved idea goes in. A Substack draft in my voice comes out, and it invents nothing.**

[![CI](https://github.com/ricardoherediaj/underdoc/actions/workflows/ci.yml/badge.svg)](https://github.com/ricardoherediaj/underdoc/actions/workflows/ci.yml)
![Python 3.14](https://img.shields.io/badge/python-3.14-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

## Project Overview

I write The Underdoc, a newsletter about AI engineering, data and changing careers into tech. Drafting a post used to take me most of a weekend: research, outline, a first draft that sounded like a chatbot, then an hour of rewriting it back into my own voice.

Underdoc is the system I built to cut that loop down. I pick the idea. Nova researches it and keeps a source for every claim. I approve the angle and the structure before a single paragraph exists. Brown writes the draft against rules measured from my 26 published posts, and the server drops the result into Substack as a draft. I still publish by hand. Nothing in this repo can press that button.

It is also my capstone for the Agentic AI Engineering course (Part 4 certification), so it doubles as a worked example of a FastMCP server with tools, resources and a human-in-the-loop prompt.

```mermaid
flowchart LR
    idea["Idea<br/>(I pick it)"] --> nova["Nova<br/>research.md, a source per claim"]
    nova --> propose["Angle + structure<br/>proposal"]
    propose --> approve{"I approve it<br/>(MCP elicitation)"}
    approve -- "revise: next one shown as a diff" --> propose
    approve -- approved --> brown["Brown<br/>writes and reviews"]
    voice[("voice/<br/>rules + gates")] -.-> brown
    brown --> draft["Substack draft"]
    draft --> me["I publish by hand"]
```

### What makes it different

- **One voice, one place.** Every rule about how my posts sound lives in `voice/`: the skill, 13 reference files, the 26-post corpus and `checks/check.py`. Brown, the judges and the MCP server all read from there. No copies drift out of sync.
- **Gates you can run.** The voice rules come with deterministic checks (`G-01` to `G-08`): word count, headings, sign-off, "I" over "we", a slop blacklist, standalone posts, images, frontmatter. It is stdlib Python, so a draft either passes or it does not.
- **A human approves before anything gets written.** The approval goes through MCP elicitation: the server asks me directly in the client, so the client LLM cannot approve its own proposal. If I ask for changes, the next proposal comes back as a diff against the last one. A client without elicitation support fails closed.
- **It does not make things up.** Nova keeps a source for every claim. First-person experience with no source becomes an `EXPERIENCE` slot in the brief for me to fill, never an invented anecdote.
- **Drafts only.** The Substack tool has no publish method, its HTTP client refuses every endpoint except image upload and draft creation, and a test checks both.

### Status

The honest version, as of December 2026:

| Works today | Built and tested, not proven end to end | Planned |
| --- | --- | --- |
| The MCP server, with the voice exposed as resources | The approval prompt and tool: waiting on a manual run in Claude Code | Opik tracing across Nova, Brown and the server |
| Nova and Brown imported and passing their own tests | The Substack draft tool: tested against a fake client, waiting on a real draft and cookie auth from the cloud | Offline evals with LLM judges |
| The voice gates, ruff, pre-commit and a Docker image | | Descope auth and Cloud Run deployment |
| CI on every pull request | | A real post produced end to end |

The full list, with verification commands and recorded evidence, is in [feature_list.json](feature_list.json).

### Quickstart

```bash
git clone https://github.com/ricardoherediaj/underdoc.git
cd underdoc
uv sync --all-packages
cp .env.sample .env      # fill in the values, see Environment Variables
uv run python -m src.server
```

Then open the repo in Cursor or Claude Code: both pick up the server from the MCP config already in the repo (see [Connecting from an MCP Client](#connecting-from-an-mcp-client)).

### Working on this repo

Agents and contributors start from [AGENTS.md](AGENTS.md) (rules and session routine), then read [progress.md](progress.md) (current state and next step) and [feature_list.json](feature_list.json) (features, verification and evidence). `./init.sh` installs and runs the baseline verification; `make help` lists every command.

## Demo

No demo video yet. It comes with the first post produced end to end through the server.

## Architecture & System Design

Underdoc is three cooperating agent systems plus one shared source of truth for the voice.

**Nova** (`packages/nova`) is the research agent, a FastMCP server imported from the course with git subtree. Its research loop lives in `src/tools`: it turns a topic into search queries, runs web and Perplexity research, scrapes and cleans the sources, selects what to keep, processes GitHub repositories and YouTube transcripts, extracts the guideline URLs and writes `research.md`. Routers split tools, resources, prompts, downloads and UI routes; research state is stored in Postgres through SQLAlchemy and Alembic, and the server supports Descope auth and Docker for deployment. Underdoc extends Nova and never rewrites it: the planned build-reading tool (s2-001) is a new tool that reads a repo's README, `docs/build-log/`, git log and tree and cites a source for every claim.

**Brown** (`packages/brown`) is the writing workflow, a LangGraph system also imported with git subtree. Its graphs are `generate_article`, `edit_article` and `edit_selected_text`; nodes such as the article writer, the reviewer and the media generator form an evaluator-optimizer loop, and `brown.mcp.server` exposes the same workflows over MCP. Brown reads its profiles and its slop gate from `voice/`, so the canonical voice is an input rather than a copy.

**The Underdoc MCP server** (root `src/`) is the capstone FastMCP server and the piece that ties the other two together. `src/server.py` builds the app and registers three routers: resources, prompts and tools. Each is described below with its parameters.

`src/config/settings.py` is pydantic-settings reading `ENV_FILE_PATH`, with the API keys and the Substack session cookie held as `SecretStr` so they never appear in a representation. The Substack integration is two plain HTTP calls in Python rather than a third-party MCP server, because the one I evaluated exposes a publish tool; the reasoning is in [ADR 0002](docs/build-log/0002-substack-integration.md).

`voice/` is the single source of truth for how the posts sound: `SKILL.md`, 13 reference files, the 26-post corpus, the brief template in `pipeline/`, and `checks/check.py`, a stdlib-only gate suite. Everything that writes, reviews or judges reads from here, which is why the rules live in exactly one place.

### The agentic workflow

The prompt does the orchestration and the server does the enforcement. `post_angle_and_structure` lays the chain out as numbered steps for the client LLM: propose an angle, propose a structure, call the approval tool, and write only after `approved`. A prompt alone is a request, though, and an LLM can skip a step. So the gate that matters lives in a tool: `approve_angle_and_structure` asks me through elicitation and returns a status the LLM cannot produce on its own. On `revise` the chain loops back to the angle step and the next proposal is shown as a diff, which is the evaluator-optimizer pattern with me as the evaluator. Inside Brown the same pattern runs again, with the writer and reviewer nodes checked against the voice gates.

The design choice running through all of this: the human stays on the two decisions that matter, what the post argues and whether it goes out, and the machines handle everything between them under rules that can be checked.

### MCP resources

Every file under `voice/` is a `FileResource` with a `voice://` URI that mirrors its path, for example `voice://skill/SKILL.md` or `voice://skill/references/voice-structure.md`. `voice://corpus` is an index of the published posts. The prompt inlines the ones it needs, so the voice reaches the model as context rather than as something it has to go fetch.

### MCP prompt

**`post_angle_and_structure`**: starts a post. It inlines `SKILL.md`, `voice-structure.md`, the bucket's structure reference and example posts, then gives the step-by-step chain above.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `idea` | string | required | The post idea, in a sentence or two. |
| `bucket` | string | `builds` | One of `builds`, `explainers`, `bridge`, `field-notes`. Picks the structure reference. |
| `examples` | string | empty | Corpus posts to use as examples; empty means the two latest. |

### MCP tools

**`approve_angle_and_structure`**: the human-in-the-loop gate. Sends the proposal to me through MCP elicitation and returns `approved`, `revise` (with my feedback), `cancelled` or `unsupported`. Only `approved` lets the chain write. It works with both protocol styles: on the 2025 handshake versions the server pushes the elicitation mid-call; on 2026-07-28 it returns an input request and the client calls again with my answer.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `angle` | string | required | The thesis and the takeaway. |
| `structure` | string | required | One line per section. |
| `previous_angle` | string | none | The last rejected angle; when given, the proposal is shown as a diff. |
| `previous_structure` | string | none | The last rejected structure, same purpose. |

**`create_substack_draft`**: uploads every image a Markdown body references, then creates the Substack draft and returns its id, URL, title and the number of images uploaded. A missing image or a Substack error fails loudly and creates nothing. It never publishes.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `title` | string | required | The draft title. |
| `body` | string | required | Markdown: headings, paragraphs, lists, quotes, code fences and images. Each image goes alone on its line. |
| `subtitle` | string | none | Optional subtitle. |
| `base_dir` | string | server working directory | Where relative image paths resolve. |

## Project Structure

```
underdoc/
├── src/                        # the capstone FastMCP server (course template layout)
│   ├── server.py               #   creates the FastMCP app and registers the routers
│   ├── routers/                #   tools.py, resources.py, prompts.py
│   ├── tools/                  #   approval.py (HITL elicitation), substack_draft.py
│   ├── prompts/                #   post_angle_prompt.py, the approval chain
│   ├── resources/voice.py      #   the voice files exposed as MCP resources
│   ├── utils/                  #   the Substack HTTP client and Markdown converter
│   ├── config/settings.py      #   pydantic-settings, reads the env file from ENV_FILE_PATH
│   └── app/
├── tests/                      # pytest suite for src/ and scripts/
├── scripts/                    # harness checks (feature list, certification) and the Stop hook
├── docs/
│   ├── product/                # capstone plan
│   ├── build-log/              # one ADR per decision
│   └── harness.md              # how the agent harness layers fit
├── packages/nova/              # research agent MCP server (course code, git subtree)
├── packages/brown/             # LangGraph writing workflow (course code, git subtree)
├── voice/                      # canonical voice: skill rules, gates, brief template, 26-post corpus
├── .github/workflows/          # CI on GitHub Actions
├── .cursor/mcp.json            # MCP client config for Cursor (.mcp.json for Claude Code)
├── .claude/settings.json       # Claude Code Stop hook
├── AGENTS.md                   # agent rules and session routine (CLAUDE.md imports it)
├── feature_list.json           # features, verification commands, status and evidence
├── progress.md                 # current verified state and session log
├── Dockerfile                  # the src/ server on python:3.14-slim
├── init.sh                     # install and baseline verification
└── Makefile                    # `make help` lists every command
```

It is a uv workspace: every folder under `packages/` is its own project, and all of them share one `uv.lock`. Two folders are planned and do not exist yet: `evals/` for the dataset and judges, and `drafts/<slug>/` for per-post working files (gitignored).

### Dataset Sources

The only custom dataset is my own writing: 26 published Underdoc posts in `voice/corpus/`, one Markdown file each, named by publication date. `voice/analysis/` holds the measurements taken from them (`analysis.json`, term frequencies), which is where the gate thresholds come from. `python3 voice/checks/check.py --corpus` runs the gates over the whole corpus.

## Features

Every feature has an id, a user-visible behavior, verification commands and recorded evidence in [feature_list.json](feature_list.json). The tables below map them to the Part 4 certification.

### Mandatory

| Certification item | Status |
| --- | --- |
| FastMCP Python server | Done: the Underdoc server in root `src/` |
| Organized `src/` layout explained in the README | Done |
| Public GitHub repository | Done |
| uv project on Python 3.14 | Done: `.python-version` is 3.14.0 |
| `.env.sample` with no secrets | Done |
| Cursor MCP config | Done: `.cursor/mcp.json` runs `src.server` |
| Settings read `ENV_FILE_PATH` | Done: `src/config/settings.py` |
| README template fully filled | Done |
| At least one meaningful tool | Built and tested: `create_substack_draft` in `src/tools/substack_draft.py` (s3-004, waiting on a real draft) |
| MCP prompt chaining tools with a human approval step | Built and tested: `post_angle_and_structure` in `src/prompts/post_angle_prompt.py` and `approve_angle_and_structure` in `src/tools/approval.py` (s3-003, waiting on a manual run) |

### Custom

The course asks for at least four custom features.

| Feature | What it is | Where | State |
| --- | --- | --- | --- |
| MCP resources | The voice rules, references, corpus and brief template as resources | `src/resources/voice.py` | Done (s3-002) |
| Custom domain data | The 26-post corpus and the voice analysis behind the gates | `voice/corpus/`, `voice/analysis/` | Done (s3-002) |
| Code quality | ruff, pre-commit and a Docker image, checked in CI | `.pre-commit-config.yaml`, `Dockerfile`, `.github/workflows/ci.yml` | Done (s4-001) |
| HITL generation-to-validation UX | Approve the angle and structure, revisions shown as a diff | `src/tools/approval.py` | Built, manual run pending (s3-003) |
| Workflow patterns | Sequential chain, evaluator-optimizer, routing by post bucket | `src/prompts/post_angle_prompt.py`, `packages/brown` | Built, manual run pending (s3-003) |
| CAG | The prompt loads the voice resources into context | `src/prompts/post_angle_prompt.py` | Built, manual run pending (s3-003) |
| Third-party API | Substack draft creation with image upload | `src/tools/substack_draft.py`, `src/utils/substack.py` | Built, real draft pending (s3-004) |
| Observability | Opik traces across Nova, Brown and Underdoc | | Planned (s3-006) |
| Evals and structured outputs | Labeled dataset, LLM judges, Pydantic outputs | | Planned (s3-007) |
| Auth | Descope | | Planned (s4-002) |
| Cloud deployment | Cloud Run | | Planned (s4-003) |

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
| `SUBSTACK_PUBLICATION_URL` | Optional | Your Substack publication URL, needed only by the draft tool. |
| `SUBSTACK_SESSION_TOKEN` | Optional | Substack session cookie, needed only by the draft tool. |
| `SUBSTACK_USER_ID` | Optional | Your numeric Substack user id, needed only by the draft tool. |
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

For any other MCP client, start `uv run python -m src.server` over stdio with `ENV_FILE_PATH` pointing at the env file. The approval step needs a client that supports MCP elicitation; without it the chain stops instead of writing.

## Example Queries

Once the server is connected, these work from the client's chat. Claude Code lists MCP prompts as slash commands named `/mcp__<server>__<prompt>`, with the arguments in order.

```text
# Start a post: runs the post_angle_and_structure prompt (idea, then bucket)
/mcp__underdoc__post_angle_and_structure "Why my capstone server enforces approval in a tool, not in the prompt" builds

# Read the voice rules the writer follows
Read the resource voice://skill/SKILL.md and list the eight gates.

# Create a draft from Markdown you already have (needs the Substack variables)
Call create_substack_draft with title "Test draft" and body "A one-paragraph test." and show me the draft id.
```

The first query asks you to approve the angle and the structure in the client before anything is written. Other clients expose prompts their own way, usually in a prompt or slash-command menu.

To check a draft against the voice gates outside any client:

```bash
python3 voice/checks/check.py path/to/draft.md
```

## Testing

```bash
uv run pytest -q      # root suite: server, tools, prompts, voice resources, settings and harness scripts
./init.sh --quick     # the full baseline: root, Nova, voice gates, Brown and the certification report
make cert-check       # the strict Part 4 certification report
```

Each package keeps its own suite: the root `tests/`, `packages/nova/tests`, `voice/tests` (stdlib unittest for the gates) and `packages/brown/tests`. The Substack and approval tests run offline: a fake Substack client and FastMCP's in-memory client stand in for the network and the human. CI runs the same checks on GitHub Actions, so a green `./init.sh` locally and a green CI run mean the same thing.

## Troubleshooting

**`voice rules not found at ...; set UNDERDOC_HARNESS_PATH to the voice/ folder`.** The resources cannot find `voice/`. Set `UNDERDOC_HARNESS_PATH` in `.env` to the absolute path of the repo's `voice/` folder.

**The approval tool returns `unsupported`.** Your client does not support MCP elicitation, so nobody can approve and the chain stops on purpose. Use a client that supports it, such as Claude Code.

**`Substack credentials are not set`.** Add `SUBSTACK_PUBLICATION_URL`, `SUBSTACK_SESSION_TOKEN` and `SUBSTACK_USER_ID` to `.env`.

**`Substack rejected the session cookie`.** The session cookie expired. Log in to Substack in a browser, copy the new cookie value into `SUBSTACK_SESSION_TOKEN` and restart the server.

**`an image must be alone on its line in the draft body`.** Put each `![alt](path)` on its own line, with nothing else on it.

## Contributing

This is a personal project and a course capstone, so I am not looking for feature pull requests. Issues pointing out bugs or wrong facts in this README are welcome. If you work on the repo with an agent, [AGENTS.md](AGENTS.md) has the rules it follows.

## License

MIT. See [LICENSE](LICENSE).
