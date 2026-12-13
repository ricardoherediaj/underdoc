# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-13)

- Passing features: s0-001 to s0-006, s3-001, s3-002, s3-004, s4-001, s4-003, cert-001, cert-003 (13 of 25).
- In progress: s4-002 Descope, PR #33 (draft, all 7 CI checks green, two independent reviews addressed). Only listed subjects get in; MCP-client tokens must also come from a listed OAuth client; refresh tokens are rejected; the server refuses to start on Cloud Run or a public host without auth; each deploy checks a no-traffic candidate before moving traffic and binding `allUsers`. Locally: no token, malformed or tampered → 401; a real Descope access-key token → 200; a real token from a subject not on the list → 401. Missing for `passing`: merge, the deploy run, and the deployed 401/200 check.
- Descope project `P3NOLdzc2L2cUR93vU4o73oLDEh2` (configured 2026-12-13 through the Descope MCP): user `ricardoheredia94@gmail.com` = `U3NOfkclApcgfGstedSM8RxbYr5M`; test access key subject `K3NOW3fYFZNcCl4TcjndAeCXP46y` (key in `.env` as `DESCOPE_TEST_ACCESS_KEY`); MCP Server resource `RS3NOfqpq9dUrLSedyD5XeHUVNi25` (uri `SERVER_URL/mcp`, DCR on, `sign-in` flow with no sign-up step, consent skipped). Repo variables: `DESCOPE_ALLOWED_SUBJECTS` set to both IDs; `DESCOPE_ALLOWED_CLIENTS` not set yet (Claude is rejected until its client ID is added; see `docs/runbooks/cloud-run.md`).
- Not passing yet, partial work: s3-006 Opik (only Brown traces confirmed, and they go to "Default Project"); s3-007 evals (validation smoke run done, full baseline not run).
- Open PRs from this session: #31 Brown Gemini config, #32 Nova Opik test isolation (until it merges, `./init.sh` fails 2 Nova tests locally when `.env` has an Opik key; CI is unaffected), #33 Descope (draft). All risk:high, waiting for Ricardo's merge. #34 docs merged.
- Writer: Brown now runs on Gemini 3.7 Flash through Vertex AI (`aiplatform.googleapis.com` enabled on `nova-brown`, ADC quota project set). OpenCode Go balance is empty; `underdoc-luna.yaml` stays available if it is topped up. Cost is about 0.75 / 3.75 USD per 1M tokens in/out.
- Substack: first real draft created by `create_substack_draft` (id 229059342, session from Chrome). Delete it from Substack.
- Certification (`check_certification.py --strict`) passed with 7/4 custom features before s4-002 and s3-006 were corrected back; expect 5/4 now (cloud-deploy, code-quality-ci-docker, custom-data, resources, third-party-apis). Still passes.
- Eval smoke run (validation split, 2 posts, Gemini writer and Gemini judge): voice_adherence 1.0 on all six criteria, user_intent 1.0, follows_gt content 0.75 and 0.625, flow 0.0 and structure 0.0. Output: `packages/brown/outputs/s1/underdoc-smoke-r1/scores.json` (gitignored).
- Eval caveats: the judge is the same model as the writer (self-preference bias); voice at a flat 1.0 means the judge does not separate good from bad yet; flow/structure at 0.0 on both posts may be a judge or parsing problem, not a real score; one repeat means no noise estimate.
- Secrets pasted in chat this session (Opik key, Descope management key, Substack cookie shown in tool output): rotate them.
- Open PRs: #21 diagram generator, deferred; #31, #32, #33 (above).
- Cloud: billing upgraded, 5 euro budget on project `nova-brown`. Nova's cloud database is Neon (secret `nova-database-url`).

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or an Orca worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-003. Code is merged; its evidence needs an interactive Claude Code run where Ricardo declines the angle once, sees the revision as a diff, then accepts. Passing s3-003 also lifts custom features to 4/4.
- Current blocker: none for code. s3-003 still needs Ricardo's decline-then-accept run in an MCP client with elicitation (Claude Code limit reached this session; Hermes cannot answer elicitations).
- Next: (1) Ricardo merges #31, #32 and #33; then check the deploy run and the deployed URL (401 without a token, 200 with the access-key token) and record s4-002 evidence; connect Claude once, add its client ID to `DESCOPE_ALLOWED_CLIENTS`, redeploy; (2) fix the eval judge before the full baseline (different judge model from the writer, check why flow/structure score 0.0); (3) full 26-post baseline with repeats for noise; (4) s3-006 with one named Opik project; (5) first post: "How I built an MCP server that writes and publishes posts for me" (brief needs Story, Number, Mistake, Stance from Ricardo); (6) cert-002 last.
- Later: Haiku fallback when the writer hits `content_filter`, the Brown Mermaid media node failure, mount `substack-session-cookie` on Cloud Run, the survival score, the 15-day runner.

## Remaining plan

In rough order; each item is a feature in `feature_list.json` unless noted.

1. Merge #31, #32, #33; s4-002 deployed check and evidence; Claude client ID into `DESCOPE_ALLOWED_CLIENTS`.
2. s3-007 evals: separate judge model, debug the 0.0 flow/structure scores, full baseline with noise, then a CI regression gate.
3. s4-002 Descope: mark passing after the deployed check.
4. s3-006 Opik traces for Nova, Brown and Underdoc in one project.
5. s3-003 interactive approval run (declined, then accepted).
6. First post through the pipeline; s0-007 Substack cookie check from a Cloud Run job.
7. Haiku fallback on `content_filter`; Brown Mermaid media node failure.
8. 15-day runner (s0-008, then s5-001); s3-008 section survival.
9. cert-002 certification submission (last).

## Session record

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
