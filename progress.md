# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-12)

- Passing features: s0-001 to s0-006, s3-001, s3-002, s4-001, cert-001, cert-003 (11 of 25).
- Merged on `main` today (squash): #26 risk tiers (`Risk tier` is a required check on `main`), #25 harness refresh, #27 incident evals (`docs/incidents.md`, 7 regression tests), #24 Cloud Run CD (`underdoc-mcp-server` in `europe-west1`, deployed and private; the first run succeeded), #28 brief gate (Story, Number, Mistake and Stance required before Brown drafts), #22 GPT-6 Luna as Brown's writer, #23 Substack fallback (session from local Chrome, then `SUBSTACK_SESSION_TOKEN`, then a ready-to-paste export), #20 README diagram.
- Open PRs: #21 diagram generator, deferred.
- Merged but not passing yet: s3-003 HITL approval (PRs #10, #11, #17) and the s3-004 Substack draft tool (PRs #9, #23). Each still needs a manual run.
- Writer bake-off (2026-12-12): GPT-6 Luna (`opencode_go:gpt-6-luna`) stays the default writer and editor; `claude-haiku-5-5` is the recommended fallback; `deepseek-v4-pro` refused 7 of 8 posts with `content_filter` (ADR 0003).
- Cloud: billing upgraded, 5 euro budget on project `nova-brown`. Nova's cloud database is Neon (secret `nova-database-url`).
- Certification: `check_certification.py --strict` fails on one item, custom features 3/4.

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or an Orca worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-003. Code is merged; its evidence needs an interactive Claude Code run where Ricardo declines the angle once, sees the revision as a diff, then accepts. Passing s3-003 also lifts custom features to 4/4.
- Current blocker: the approval feature (s3-003) needs Ricardo's decline-then-accept run in Claude Code; until then certification stays at custom features 3/4.
- Next: that run, then submit the certification (cert-002), then the first post through the pipeline.
- Later: Haiku fallback when the writer hits `content_filter`, the Brown Mermaid media node failure, mount `substack-session-cookie` on Cloud Run, Opik traces and the survival score, the 15-day runner, Descope login.

## Remaining plan

In rough order; each item is a feature in `feature_list.json` unless noted.

1. s3-003 interactive approval run (declined, then accepted).
2. cert-002 certification submission.
3. First post through the pipeline; s3-004 real draft run; s0-007 Substack cookie check from a Cloud Run job (needs `substack-session-cookie` mounted).
4. Haiku fallback on `content_filter`; fix the Brown Mermaid media node failure.
5. s3-006 Opik traces for Nova, Brown and Underdoc; s3-007 offline evals on the 26 corpus posts; s3-008 online section-survival score.
6. 15-day runner: one post every 15 days produced through the pipeline (s0-008, then s5-001).
7. s4-002 Descope login in front of the Cloud Run server.

## Session record

### 2026-12-12 merge day

- Goal: merge the open PR queue and record where the project stands.
- Completed: merged #20, #22, #23, #24, #25, #26, #27 and #28 (squash); ran the writer bake-off; deferred #21.
- Verification run: CI on each PR; the Cloud Run deploy workflow's first run succeeded; `./init.sh --quick` on this branch.
- Evidence recorded: results are in each PR description. No feature changed to `passing`.
- Known risks: Brown's Mermaid media node fails on some posts; no writer fallback yet when Luna returns `content_filter`.
- Next best action: Ricardo runs the s3-003 decline-then-accept approval in Claude Code, then submits the certification.

### 2026-12-12 harness refresh

- Goal: bring the harness docs in line with `main` and GitHub, and prune AGENTS.md toward goals, reasons and judgment rules.
- Completed: rewrote this file's current state and moved the history to `docs/build-log/session-log.md`; updated s3-003, s3-004, s4-003 and s0-007 in `feature_list.json`; pruned AGENTS.md and aligned `docs/harness.md`.
- Verification run: `./init.sh --quick`, `uv run python scripts/check_feature_list.py`, `uv run python scripts/check_certification.py --strict`.
- Evidence recorded: results are in the PR description (branch `chore/harness-refresh`). No feature changed to `passing`.
- Commits: one docs commit on `chore/harness-refresh`.
- Known risks: none in code; this branch touches docs and `feature_list.json` only.
- Next best action: Ricardo merges the open PRs, then runs the s3-003 interactive approval.
