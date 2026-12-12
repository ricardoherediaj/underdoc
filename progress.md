# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-12)

- Passing features: s0-001 to s0-006, s3-001, s3-002, s4-001, cert-001, cert-003 (11 of 25).
- Merged on `main` but not passing yet: s3-003 HITL approval (PRs #10, #11, #17) and the s3-004 Substack draft tool (PR #9). Each still needs a manual run, listed below.
- Also on `main`: Cloud Run HTTP transport (PR #13), Nova chat models through OpenCode Go (PR #16), the first-person README (PRs #18, #19).
- Open PRs, waiting on Ricardo to review and merge: #20 README architecture diagram, #21 diagram generator, #22 Brown writes with GPT-6 Luna, #23 s3-004 export fallback when the Substack API fails, #24 Cloud Run deploy from GitHub Actions (s4-003).
- Writer and editor model: Brown uses `opencode_go:gpt-6-luna` (`packages/brown/configs/underdoc-luna.yaml`, the `.mcp.json` default) because DeepSeek V4 Pro refused most posts with `content_filter`; Claude Haiku 5.5 is the recommended fallback (ADR 0003, PR #22).
- Cloud: the 2026-12-06 trial deadline passed. Billing was upgraded and a 5 euro budget is set on project `nova-brown`. Nova's cloud database is Neon (secret `nova-database-url`); Cloud SQL was deleted.
- Certification: `check_certification.py --strict` fails on one item, custom features 3/4.

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or an Orca worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`).
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-003. Code is merged; its evidence needs an interactive Claude Code run where Ricardo declines the angle once, sees the revision as a diff, then accepts. Passing s3-003 also lifts custom features to 4/4.
- Current blocker: s3-003 and s3-004 wait on manual runs only Ricardo can do (the interactive approval, and a real Substack draft with his cookie). PRs #20 to #24 wait on his review.

## Remaining plan

In rough order; each item is a feature in `feature_list.json` unless noted.

1. s3-003 interactive approval run (declined, then accepted).
2. s3-004 real draft run, after PR #23 merges; s0-007 Substack cookie check from a Cloud Run job.
3. s4-003 Cloud Run deploy (PR #24), then s4-002 Descope login in front of it.
4. s3-006 Opik traces for Nova, Brown and Underdoc.
5. s3-007 offline evals on the 26 corpus posts; s3-008 online section-survival score.
6. 15-day runner: one post every 15 days produced through the pipeline (s0-008, then s5-001).
7. cert-002 certification submission.

## Session record

### 2026-12-12 harness refresh

- Goal: bring the harness docs in line with `main` and GitHub, and prune AGENTS.md toward goals, reasons and judgment rules.
- Completed: rewrote this file's current state and moved the history to `docs/build-log/session-log.md`; updated s3-003, s3-004, s4-003 and s0-007 in `feature_list.json`; pruned AGENTS.md and aligned `docs/harness.md`.
- Verification run: `./init.sh --quick`, `uv run python scripts/check_feature_list.py`, `uv run python scripts/check_certification.py --strict`.
- Evidence recorded: results are in the PR description (branch `chore/harness-refresh`). No feature changed to `passing`.
- Commits: one docs commit on `chore/harness-refresh`.
- Known risks: none in code; this branch touches docs and `feature_list.json` only.
- Next best action: Ricardo merges the open PRs, then runs the s3-003 interactive approval.
