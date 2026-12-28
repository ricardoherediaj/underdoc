<div align="center">

<picture>
<source media="(prefers-color-scheme: dark)" srcset="docs/assets/underdoc-wordmark-dark.png">
<img src="docs/assets/underdoc-wordmark-light.png" alt="the underdoc." width="400">
</picture>

<h3>From a rough idea to a Substack draft</h3>

<p>A writing system that interviews me, waits for my approval, and writes from my own words.<br>It creates the draft. Only I can publish it.</p>

<p>
<a href="https://github.com/ricardoherediaj/underdoc/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ricardoherediaj/underdoc/ci.yml?branch=main&style=flat-square&label=CI&color=black" alt="CI status"></a>
<a href="https://github.com/ricardoherediaj/underdoc/actions/workflows/deploy.yml"><img src="https://img.shields.io/github/actions/workflow/status/ricardoherediaj/underdoc/deploy.yml?branch=main&style=flat-square&label=deploy&color=black" alt="Deploy status"></a>
<img src="https://img.shields.io/badge/python-3.14-black?style=flat-square" alt="Python 3.14">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-black?style=flat-square" alt="MIT license"></a>
</p>

<p>
<a href="#quickstart"><b>Quickstart</b></a> ·
<a href="#how-it-works"><b>How it works</b></a> ·
<a href="#architecture--system-design"><b>Architecture</b></a> ·
<a href="docs/mcp-api.md"><b>MCP API</b></a> ·
<a href="https://ricardoheredia.substack.com"><b>The newsletter</b></a>
</p>

<img src="docs/assets/underdoc-system.png" alt="How an idea becomes a post, in eight steps: my idea, the server interviews me and sends a proposal, I approve it, Nova researches if I ask, Brown writes, the server creates the Substack draft, I publish, and a script measures what stayed of Brown's draft." width="720">

</div>

## Project Overview

I write [The Underdoc](https://ricardoheredia.substack.com), a newsletter about AI engineering, data and changing careers into tech. When I asked a model for a draft, it filled the gaps with things that never happened to me, in a voice that was not mine.

Underdoc is what I built to fix that. It asks me for the story, the mistake and the opinion behind a post, and keeps my answers word for word. Agents handle the research, the drafting and the upload. I keep the two decisions that matter: what the post argues, and whether it goes out.

It is also my capstone for the Agentic AI Engineering course.

## Features

| Feature | What you get |
| --- | --- |
| **An interview first** | At most three questions. My answers go into the brief as I typed them. The model never retypes them. |
| **Approval before writing** | The server asks me, not the model. If my client cannot show the question, the chain stops. |
| **Research with sources** | Nova reads the web, GitHub, YouTube or a local repo, and files each passage under where it came from. |
| **A writer with a reviewer** | Brown drafts, reviews and edits in a loop, up to three rounds. |
| **Voice rules as code** | Eight checks in plain Python, with no model involved, built from my 26 published posts. |
| **Drafts only** | The server uploads the images and creates the draft. It has no way to publish. |

## How it works

You talk to it from an MCP client such as Claude Code. One prompt starts the whole chain:

```text
/mcp__underdoc__post_angle_and_structure bucket:builds Why approval belongs in the server
```

After the interview, the server shows me an angle and a structure. If I ask for changes, the next version comes back as a diff. This is the server's own output for an example post:

```diff
Approve the revised angle and structure before writing?

--- previous proposal
+++ revised proposal
@@ -2,6 +2,6 @@
 An approval step belongs in a tool, not in the prompt.

 Structure:
-1. What MCP elicitation is
-2. How my server uses it
+1. The day the approval always failed
+2. How my server asks me now
 3. What to copy
```

Once I approve, the server writes the brief, Brown writes the post, and the draft appears in Substack with its images. If Substack rejects the call, I get an HTML file I can paste in by hand.

## Stack

| Tool | What it does here |
| --- | --- |
| [FastMCP](https://gofastmcp.com) | Runs the three MCP servers: Underdoc, Nova and Brown |
| [LangGraph](https://www.langchain.com/langgraph) | Brown's write, review and edit loop |
| [Gemini 3.7 Flash](https://ai.google.dev/gemini-api/docs) | Writes and reviews in Brown, picks and cleans sources in Nova |
| [Claude](https://claude.com/product/claude-code) | Claude Code drives the chain, and Claude Opus 5.5 judges whether a text sounds like me |
| [Perplexity](https://docs.perplexity.ai) and [Firecrawl](https://www.firecrawl.dev) | Nova's web search and page scraping |
| [Postgres](https://www.postgresql.org) and [Neon](https://neon.com) | Nova's research state, in Docker locally and on Neon in the cloud |
| [Opik](https://github.com/comet-ml/opik) | Traces from the three systems in one project |
| [Cloud Run](https://cloud.google.com/run) | Hosts the Underdoc server, deployed by GitHub Actions |
| [Descope](https://www.descope.com) | Login for the hosted server |
| [uv](https://docs.astral.sh/uv/), [ruff](https://docs.astral.sh/ruff/) and pytest | One workspace and lockfile, linting and tests |

## Quickstart

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/), plus [Claude Code](https://claude.com/product/claude-code) for steps 2 and 3. No other API key is needed until Brown writes.

```bash
git clone https://github.com/ricardoherediaj/underdoc.git
cd underdoc
uv sync --all-packages
```

**1. Run the voice checks on a real post.** They are strict enough to fail one I already published:

```bash
python3 voice/checks/check.py voice/corpus/2026-08-17-a-greek-god-and-two-cetaceans-to.md
```

```text
  PASS  G-01  word_count        1103 words
  PASS  G-02  sections          5 headings
  PASS  G-03  signoff           'Till next time, Ricardo.'
  PASS  G-04  i_we_ratio        I 23.6/1k vs we 0.0/1k
  FAIL  G-05  slop_blacklist    L89 crucial; L61 harness; L102 harness
  PASS  G-06  standalone        stands alone
  INFO  G-07  image_slots       5 image slots
  FAIL  G-08  frontmatter       missing: bucket, status
```

**2. Open the repo in Claude Code.** It reads `.mcp.json` and offers to start the Underdoc and Brown servers.

```bash
claude
```

**3. Start a post.** The server interviews you, then asks you to approve the angle and the structure:

```text
/mcp__underdoc__post_angle_and_structure bucket:builds your idea here
```

To write the draft, Brown needs [access to Gemini](#setup-instructions), and those calls are billed. The voice rules and the example posts are mine, so replace the contents of `voice/` with yours if you fork it.

## Status

The server, the interview, the approval, the draft tool, the traces, the login and the deployment are built and tested. This is what is not finished:

| Area | Where it stands |
| --- | --- |
| **Sounding like me** | Not there yet. A judge that compares two texts found mine in 26 of 26 pairs: 21 against bland AI rewrites and 5 against Brown's drafts. So the judge works, and Brown is still easy to spot. [How I tested it](docs/build-log/0004-voice-judge-calibration.md) |
| **A full run** | No published post has gone through the whole chain in this repo. The interview and the approval worked on screen in a real run on 26 December 2026. I have not rejected an angle by hand yet. |
| **Research** | Nova can read a local repo and cite the source of every excerpt, but no published post uses its research yet. The Neon database holds the web research from one test run, for a post that is still a draft. |
| **The hosted server** | Live, and open only to accounts and clients I allow. It has no Substack session, so drafts are created from my laptop. |
| **Evals** | The dataset, the judges and the runner exist. The full baseline has not been run. |

Every feature, with the commands that prove it, is in [feature_list.json](feature_list.json).

## Architecture & System Design

Three agent systems share one source of truth for the voice. The picture at the top shows the path. This section explains who owns what and why.

### The Underdoc server

[`src/`](src) is the part I built for this project: a FastMCP server with one prompt, four tools and 42 resources. It makes no model calls of its own. The model in your MCP client does the thinking, and the server gives it one step at a time.

- **Interview.** `interview_author` quotes what my note already says and asks for the rest. A quote that is not in the note is refused.
- **Approval.** `approve_angle_and_structure` uses MCP elicitation, so the question goes to the person and the model cannot approve its own proposal. It returns `approved`, `revise`, `cancelled` or `unsupported`, and only the first one leads to writing.
- **Brief.** `write_brief` copies my answers from disk. They are not parameters, so the model never retypes them.
- **Draft.** `create_substack_draft` can reach two Substack endpoints, image upload and draft creation. Every other endpoint is blocked in the client. [Why I wrote it instead of using an existing server](docs/build-log/0002-substack-integration.md)

<img src="docs/assets/cloud-run-revisions.png" alt="The Underdoc server in Google Cloud Run, with its revisions and the latest one deployed by GitHub Actions" width="800">

The hosted server on Cloud Run. GitHub Actions deploys each revision.

### Nova, the researcher

[`packages/nova`](packages/nova) turns a topic into queries, searches, scrapes, keeps the useful sources and builds `research.md`. It runs as its own server, with its state in Postgres, and the prompt calls it only when I ask for research. I added a tool that reads a local git repo and cites the file and lines, or the commit, behind every excerpt. It reads committed files only and stays off until `LOCAL_BUILD_ROOT` is set, so a public server never reads its own disk.

### Brown, the writer

[`packages/brown`](packages/brown) is an evaluator-optimizer loop in LangGraph. A writer drafts, a reviewer lists what breaks the rules, and the writer edits, up to three times or until there is nothing left to fix. It refuses to start while the brief has no story, number, mistake and stance. The slop check runs inside the loop, so a banned phrase counts as a review comment. The other seven checks run from the command line.

<img src="docs/assets/opik-brown-run.png" alt="A Brown run in Opik: the draft, then three rounds of reviews and edits, each with its time, cost and tokens" width="800">

One run in Opik: the draft took 50 seconds, and three rounds of review and edits took 160. The whole run cost $0.24.

### The voice

[`voice/`](voice) holds the rules, the 26 posts they were measured from, the brief template and the checks. The server exposes them as MCP resources. Brown's profiles are generated from them, and a test fails if the copies drift.

### Design choices

- **Put the approval in a tool.** If the question lives in the prompt, the model can answer it for me. Through elicitation, the answer has to come from me.
- **Fail closed.** On Cloud Run the server refuses to start without its login settings, and a new revision gets traffic only after it rejects calls without a valid token.
- **Test the judge first.** My first voice judge gave my writing 0.82 and a bland rewrite 0.81, so its score no longer decides anything.
- **Keep the course code comparable.** Nova and Brown came from the course through git subtree. I extend them with new tools and inputs and leave their workflows alone.

The decisions behind this are in [docs/build-log](docs/build-log), and the bugs, each with a regression test, are in [docs/incidents.md](docs/incidents.md).

## Project Structure

```text
underdoc/
├── src/                 # the Underdoc MCP server
│   ├── server.py        # transport, login, startup
│   ├── routers/         # registers prompts, tools and resources
│   ├── prompts/         # the prompt that starts a post
│   ├── tools/           # interview, approval, brief, Substack draft
│   ├── resources/       # voice/ served as MCP resources
│   ├── utils/           # Substack client, Opik tracing
│   └── config/          # settings
├── packages/
│   ├── nova/            # research agent
│   └── brown/           # writing workflow
├── voice/               # rules, 26 posts, brief template, eight checks
├── evals/               # dataset, judges, calibration
├── docs/                # MCP API, decisions, incidents, runbooks
├── tests/  scripts/     # test suite and repo checks
└── .github/workflows/   # CI and deploy
```

## Reference

### Setup Instructions

The [Quickstart](#quickstart) is enough to run the server. Add these when you need them.

**Brown, to write drafts.** Create `packages/brown/.env` with a [Gemini API key](https://aistudio.google.com/apikey):

```bash
GOOGLE_API_KEY=your-key
```

Or call Gemini through Vertex AI, which is how I run it. Sign in with `gcloud auth application-default login` and use this instead:

```bash
GOOGLE_GENAI_USE_VERTEXAI=true
GOOGLE_CLOUD_PROJECT=your-project-id
```

**The Underdoc server, to create Substack drafts or send traces.** Copy the sample file. Then set `UNDERDOC_HARNESS_PATH` to your own `voice/` folder or delete that line, because the server does not start with the sample path.

```bash
cp .env.sample .env
```

**Nova, to research.** It has its own keys, database and Docker setup, described in [packages/nova/README.md](packages/nova/README.md).

**Check everything.** `./init.sh` syncs the workspace, then runs the linter and every test suite. `make help` lists the shortcuts.

### Environment Variables

Real values go in `.env` files, which git ignores.

<details>
<summary><b>All variables</b></summary>

<br>

**Underdoc server**, in `.env`. None is needed to start it.

| Variable | Needed for | What it is |
| --- | --- | --- |
| `ENV_FILE_PATH` | optional | Env file to load. Defaults to `.env`. |
| `UNDERDOC_HARNESS_PATH` | optional | Path to the voice folder. Defaults to `voice/` in the repo. |
| `SUBSTACK_PUBLICATION_URL` | drafts | URL of your publication. |
| `SUBSTACK_USER_ID` | drafts | Your numeric Substack user id. |
| `SUBSTACK_SESSION_TOKEN` | drafts, without Chrome | Session cookie. By default the server reads it from your local Chrome profile. |
| `SUBSTACK_CHROME_COOKIE` | optional | Set to `false` to never read Chrome. |
| `OPIK_API_KEY`, `OPIK_WORKSPACE` | traces | Tracing is off unless both are set. |
| `OPIK_PROJECT_NAME` | optional | Defaults to `underdoc`. |
| `DESCOPE_*`, `SERVER_URL` | hosting | Login for a public server. See the [Cloud Run runbook](docs/runbooks/cloud-run.md). |

**Brown**, in `packages/brown/.env`

| Variable | Needed for | What it is |
| --- | --- | --- |
| `GOOGLE_API_KEY` | writing | Gemini API key. Not needed with Vertex AI. |
| `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT` | writing with Vertex AI | Use your Google Cloud login instead of a key. |
| `OPENCODE_API_KEY` | other models | Only for the configs that use OpenCode Go. |
| `OPIK_ENABLED`, `OPIK_API_KEY`, `OPIK_WORKSPACE`, `OPIK_PROJECT_NAME` | traces | Set `OPIK_ENABLED=true` and the project to `underdoc` to see everything together. |

`.mcp.json` already sets `CONFIG_FILE` and `UNDERDOC_HARNESS_PATH` for Brown. To use another model, point `CONFIG_FILE` at a different file in [packages/brown/configs](packages/brown/configs).

**Nova** lists its variables in [packages/nova/.env.example](packages/nova/.env.example).

</details>

### Running the Server

```bash
uv run python -m src.server                     # stdio, the default
uv run python -m src.server --transport http    # http://127.0.0.1:8000/mcp
```

<details>
<summary><b>Docker, ports and the MCP Inspector</b></summary>

<br>

The image listens on all interfaces, and the server refuses to do that without a login. For a local try, allow it and publish the port on your machine only:

```bash
docker build -t underdoc-mcp .
docker run --rm -p 127.0.0.1:8000:8000 -e UNDERDOC_ALLOW_UNAUTHENTICATED=true underdoc-mcp
```

Transport, host and port come from flags, then `UNDERDOC_TRANSPORT`, `UNDERDOC_HOST` and `UNDERDOC_PORT` (or `PORT`), then the defaults.

`make inspect` opens the server in the MCP Inspector. It needs Node and a `.env` file.

</details>

### Connecting from an MCP Client

Claude Code reads [`.mcp.json`](.mcp.json), which starts Underdoc and Brown. Cursor reads [`.cursor/mcp.json`](.cursor/mcp.json), which starts Underdoc. The client must support MCP elicitation for the interview and the approval.

<details>
<summary><b>Config for any other client</b></summary>

<br>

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

</details>

The prompt, the tools and every parameter are documented in [docs/mcp-api.md](docs/mcp-api.md).

### Testing

```bash
./init.sh --quick     # lint, all test suites and the repo checks
uv run pytest -q      # the Underdoc server only
```

The tests run offline. A fake Substack client and an in-memory MCP client stand in for the network and for me. The same checks run on every pull request.

## Certification

Underdoc is my capstone for Part 4 of the Agentic AI Engineering course. `make cert-check` prints this report from the code.

<details>
<summary><b>Requirements and where each one lives</b></summary>

### Mandatory

| Requirement | Where |
| --- | --- |
| FastMCP server in Python, organized under `src/` | [src/server.py](src/server.py) |
| Public repository, uv project on Python 3.14 | [.python-version](.python-version), [pyproject.toml](pyproject.toml) |
| `.env.sample` without secrets, settings that read `ENV_FILE_PATH` | [.env.sample](.env.sample), [src/config/settings.py](src/config/settings.py) |
| MCP config for Cursor | [.cursor/mcp.json](.cursor/mcp.json) |
| At least one useful tool | [src/tools/substack_draft.py](src/tools/substack_draft.py) |
| A prompt that chains tools with a human approval | [src/prompts/post_angle_prompt.py](src/prompts/post_angle_prompt.py), [src/tools/approval.py](src/tools/approval.py) |

### Custom

The course asks for four. Seven are done.

| Feature | Where |
| --- | --- |
| MCP resources | [src/resources/voice.py](src/resources/voice.py) |
| Custom data | [voice/corpus](voice/corpus), [voice/analysis](voice/analysis) |
| Third-party API | [src/utils/substack.py](src/utils/substack.py) |
| Observability | [src/utils/observability.py](src/utils/observability.py) |
| Login | [src/server.py](src/server.py), [Cloud Run runbook](docs/runbooks/cloud-run.md) |
| Cloud deployment | [.github/workflows/deploy.yml](.github/workflows/deploy.yml) |
| Code quality, CI and Docker | [.pre-commit-config.yaml](.pre-commit-config.yaml), [ci.yml](.github/workflows/ci.yml), [Dockerfile](Dockerfile) |

Not counted yet: evals, and the approval workflow until I record my own interactive run.

</details>

## License

MIT. See [LICENSE](LICENSE).
