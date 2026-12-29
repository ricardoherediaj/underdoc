"""Classify a pull request as risk:low or risk:high from the paths it changes.

risk:low PRs merge themselves once CI is green; risk:high PRs wait for Ricardo.
Edit the two pattern lists below to move a path between tiers. A path that
matches no pattern is high, and HIGH wins over LOW for the same path, so a
README inside packages/ or voice/ stays high. This file lives under scripts/
and the workflow under .github/, both high: a PR cannot lower its own bar.

Patterns use pathlib full_match syntax (`**` spans folders) and are matched
against the lowercased path. AGENTS.md, CLAUDE.md, .agents/ and .claude/ are high: they steer every
agent, so an agent must not rewrite its own rules and merge that unreviewed.

Usage: changed paths on stdin, one per line. Prints a Markdown summary and,
when GITHUB_OUTPUT is set, writes `tier=low|high` to it.
"""

import os
import sys
from pathlib import PurePosixPath

HIGH = (
    ".github/**",
    "scripts/**",
    "src/**",
    "packages/**",
    "voice/**",
    "tests/**",
    "dockerfile",
    "makefile",
    "init.sh",
    "pyproject.toml",
    "uv.lock",
    ".mcp.json",
    ".env.sample",
    "**/agents.md",
    "**/claude.md",
    ".agents/**",
    ".claude/**",
    "**/*deploy*",
    "**/*deploy*/**",
    "**/*substack*",
    "**/*substack*/**",
)

LOW = (
    "docs/**",
    "**/*.md",
    "feature_list.json",
    "**/*.png",
    "**/*.svg",
    "specs/*.json",
)


def classify_path(path: str) -> tuple[str, str]:
    """Return (tier, matched pattern) for one path."""
    p = PurePosixPath(path.strip().lower())
    for pattern in HIGH:
        if p.full_match(pattern):
            return "high", pattern
    for pattern in LOW:
        if p.full_match(pattern):
            return "low", pattern
    return "high", "(no pattern: default high)"


def classify(paths: list[str]) -> tuple[str, list[tuple[str, str, str]]]:
    """Return the PR tier and (path, tier, pattern) per path. No paths is high."""
    rows = [(path, *classify_path(path)) for path in paths if path.strip()]
    if not rows:
        return "high", []
    tier = "low" if all(tier == "low" for _, tier, _ in rows) else "high"
    return tier, rows


def summary(tier: str, rows: list[tuple[str, str, str]]) -> str:
    lines = [f"## Risk tier: risk:{tier}", ""]
    if not rows:
        lines.append("No changed paths found: defaulting to high.")
        return "\n".join(lines)
    lines += ["| Path | Tier | Matched |", "| --- | --- | --- |"]
    lines += [f"| `{path}` | {t} | `{pattern}` |" for path, t, pattern in rows]
    return "\n".join(lines)


def main() -> int:
    tier, rows = classify(sys.stdin.read().splitlines())
    print(summary(tier, rows))
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as f:
            f.write(f"tier={tier}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
