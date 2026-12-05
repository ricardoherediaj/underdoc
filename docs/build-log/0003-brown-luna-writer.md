# 0003 - Write and edit with GPT-6 Luna in Brown

Status: accepted 2026-12-06

## Context

Since 2026-10-24 Brown's writer and editor nodes (`write_article`, `edit_article`, `edit_selected_text`) ran on `opencode_go:deepseek-v4-pro` through `packages/brown/configs/underdoc-fallback.yaml`, the config `.mcp.json` passed to Brown. `deepseek-v4.1-flash` was already ruled out: it returns `content_filter` with no text on the full writer prompt (2026-10-22).

On 2026-12-05, on a real post, `deepseek-v4-pro` returned `content_filter` with no text twice, so Brown produced no article. A local config with `opencode_go:gpt-6-luna` on the three writer and editor nodes produced `article.md` on the second retry. Luna already ran the review nodes.

## Decision

Add `packages/brown/configs/underdoc-luna.yaml`: `underdoc-fallback.yaml` with `write_article`, `edit_article` and `edit_selected_text` on `opencode_go:gpt-6-luna`. Point the `brown` server's `CONFIG_FILE` in `.mcp.json` at it. Brown workflow code does not change; only the model ids in config do.

## Alternatives rejected

- Keep `deepseek-v4-pro` and retry. Rejected: two empty `content_filter` results on one real post; retries cost a full writer call each and may never pass.
- `deepseek-v4.1-flash`. Rejected: it filters the full writer prompt.
- `underdoc-glm.yaml` as the default. Rejected: GLM took about 43 minutes per post on the tuning set (2026-10-24).

## Consequences

- `underdoc-fallback.yaml` (DeepSeek V4 Pro) and `underdoc-glm.yaml` stay as fallbacks. To switch, set `CONFIG_FILE` in `.mcp.json` to one of them and restart the `brown` MCP server.
- Luna now writes, edits and reviews, so the reviewer is the same model as the writer. Voice quality on Luna is not yet measured against the 2026-10-24 baseline; the S1 eval targets in `packages/brown/Makefile` still run `underdoc-fallback.yaml`, and a Luna eval run is a follow-up.
- `tests/brown/models/test_opencode_go.py` checks that the new config parses with Luna as writer.
