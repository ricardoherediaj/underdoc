# 0006 - One review procedure for every reviewer

Status: proposed 2026-12-29 (accepted when Ricardo merges it)

## Context

Rule 12 of `AGENTS.md` asks for an independent review of every `risk:high` PR, but did not say how to do one or who asks for it. The two reviews of #56 needed a long written brief each. The first found four real gaps that the author had missed.

## Decision

- The procedure lives in `.agents/skills/pr-review/SKILL.md`, adapted from GitLab's `mr-review` skill (MIT). Rule 12 links to it, so an agent without skill support reads it as a file. `.claude/skills/pr-review` is a link to it.
- Findings are blocking or non-blocking. One blocking finding means "needs changes".
- The reviewer runs the checks, not only the diff, and never edits or merges.
- The author asks for the review when the checks are green.
- `.agents/` and `.claude/` are `risk:high`: a Markdown file there steers agents, and before this change it would have merged itself.

## Consequences

- A review brief can be one line: the PR number and this skill.
- A skill may not load by itself in every client. The link in rule 12 is what makes it apply.
- `scripts/risk_tier.py` runs from the base branch, so the new tier applies from the next PR.
