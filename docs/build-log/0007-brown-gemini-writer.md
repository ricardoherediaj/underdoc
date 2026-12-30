# 0007 - Run Brown on Gemini 3.7 Flash through Vertex AI

Status: accepted 2026-12-20

## Context

[0003](0003-brown-luna-writer.md) pointed Brown's `CONFIG_FILE` at `packages/brown/configs/underdoc-luna.yaml`, with `opencode_go:gpt-6-luna` writing and editing through OpenCode Go (merged in PR #22 on 2026-12-12). The session of 2026-12-12/13 set out to replace OpenCode Go and moved Brown to Gemini 3.7 Flash on Vertex AI. PR #31 brought that change to `main` on 2026-12-20.

## Decision

Add `packages/brown/configs/underdoc-gemini.yaml`, with `google_genai:gemini-3.7-flash` on all six nodes (`generate_media_items`, including its Mermaid tool, `write_article`, `review_article`, `edit_article`, `review_selected_text`, `edit_selected_text`) and `slop_gate.enabled: true`. Point the `brown` server's `CONFIG_FILE` in `.mcp.json` at it instead of `underdoc-luna.yaml`. Gemini is reached through Vertex AI with `GOOGLE_GENAI_USE_VERTEXAI=true` and `GOOGLE_CLOUD_PROJECT` in `.env`. Brown workflow code does not change.

## Alternatives rejected

- Keep `underdoc-luna.yaml` as the default. Rejected: it depends on OpenCode Go, which this change set out to replace. PR #31 and the session record give no further reason and no side-by-side comparison of the two writers.

## Consequences

- `underdoc-luna.yaml`, `underdoc-fallback.yaml` and `underdoc-glm.yaml` stay in the repo. To switch, set `CONFIG_FILE` in `.mcp.json` to one of them and restart the `brown` MCP server.
- Gemini calls on Vertex AI are billed. Cost and budget status are in [progress.md](../../progress.md).
- The eval runner uses this config by default (`DEFAULT_BROWN_CONFIG` in `evals/judges.py`).
- Writer and reviewer are the same model.
- The 2026-12-12 bake-off recorded in 0003 did not include Gemini.
