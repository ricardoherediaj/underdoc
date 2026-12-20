# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-20)

- Passing features: s0-001 to s0-006, s3-001, s3-002, s3-004, s3-006, s4-001, s4-002, s4-003, cert-001, cert-003 (15 of 25).
- s4-002 Descope is passing: PR #33 merged, then #36 fixed the candidate ID token audience (`SERVER_URL`, not the tag URL). Deploy run 50641281145 is green (candidate check, traffic to `underdoc-mcp-server-00008-xij`, `allUsers` bound, public check). Live from a laptop: no token -> 401 with `WWW-Authenticate`, tampered token -> 401, Descope access-key session JWT -> 200 initialize (`underdoc` 0.1.0), OAuth metadata advertises `SERVER_URL/mcp` and the MCP Server issuer.
- The service is public at the IAM layer and Descope is its only gate. Never roll back to a pre-#33 revision. Descope project `P3NOLdzc2L2cUR93vU4o73oLDEh2`; MCP Server resource `RS3NOfqpq9dUrLSedyD5XeHUVNi25`; test access key subject `K3NOW3fYFZNcCl4TcjndAeCXP46y` (`.env` `DESCOPE_TEST_ACCESS_KEY`); repo variable `DESCOPE_ALLOWED_SUBJECTS` has both IDs. `DESCOPE_ALLOWED_CLIENTS` is still empty: Claude and other MCP clients are rejected until their client ID is added and the deploy re-run (see `docs/runbooks/cloud-run.md`).
- Blocked: s3-003. Code and tests are in; it needs Ricardo's interactive run in an MCP client with elicitation (Claude Code): decline the angle once, see the revision as a diff, then accept.
- s3-006 Opik is passing (PR #38): one project `underdoc` (workspace rheredia8) gets traces from Underdoc (`underdoc.post_angle_and_structure`, `underdoc.approve_angle_and_structure`, `underdoc.create_substack_draft`), Nova (`ChatGoogleGenerativeAI`, tag `nova`) and Brown (`LangGraph`, tag `generate`). Brown's OpikTracer now gets `OPIK_PROJECT_NAME`, Nova's `configure_opik` passes it, and the root server traces the prompt and tools via `src/utils/observability.py` (off without `OPIK_API_KEY`/`OPIK_WORKSPACE`, configured only in `python -m src.server`). Local `.env`, `packages/nova/.env` and `packages/brown/.env` set `OPIK_PROJECT_NAME=underdoc`.
- Not passing yet, partial work: s3-007 evals (validation smoke run done, full baseline not run).
- Open PRs: #30 (s3-008 survival script), risk:high, untouched; decide whether to merge or park it. #31, #32, #33, #36, #37 and #38 are merged.
- Writer: Brown runs on Gemini 3.7 Flash through Vertex AI (`aiplatform.googleapis.com` enabled on `nova-brown`, ADC quota project set). `underdoc-luna.yaml` stays available if OpenCode Go is topped up. About 0.75 / 3.75 USD per 1M tokens in/out.
- Substack: the first real draft created by `create_substack_draft` (id 229059342) is still to delete from Substack.
- Certification (`check_certification.py --strict`) passes with 7/4 custom features: auth, cloud-deploy, code-quality-ci-docker, custom-data, observability, resources, third-party-apis. README has the inline Cursor JSON config block the course asks for, the observability row done, and no stale "planned" states.
- Eval smoke run (validation split, 2 posts, Gemini writer and Gemini judge): voice_adherence 1.0 on all six criteria, user_intent 1.0, follows_gt content 0.75 and 0.625, flow 0.0 and structure 0.0. Output: `packages/brown/outputs/s1/underdoc-smoke-r1/scores.json` (gitignored).
- Eval caveats: the judge is the same model as the writer (self-preference bias); voice at a flat 1.0 means the judge does not separate good from bad yet; flow/structure at 0.0 on both posts may be a judge or parsing problem, not a real score; one repeat means no noise estimate.
- Secrets to rotate: the Opik key, the Descope management key and the Substack cookie (all were pasted in chat on 2026-12-13).
- Cloud: billing upgraded, 5 euro budget on project `nova-brown`. Nova's cloud database is Neon (secret `nova-database-url`).

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or an Orca worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-003, then s3-007 (evals).
- Current blocker: s3-003 needs Ricardo's decline-then-accept run in an MCP client with elicitation (Hermes cannot answer elicitations).
- Next: (1) connect Claude to the deployed server once, read its client ID in Descope, add it to `DESCOPE_ALLOWED_CLIENTS`, re-run the deploy; do the s3-003 run in the same session; (2) fix the eval judge before the full baseline, then the full 26-post baseline with repeats (s3-007); (3) cert-002: the submission file is ready at `~/Documents/underdoc-certification-submission.txt` (`GitHub Repository: https://github.com/ricardoherediaj/underdoc`) — attach it in the next lesson; (4) first real post: "How I built an MCP server that writes and publishes posts for me" (brief needs Story, Number, Mistake, Stance from Ricardo).
- Later: Haiku fallback when the writer hits `content_filter`, the Brown Mermaid media node failure, mount `substack-session-cookie` on Cloud Run, the survival score (#30), the 15-day runner.

## Remaining plan

1. s3-003: Ricardo's interactive Claude run (decline, diff, accept) and record the evidence.
2. Claude client ID into `DESCOPE_ALLOWED_CLIENTS`, deploy re-run.
3. s3-007 evals: different judge model, debug the 0.0 flow/structure scores, full baseline with noise.
4. cert-002 submission; first real post (s0-008).
5. Later: s0-007 cookie check from a Cloud Run job, s2-001/s2-002 Nova build tool, s3-005 Mermaid theme, s3-008 (#30), s5-001, the 15-day runner.

## Session record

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