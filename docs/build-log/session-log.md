# Session log (archive)

Session records and plans moved out of `progress.md` on 2026-12-12 so the handoff file stays short. Nothing here was edited except the headings, so some lines are out of date: auto-merge now depends on the risk tier (`risk:low` PRs squash-merge themselves when green; Ricardo merges `risk:high` PRs after an independent review), and the 2026-12-06 trial deadline passed after billing was upgraded.

## Verified state as of 2026-12-05

- Repo root: `/Users/ricardoheredia/Documents/underdoc` (uv workspace, Python 3.14.0, public repo `ricardoherediaj/underdoc`).
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, pytest and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate (expected to fail until S3/S4 and cert-001).
- s0-006 CI passing (2026-11-01): course-style parallel jobs on every PR and push to main; PRs auto-merge when the 6 checks pass.
- s3-002 passing (2026-11-02): 42 voice resources (one per file plus the voice://corpus index). Certification report: custom 2/4 (resources, custom-data). CAG moves to s3-003, where the prompt loads them into context. Next feature: `s3-003` (HITL prompt and the first real tool). `s0-001` to `s0-004` and `s3-001` are passing. Weekend plan below.
- Real post in parallel: `s0-008` (the course repo called it T10). It does not block the plan.
- T10 baseline point 1 (2026-10-31), "The Mental Cost of Working With AI": Brown draft from 2026-10-25 (pre-monorepo pipeline, same Brown code). Editing time about 1 h+ (Ricardo's estimate, not timed), within the 2 h target. Section survival 1/6 (17%): structure, order and facts kept, wording rewritten. Snapshot and final in `drafts/2026-10-24-mental-cost-of-ai/` (gitignored). Published 2026-10-31 as "The Mental Load of Working With AI" (https://ricardoheredia.substack.com/p/the-mental-load-of-working-with-ai), 6 calendar days after the draft; survival recomputed on the RSS text: 1/6. s0-008 stays open in feature_list.json because the draft came from the pre-monorepo pipeline and s0-005 is not done.
- s3-008 note: the section-survival ratio needs `SequenceMatcher(..., autojunk=False)`. With the default, a near-identical section scored 0.10 instead of 0.91.
- Current blocker: none.

## Weekend plan to certification (2026-10-31)

Target: 9 custom features (the course asks for 4). Cloud goes first because GCP trial credits end 2026-12-06; Opik and evals do not depend on them.

| Weekend | Block |
| --- | --- |
| 2026-10-31 | s3-002 voice as MCP resources (resources + custom data) |
| 2026-11-07 | s3-003 HITL prompt and the first real tool |
| 2026-11-14 | s3-004 Substack draft tool (third-party API) |
| 2026-11-21 | s4-001 ruff, pre-commit, Docker (CI already done in s0-006) |
| 2026-11-28 | s4-002 Descope, s4-003 Cloud Run, s0-007 Substack cookie from the cloud |
| 2026-12-05 | Buffer for the deployment |
| December | s3-006 Opik, s3-007 evals, cert-001 README, cert-002 submission |

Product work outside the certification path (weekdays, never blocking): s0-005, s0-008, Nova on OpenCode Go and Postgres (S2). Visual map ("Mapa del capstone", private): https://claude.ai/artifact/Nfiy9QkdUq1KCqCQDicjPy

## Decisions

- 2026-10-24 writer and editor model: `opencode_go:deepseek-v4-pro`. On the 3-post tuning set it wrote every post (VoiceAdherence 0.896 / 0.800 / 0.778, `no_invented_biography` 1.0 on the bridge post); GLM-5.3 took about 43 minutes per post and was stopped.
- 2026-10-24 Nova is imported from `research_agent_part_3` (deployable: auth and Docker, needed by S4 anyway).

## Open items

- None. (The S1.1 voice hardening was committed in the course repo and arrived with the Brown subtree import, s0-003. The course repo is lesson material only from 2026-10-31.)

## Sessions

### Session 001 (2026-10-24)

- Goal: build the agent harness only (no feature code).
- Completed: AGENTS.md, CLAUDE.md, feature_list.json (25 features), progress.md, init.sh, scripts/check_feature_list.py, scripts/check_certification.py, tests for both, ruff and pytest config, docs/harness.md, ADR 0001, docs/product/capstone-plan.md (verbatim copy), README "Working on this repo" section. `cert-003` set to `passing` with observed evidence.
- Verification run:
  - `./init.sh`: passed. feature_list.json OK (25 features); ruff check and format clean; pytest 13 passed; warning that UNDERDOC_HARNESS_PATH is unset (expected until s0-004).
  - `uv run python scripts/check_certification.py --strict`: exit 1. OK: uv on Python 3.14, .env.sample, .env untracked, no secrets. FAIL: README Cursor JSON block, src layout in packages/underdoc, @mcp.prompt registration, custom features 0/4.
  - `wc -l AGENTS.md docs/harness.md`: 51 and 31 lines.
  - `git status --short`: modified README.md, pyproject.toml, uv.lock; new AGENTS.md, CLAUDE.md, docs/, feature_list.json, init.sh, scripts/, tests/. Nothing committed.
- Files updated: see Completed.
- Risks: the README placeholder check treats any `[text]` outside code fences and links as a placeholder. (The secret scan now also covers untracked, non-ignored files.)
- Next best step: review and commit this harness (s0-001 to `passing` once a fresh-session orientation test is recorded), then s0-002 (import Nova with git subtree).

### Session 001, phase A (harness finish)

- `scripts/check_certification.py` now checks the root `src/` layout (including `src/resources` and `src/prompts`), `@mcp.prompt`/`mcp.prompt(` registration under `src/`, `.cursor/mcp.json` (valid JSON, server running `src.server`), `ENV_FILE_PATH` in `src/config/settings.py`, and the full README template (12 headings, no placeholders, Architecture >= 250 words). Tests were written first and failed before the implementation.
- Added `Makefile` (`make help` default; `.env` guard only on `run` and `inspect`), `LICENSE` (MIT), restructured `.env.sample` (Required/Optional), `.cursor/mcp.json`, `.mcp.json`. Updated AGENTS.md (55 lines), README layout, docs/harness.md, and appended the layout amendment to the capstone plan.
- `make verify-quick`: Baseline OK. `s0-001` set to `passing`.

### Session 001, phase B (s3-001 skeleton)

- `uv add "fastmcp>=2.13.1" pydantic-settings` resolved on Python 3.14 (fastmcp 4.1.3).
- Created flat `src/` (server, three empty routers, settings, empty `tools/ resources/ prompts/ app/ utils/`) and tests in `tests/test_server.py` and `tests/config/test_settings.py`. Added `pythonpath = ["."]` to pytest config.
- `make verify-quick`: Baseline OK, 29 passed. Server starts over stdio and exits 0 on EOF. `s3-001` set to `passing`.
- API keys in `src/config/settings.py` are `SecretStr` (test asserts the key never appears in `repr`).
- `make cert-check` still fails: README template (cert-001), HITL prompt (s3-003), custom features 0/4.
- Next best step: review and commit phases A and B, then s0-002 (import Nova).

### Session 002 (2026-10-25)

- s0-002 passing: Nova imported from the course repo `lessons/research_agent_part_3` with git subtree (61691c6). `requires-python` bumped to >=3.14.0, package renamed `nova`, its own uv.lock dropped (one workspace lock), own pytest config so `src` resolves to Nova and not the root server. Root ruff excludes `packages/` (course code keeps its style). `init.sh` now also runs Nova tests.
- Verification: `./init.sh --quick` Baseline OK (root 29 passed, Nova 17 passed); the Nova MCP server starts over stdio (FastMCP 4.1.3).
- Known gaps before Nova can research locally: its models are Gemini-only (free tier 20 req/day) and it stores research in Postgres (docker compose).
- Next best step: s0-003 (import Brown), then run Nova locally with OpenCode Go and Postgres.
- s0-003 passing: Brown imported from `lessons/writing_workflow` with git subtree (20b3d2e, 35 upstream commits). requires-python >=3.14.0, fastmcp >=2.13.1 (4.1.3), own uv.lock dropped. Brown suite 318 passed, 0 failed with no API keys: the 27 failures carried since S1 were a test-isolation bug (`s1.apply_config_file` leaked CONFIG_FILE into os.environ), fixed with an autouse fixture. `init.sh` also runs Brown tests.
- Next best step: s0-004 (voice rules into `voice/`), then run Nova and Brown from this repo for the T10 post.
- s0-004 passing: `voice/` promoted from the private voice harness at e7fbe01 (skill, checks, analysis, pipeline, tests, corpus; no history, drafts stay private because this repo is public and must stay public for the certification). init.sh defaults UNDERDOC_HARNESS_PATH to ./voice and runs the 33 gate tests; Brown slop gate and profile sync read voice/; the underdoc-writer skill symlink now points to voice/skill. Root ruff skips voice/.

### Session 003 (2026-11-01 to 2026-11-02)

- s0-006 passing (PR #2, f68fc28, 2026-11-01): `.github/workflows/ci.yml` runs QA (ruff format --check, ruff check), Harness (check_feature_list.py, check_certification.py), Tests (underdoc, nova, brown) and Tests (voice gates), split like the course CI. GitHub Actions run 41359408085 on PR #2: all 6 jobs success (underdoc 29 passed; nova 17 passed; brown 318 passed, 3 skipped; voice gates 33 tests OK). Brown's profile-sync test now reads voice/ through UNDERDOC_HARNESS_DIR instead of skipping in CI.
- s3-002 passing (PR #3, 33e12ff, 2026-11-02): the voice rules, corpus and brief template are exposed as 42 MCP resources (SKILL.md, 13 references, 26 corpus posts, the brief template and the voice://corpus index). `uv run pytest -q tests/resources`: 5 passed, every resource matches its voice/ file byte for byte. Real stdio connection: 42 resources listed. `./init.sh --quick`: Baseline OK (root 34 passed, Nova 17 passed, Brown 321 passed).
- s3-003 decision (PR #4, 179e9ca, 2026-11-02, docs only in feature_list.json): approval is enforced by the server through MCP elicitation (spec 2025-06-18, `ctx.elicit` in FastMCP); accept writes, decline with feedback returns to the angle step, a client without elicitation fails closed. Nothing implemented; s3-003 stays `not_started`.
- Next best step: implement s3-003.

## Session records, 2026-12-12 to 2026-12-20

Moved from `progress.md` on 2026-12-29, unchanged.

### 2026-12-20 s3-006 Opik traces (Hermes Desktop)

- Goal: one Opik project for Nova, Brown and the Underdoc server, with generation time readable.
- Completed: Brown's OpikTracer and opik.configure get OPIK_PROJECT_NAME; Nova's configure_opik passes it and the tracked-model tracer is tagged `nova`; new `src/utils/observability.py` adds spans around the prompt and the two tools (configured only in `python -m src.server`); `.env.sample` documents `OPIK_PROJECT_NAME=underdoc`; README observability row done; PR #38 merged (risk:high, CI green).
- Verification run: `uv run pytest -q` 177 passed; `./init.sh --quick` Baseline OK (root 177, Nova 24, Brown 340+3 skipped, voice gates OK, certification 7/4); Opik API: project `underdoc` traces from one run — Underdoc prompt 7.66 ms and approvals 1.243/0.46 ms, Nova ChatGoogleGenerativeAI 13435.847 ms (tag nova), Brown LangGraph 228113.978 ms with 27 spans and 9 LLM spans (tag generate).
- Known risks: the three packages do not share a thread id (Brown uuids per run, Nova uses the guideline id); the link is the project and the s3-006-run tag. Tracing is off in Cloud Run (no Opik env on the service).
- Next best action: connect Claude once, add its client ID to `DESCOPE_ALLOWED_CLIENTS`, redeploy, then Ricardo's s3-003 run.

### 2026-12-20 s4-002 closed (Hermes Desktop)

- Goal: close s4-002 and the certification README gap.
- Completed: merged #31, #32, #33; the first deploy of #33 failed closed at the candidate check (the ID token audience was the tag URL; Cloud Run validates the service URL), fixed in #36, merged; deploy run 50641281145 green; live 401/200/metadata checks; `feature_list.json` s4-002 -> passing with evidence; README: inline Cursor JSON config block, stale "planned" states corrected, Descope and Cloud Run rows in the custom table.
- Verification run: `uv run pytest -q tests/test_auth.py` 31 passed; `uv run python scripts/check_feature_list.py` OK (25 features); `uv run python scripts/check_certification.py --strict` 6/4 custom features.
- Known risks: service public at the IAM layer with Descope as the only gate; `DESCOPE_ALLOWED_CLIENTS` empty; never roll back to a pre-#33 revision.
- Next best action: connect Claude, add its client ID, redeploy; then Ricardo's s3-003 interactive run.

### 2026-12-13 PRs and Descope (Hermes Desktop)

- Goal: branch the uncommitted work into PRs, then finish s4-002 (token tests, Cloud Run, Claude access).
- Completed: PRs #31 (Gemini config), #32 (Nova Opik test isolation), #33 (Descope), #34 (docs, merged). On #33: HTTP tests for 401/200, subject and client allowlists, refusal of refresh tokens, fail-closed startup, a no-traffic candidate deploy with `scripts/check_descope_gate.sh`, and an updated runbook. Descope configured through the Descope MCP (installed in Hermes): owner user, MCP Server resource with DCR and the sign-in-only flow.
- Reviews: two independent reviews of #33 requested changes (no authorization, a public window on deploy, OAuth phishing through open DCR, IAM propagation, rollback scope); all addressed in commits on the branch, with a summary comment on the PR.
- Verification run: root suite 173 passed; `tests/test_auth.py` 31 passed; ruff clean; gate script against a local server passes, and exits 1 for a wrong resource, a wrong authorization server, or the server down; live local check with real Descope keys: access-key token 200, non-listed subject 401.
- Known risks: Claude's token claims (client ID field) are only tested with synthetic tokens until the first real connection; the first deploy flips the service to public (checked, fails closed); never roll back to pre-#33 revisions.
- Next best action: Ricardo merges #31, #32, #33; then verify the deploy and record s4-002 evidence.

### 2026-12-12 merge day

- Goal: merge the open PR queue and record where the project stands.
- Completed: merged #20, #22, #23, #24, #25, #26, #27 and #28 (squash); ran the writer bake-off; deferred #21.
- Verification run: CI on each PR; the Cloud Run deploy workflow's first run succeeded; `./init.sh --quick` on this branch.
- Evidence recorded: results are in each PR description. No feature changed to `passing`.
- Known risks: Brown's Mermaid media node fails on some posts; no writer fallback yet when Luna returns `content_filter`.
- Next best action: Ricardo runs the s3-003 decline-then-accept approval in Claude Code, then submits the certification.

### 2026-12-12/13 session (Hermes Desktop)

- Goal: sync with origin, test the Substack tool live, replace OpenCode Go, push custom features, start evals.
- Completed: `git pull` (14 commits); Nova Opik test isolation fix; s3-004 passing (real draft 229059342); Brown on Vertex AI Gemini 3.7 Flash (`configs/underdoc-gemini.yaml`); s4-003 passing (deploy runs green, authenticated MCP initialize answered); Descope provider wired (s4-002 in progress); Opik keys set, Brown traces seen (s3-006 not passing); eval smoke run on the validation split.
- Corrected: s4-002 and s3-006 were marked `passing` mid-session without meeting their verification; set back to `in_progress` and `not_started`.
- Verification run: `./init.sh --quick` green (root 145, Nova 24, voice 33, Brown 340 + 3 skipped); `check_certification.py --strict` exit 0.
- Known risks: uncommitted changes on `main`; eval judge not yet trustworthy (see caveats above); secrets to rotate.
- Next best action: branch the changes into PRs, then fix the judge and run the full eval baseline.

### 2026-12-12 harness refresh

- Goal: bring the harness docs in line with `main` and GitHub, and prune AGENTS.md toward goals, reasons and judgment rules.
- Completed: rewrote this file's current state and moved the history to `docs/build-log/session-log.md`; updated s3-003, s3-004, s4-003 and s0-007 in `feature_list.json`; pruned AGENTS.md and aligned `docs/harness.md`.
- Verification run: `./init.sh --quick`, `uv run python scripts/check_feature_list.py`, `uv run python scripts/check_certification.py --strict`.
- Evidence recorded: results are in the PR description (branch `chore/harness-refresh`). No feature changed to `passing`.
- Commits: one docs commit on `chore/harness-refresh`.
- Known risks: none in code; this branch touches docs and `feature_list.json` only.
- Next best action: Ricardo merges the open PRs, then runs the s3-003 interactive approval.
