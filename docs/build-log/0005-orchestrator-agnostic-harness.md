# 0005 - Keep the harness independent of the orchestrator

Status: proposed 2026-12-29 (accepted when Ricardo merges it)

## Context

The harness was written while the agents ran in one orchestrator, and some rules named it or its bot. Ricardo now works from another one and wants the harness to work the same from any of them. Two files also disagreed on who merges `risk:high` PRs, and reviews of those PRs left no review on GitHub (#50 to #53).

## Decision

- The rules and checks live in the repo. An orchestrator opens worktrees, starts agents and calls the repo's commands.
- Ricardo merges `risk:high` PRs. `risk:low` PRs still merge themselves. Agents never merge.
- Every `risk:high` PR needs a review posted on it by someone other than the author, with the reviewer, the commit and a verdict. A later push needs a new review.
- GitHub requires a PR and the 6 CI checks to change `main`, for admins too.

## Consequences

- Changing orchestrator needs no change in the rules.
- The review and "agents never merge" are rules, not locks: agents and Ricardo share one GitHub account, so GitHub cannot tell them apart and cannot require an approval. A separate account for the agents would close that gap.
- A fix after a review costs a second review.
- This changes rules 8, 12, 13 and 14 of `AGENTS.md`, as ADR 0001 asks. Earlier rule changes (#26, #43) have no ADR.
