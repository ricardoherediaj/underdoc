# Progress

Session handoff. Keep it short: older session records, the October plan and early decisions live in [docs/build-log/session-log.md](docs/build-log/session-log.md).

## Current state (2026-12-30)

- Passing features: s0-001 to s0-007, s2-001, s3-001, s3-002, s3-004, s3-006, s3-008, s4-001, s4-002, s4-003, cert-001, cert-003 (18 of 25).
- Certification: Ricardo submitted it on 2026-12-27. The course says it answers within 7 days. Until then keep `main` green and the repo public. cert-002 is still `not_started` in `feature_list.json`; its evidence has to be recorded there.
- Blocked: s3-003. The interview and the approval worked on screen in a real run on 2026-12-26. Rejecting an angle by hand and seeing the revision as a diff is still untested. Approving with feedback counts as approved, so it does not show the diff.
- In progress: s3-007 evals. The dataset, the runner and the judges (`supported_facts`, `likeness`) are merged (#41, #44, #51), and so is the fix that stops chance gains and stale judge scores from counting (#53). The baseline and noise runs are not done.
- Recently merged: #53 (eval comparisons), #56 (orchestrator-independent harness), #57 (review skill), #58 (common tech acronyms are no longer expanded).
- Open PRs, all `risk:high`: #59 (`fact_checker` node), #60 (voice rules against staged drama), #61 (acronym guardrail and eval leakage check).
- Not started: s0-008, s2-002, s3-005, s5-001, cert-002.
- Voice, the open problem: Brown's drafts do not sound like Ricardo yet. Two attempts on 2026-12-26 did not fix it, and Brown was not changed. Do not use `voice_adherence` to compare voices; see [build log 0004](docs/build-log/0004-voice-judge-calibration.md).
- Error analysis: on 2026-12-28 Ricardo read 27 sections of five Brown drafts and noted the first problem in each (10 marked as failed). The six groups first proposed were split and named: the 9 failure categories of s3-007 (axial coding) were closed on 2026-12-30. #58 fixed the acronym expansion rule.
- Posts: two Substack drafts are ready for Ricardo's edit (building Underdoc, learning AI without FOMO). Neither is published, so s0-008 stays open.
- Writer: Brown runs on Gemini 3.7 Flash through Vertex AI, which is billed. One draft costs about $0.21 to $0.24 until 2026-12-31; the price doubles on 2027-01-01. The 5 euro budget on `nova-brown` is an alert, not a cap. Paid runs are stopped until Ricardo sets a monthly limit.
- Hosted server: public at the IAM layer, and Descope is its only gate. Never roll back to a pre-#33 revision. `DESCOPE_ALLOWED_CLIENTS` now lists one client. The service has no Substack session, so drafts are created from the laptop.
- Substack cookie: the Cloud Run job `substack-cookie-check` passed with the real cookie on 2026-12-27 (s0-007).
- Secrets to rotate, with no record that it was done: the Opik key, the Descope management key and the Substack cookie (2026-12-13).

## Current verified state

- Repo root: the `underdoc` repo (uv workspace, Python 3.14.0, public `ricardoherediaj/underdoc`), or a worktree of it.
- Startup path: `./init.sh` (`./init.sh --quick` skips `uv sync`). In a new worktree run the full one first: without it two interview tests fail because Brown is not installed.
- Verification path: `./init.sh` runs the feature-list check, ruff, the root, Nova, Brown and voice-gate tests, and the certification report. `uv run python scripts/check_certification.py --strict` is the certification gate.
- Highest-priority unfinished feature: s3-007 (evals).
- Current blocker: s3-003 needs Ricardo's run in Claude Code: decline once, see the diff, accept. Paid eval runs wait for a monthly limit.
- Next: (1) review and merge the open PRs; (2) fix the failure categories, in this order: brief or rule, code check, pipeline change, judge last; (3) agree a monthly limit, then run the s3-007 baseline.

## Remaining plan

1. s3-007: checks from the failure categories, judges tested on sentences labelled by Ricardo, then the baseline and the noise run.
2. s3-003: the manual rejection run, with its evidence.
3. s0-008: first real post published from this repo. Then s2-002, s3-005 and s5-001.
4. Later: Brown's Mermaid media node failure, test runs that send traces to the real Opik project, login on Nova's upload page, the 15-day runner.

## Session record

### 2026-12-30 docs synced with main

- Goal: make the docs match `main`.
- Completed: ADR 0007 (Brown on Gemini), ADR statuses, this file, stale notes in `feature_list.json`, the Cloud Run runbook and incident 6. No feature changed status.
- Next best action: review the open PRs.

### 2026-12-29 state brought up to date

- Goal: make this file match what is true. It still described 2026-12-20.
- Completed: rewrote the current state, the verified state and the plan; moved the records of 2026-12-12 to 2026-12-20 to the [session log](docs/build-log/session-log.md) unchanged. Removed the old local worktrees; every branch was kept, and uncommitted work was copied to a local backup folder first.
- Verification run: `./init.sh` Baseline OK (root 241, Nova 42, Brown 340 and 3 skipped, voice gates OK, certification 7/4).
- Evidence recorded: none. No feature changed status.
- Known risks: some unmerged eval work exists only in that local backup (code checks, a fact checker, writer benchmark settings).
- Next best action: Ricardo names the failure groups.

### 2026-12-26 to 2026-12-28 summary

- Merged: the finish line (#42), the PR standard (#43), the eval runner and judges (#41, #44, #51), the author interview (#45), Nova's repo reader (#46), the README (#47, #52, #54), public voice rules without private details (#48), the Substack cookie check (#49, #50) and the survival script (#30).
- Tested and not adopted: fewer voice rules with more example posts, and a last step that rewrites the draft in Ricardo's voice.
- Results and commands are in each PR description and in `feature_list.json`.
