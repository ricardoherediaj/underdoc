# MCP API

Reference for the Underdoc MCP server (`src/`): the resources it exposes, the prompt that starts a post, and the tools it registers. The README is the front door, this file is the manual.

## Resources

Every file under `voice/` is a `FileResource` with a `voice://` URI that mirrors its path. The server registers 42 resources at startup:

- `voice://skill/SKILL.md`: the writer skill.
- `voice://skill/references/<name>.md`: the 13 voice reference files.
- `voice://corpus/<date-slug>.md`: the 26 published posts.
- `voice://pipeline/article_guideline.md`: the brief template.
- `voice://corpus`: an index of the published posts, with each one's resource URI.

A missing `voice/` folder fails at startup and the message says to set `UNDERDOC_HARNESS_PATH` to the voice folder.

## Prompt

### `post_angle_and_structure`

Turns an approved post idea into an angle and a structure, then stops for Ricardo's approval before any writing. It takes one free-text `request` rather than one parameter per value, because clients disagree on how to pass arguments. Inline `bucket:<slug>` and `examples:<a,b>` words are read as options wherever they appear in the request, and everything else is the post idea. The prompt inlines `voice://skill/SKILL.md`, `voice://skill/references/voice-structure.md`, the structure reference for the bucket and the chosen corpus posts, so the voice reaches the model as context. It orders the client LLM to call `approve_angle_and_structure` before any writing or draft tool.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `request` | string | required | The post idea as free text, with optional `bucket:<slug>` and `examples:<a,b>` words inside it. |

`bucket` is one of `builds`, `explainers`, `bridge` or `field-notes`, and defaults to `builds`. `examples` is a comma-separated list of corpus post names, for example `2026-08-17-a-greek-god-and-two-cetaceans-to`, and defaults to the two most recent posts. Any other word stays part of the idea.

## Tools

### `approve_angle_and_structure`

The human-in-the-loop gate. It sends the proposal to Ricardo through MCP elicitation and returns `approved`, `revise` (with his feedback), `cancelled` or `unsupported`. Only `approved` allows writing. On `revise` the next proposal is shown as a unified diff against the previous one.

It supports both protocol eras. On the 2025 handshake versions the server pushes the elicitation mid-call. On 2026-07-28 it returns an input request and the client calls the tool again with the answer. A client without elicitation support fails closed.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `angle` | string | required | The thesis and the takeaway. |
| `structure` | string | required | One line per section. |
| `previous_angle` | string | none | The last rejected angle. When given, the proposal is shown as a diff. |
| `previous_structure` | string | none | The last rejected structure, same purpose. |

### `create_substack_draft`

Uploads every image the Markdown body references, then creates the Substack draft and returns `status: "draft_created"` with its id, URL, title and the number of images uploaded. A missing image or unsupported Markdown fails loudly before any Substack call. If a Substack call fails (missing or expired cookie, HTTP error, unexpected answer), the post still ships: it writes `substack-export.html` into `base_dir` and returns `status: "exported"` with `error` (no secrets), `export_path` and `images_to_upload`. See [the cookie runbook](runbooks/substack-cookie.md). The session cookie comes from the local Chrome profile when available, else from `SUBSTACK_SESSION_TOKEN` (Secret Manager on Cloud Run); `session_source` says which (`chrome`, `env` or `null`). It never publishes: the client interface has no publish method and the HTTP client refuses every endpoint except image upload and draft creation.

| Parameter | Type | Default | What it is |
| --- | --- | --- | --- |
| `title` | string | required | The draft title. |
| `body` | string | required | Markdown: headings, paragraphs, lists, quotes, code fences and images. Each image goes alone on its line. |
| `subtitle` | string | none | Optional subtitle. |
| `base_dir` | string | server working directory | The article's folder: relative image paths resolve here and the fallback export is written here. |

## Calling from a client

Claude Code lists the prompt as `/mcp__underdoc__post_angle_and_structure`. It passes only the first word of the command line to the server, so put any options first, and the prompt tells the model to take the full sentence you typed as the idea. Other clients expose prompts their own way, usually in a prompt or slash-command menu, and pass the whole request.

```text
/mcp__underdoc__post_angle_and_structure bucket:builds Why my server enforces approval in a tool, not in the prompt
```

The tools work from any client that supports elicitation. Without it, `approve_angle_and_structure` returns `unsupported` and the chain stops.
