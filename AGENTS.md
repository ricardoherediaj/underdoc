# AGENTS.md

Underdoc turns an approved post idea into a Substack draft in Ricardo's voice that invents nothing. It combines Nova (research agent MCP), Brown (LangGraph writing workflow) and a capstone FastMCP server (root `src/`), with the voice rules in `voice/`. It is also the capstone for the Agentic AI Engineering course (Part 4 certification). This file is a router: follow the links for detail.

## Start of session

Read `progress.md` (current state, blocker, next action) and `feature_list.json` (what is passing and why), then run `./init.sh --quick` (plain `./init.sh` also runs `uv sync`). If the baseline fails, fix it before new work, so a new failure is never mixed with an old one.

## Rules

Each rule says when it applies and why.

1. One feature `in_progress` per branch or worktree, so state in `feature_list.json` stays unambiguous. Mark the others `blocked` or `not_started`.
2. A feature is `passing` only with its verification commands and observed results in `evidence`; `scripts/check_feature_list.py` enforces it. A claim without a result cannot be checked by the next session.
3. Do not remove, weaken or skip a test or verification step to get green; it hides the failure instead of fixing it.
4. Extend Nova and Brown (new tools, new guideline sources, replaced inputs); do not rewrite their workflows. They are course code imported with git subtree; keeping their workflows intact keeps them comparable with the course.
5. Voice rules live only in `voice/`; Brown and the judges read them from there. A copy elsewhere drifts.
6. No secrets in the repo: it is public. `.env` stays local; `.env.sample` holds fake values only.
7. Substack tools create drafts only and publishing stays disabled. Ricardo publishes by hand.
8. Agent session transcripts, from any client, are never an input and never committed: they hold private context.
9. Conventional commits, with no AI attribution or Co-Authored-By lines even if a tool adds them by default. This is Ricardo's standing rule for his repos.
10. The repo is the system of record. Engram keeps the why and pointers; when they disagree, the repo wins.
11. Use SDD (file-based openspec artifacts, linked to a feature id) when a feature is large or ambiguous enough that a written spec saves rework. Small features go straight to code.
12. Every `risk:high` PR gets one independent review of the finished diff before it is merged (look hardest at auth, deploy, secrets, Substack calls and data loss); the author misses their own blind spots. The author asks for it when the checks are green (or asks Ricardo, when starting another agent needs a yes). The reviewer is a different agent or person from the author, follows [.agents/skills/pr-review/SKILL.md](.agents/skills/pr-review/SKILL.md) (a plain file: read it even if your client has no skills) and posts the result on the PR with `gh pr review --comment`: who reviewed (agent and model, or person) and that they did not write the change, the full commit SHA, what was checked, the blocking and non-blocking findings or "none", and a verdict, "ready to merge" or "needs changes". Everyone here posts from one GitHub account, so without those lines a self-review looks the same as an independent one. A push after the review makes it out of date: the new head commit needs its own review. Voice changes count only if the evals beat the baseline by more than the measured noise.
13. Each PR does one job and is small enough to review in one sitting; split it when it does two. Its description fills in every section of [.github/pull_request_template.md](.github/pull_request_template.md): why, what changed, how it was checked (commands and results) and review notes. `gh pr create --body` skips the template, so copy its headings. Reason: a reviewer should know the problem and where to start before reading the diff. `risk:low` PRs merge themselves when green; `risk:high` PRs are merged by Ricardo once all checks are green and a review of the head commit says "ready to merge" (rule 12). Agents fix failing checks, stop when the PR is green, and never merge.
14. Parallel agents use one git worktree each (outside `/tmp`), each with its own `.codegraph/` index, so they never share a working tree or an index. Any tool may create it. In a new one, run the full `./init.sh` first; the tests need no `.env`, so link it only for work that calls real services.
15. Delegating to subagents is optional: use it when reading or checking would flood the main context, not by default.
16. Feature PRs do not edit `progress.md`; it is updated once per session in a docs PR. Parallel PRs that each edit it conflict with one another.

## Any orchestrator

The harness lives in this repo and works the same from any orchestrator, client or plain terminal. Rules about who does what name roles (author, reviewer, Ricardo), never an orchestrator. Tools named here, such as Engram or CodeGraph, are helpers: if yours lacks one, the rule still holds without it. An orchestrator only opens worktrees, starts agents and calls the repo's own commands (`./init.sh`, `gh`); a rule or check that exists only in its settings is lost when the tool changes.

## Blockers in unattended runs

When you cannot continue without a person (a login, a decision, a manual run), stop the blocked work, write the blocker in the PR description, and under "Current blocker" in `progress.md` in the session's docs PR (rule 16). Do not work around it.

## End of session (clean state)

- `./init.sh --quick` passes.
- `progress.md` (current state, a short session record) and `feature_list.json` match what is true.
- No feature is `passing` without evidence.
- Unfinished work and blockers are recorded, so the next session can continue without asking.

## Merging by risk tier

After the 6 CI checks pass, the `Risk tier` job labels each same-repo PR from the paths it changes ([scripts/risk_tier.py](scripts/risk_tier.py)). `risk:low` (docs, Markdown except `AGENTS.md` and `CLAUDE.md`, images, `feature_list.json`) merges itself (squash); `risk:high` (code, packages, voice, scripts, tests, CI, deploy, Substack, agent rules, anything unlisted) is merged by Ricardo once all checks are green and a review of the head commit says "ready to merge" (rule 12). Agents stop at green and never merge. Reason: agents open PRs faster than Ricardo reviews them, and a docs change does not need the review a code or deploy change does.

## Where things are

- Plan: [docs/product/capstone-plan.md](docs/product/capstone-plan.md)
- How the harness layers fit: [docs/harness.md](docs/harness.md)
- Decisions (one ADR each) and the session archive: [docs/build-log/](docs/build-log/)
- Session handoff: [progress.md](progress.md)
- Feature state and evidence: [feature_list.json](feature_list.json)
- Startup and baseline verification: [init.sh](init.sh)
- Harness checks (feature list, certification): [scripts/](scripts/)
- Repo skills, for any agent: [.agents/skills/](.agents/skills/). `.claude/skills/` only links to them, for Claude Code
- `src/` is the capstone FastMCP server (course template layout, `uv run python -m src.server`); `make help` lists the commands. MCP API: [docs/mcp-api.md](docs/mcp-api.md)
- `packages/nova` (research agent) and `packages/brown` (writing workflow): course code imported with git subtree; each has its own tests, run by `init.sh`
- `voice/`: the canonical voice (skill rules, `checks/check.py` gates, brief template in `pipeline/`, corpus). `UNDERDOC_HARNESS_PATH` points here; `init.sh` sets it when unset. The `underdoc-writer` skill reads `voice/skill/`
- `drafts/<slug>/`: local post drafts, gitignored (the repo is public). `evals/` is planned (s3-007)
- Claude Code Stop hook (`.claude/settings.json` + `scripts/stop_hook.sh`): with uncommitted changes, it stops an agent once from ending its turn while `./init.sh --quick` fails. Other clients have no such hook: run the command yourself before you stop. CI runs the same checks on every PR, whatever tool wrote it

## Definition of done

A feature is done when the target behavior is implemented, every command in its `verification` ran with the result in `evidence`, `./init.sh` passes, `progress.md` and `feature_list.json` are updated, and the change is a small PR with the verification results in its description.
