# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-13)

- Passing features: s0-001 to s0-006, s3-001, s3-002, s3-004, s4-001, s4-003, cert-001, cert-003 (13 of 25).
- In progress: s4-002 Descope (provider wired in `src/server.py`; the 401-without-token / 200-with-token test and the Cloud Run env + redeploy are missing).
- Not passing yet, partial work: s3-006 Opik (only Brown traces confirmed, and they go to "Default Project"); s3-007 evals (validation smoke run done, full baseline not run).
- Local, uncommitted on `main`: `.mcp.json` points Brown at `configs/underdoc-gemini.yaml`; new `tests/test_auth.py`; Descope settings in `src/config/settings.py` and `src/server.py`; Nova Opik test fix. Needs a branch and PRs (one feature per PR).
- Writer: Brown now runs on Gemini 3.7 Flash through Vertex AI (`aiplatform.googleapis.com` enabled on `nova-brown`, ADC quota project set). OpenCode Go balance is empty; `underdoc-luna.yaml` stays available if it is topped up. Cost is about 0.75 / 3.75 USD per 1M tokens in/out.
- Substack: first real draft created by `create_substack_draft` (id 229059342, session from Chrome). Delete it from Substack.
- Certification (`check_certification.py --strict`) passed with 7/4 custom features before s4-002 and s3-006 were corrected back; expect 5/4 now (cloud-deploy, code-quality-ci-docker, custom-data, resources, third-party-apis). Still passes.
- Eval smoke run (validation split, 2 posts, Gemini writer and Gemini judge): voice_adherence 1.0 on all six criteria, user_intent 1.0, follows_gt content 0.75 and 0.625, flow 0.0 and structure 0.0. Output: `packages/brown/outputs/s1/underdoc-smoke-r1/scores.json` (gitignored).
- Eval caveats: the judge is the same model as the writer (self-preference bias); voice at a flat 1.0 means the judge does not separate good from bad yet; flow/structure at 0.0 on both posts may be a judge or parsing problem, not a real score; one repeat means no noise estimate.
- Secrets pasted in chat this session (Opik key, Descope management key, Substack cookie shown in tool output): rotate them.
- Open PRs: #21 diagram generator, deferred.
- Cloud: billing upgraded, 5 euro budget on project `nova-brown`. Nova's cloud database is Neon (secret `nova-database-url`).

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or an Orca worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-003. Code is merged; its evidence needs an interactive Claude Code run where Ricardo declines the angle once, sees the revision as a diff, then accepts. Passing s3-003 also lifts custom features to 4/4.
- Current blocker: none for code. s3-003 still needs Ricardo's decline-then-accept run in an MCP client with elicitation (Claude Code limit reached this session; Hermes cannot answer elicitations).
- Next: (1) branch the local changes into PRs; (2) fix the eval judge before the full baseline (different judge model from the writer, check why flow/structure score 0.0); (3) full 26-post baseline with repeats for noise; (4) finish s4-002 (HTTP 401/200 test, Cloud Run env); (5) s3-006 with one named Opik project; (6) first post: "How I built an MCP server that writes and publishes posts for me" (brief needs Story, Number, Mistake, Stance from Ricardo); (7) cert-002 last.
- Later: Haiku fallback when the writer hits `content_filter`, the Brown Mermaid media node failure, mount `substack-session-cookie` on Cloud Run, the survival score, the 15-day runner.

## Remaining plan

In rough order; each item is a feature in `feature_list.json` unless noted.

1. PRs for this session's local changes (Gemini config, Nova test fix, Descope wiring).
2. s3-007 evals: separate judge model, debug the 0.0 flow/structure scores, full baseline with noise, then a CI regression gate.
3. s4-002 Descope: token tests and Cloud Run config.
4. s3-006 Opik traces for Nova, Brown and Underdoc in one project.
5. s3-003 interactive approval run (declined, then accepted).
6. First post through the pipeline; s0-007 Substack cookie check from a Cloud Run job.
7. Haiku fallback on `content_filter`; Brown Mermaid media node failure.
8. 15-day runner (s0-008, then s5-001); s3-008 section survival.
9. cert-002 certification submission (last).

## Session record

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
