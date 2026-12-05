# 0002 - Implement the Substack draft calls in Python instead of using substack-mcp

Status: accepted 2026-12-05

## Context

s3-004 needs Underdoc to create a Substack draft with its body structure and uploaded images, and never publish. `docs/product/capstone-plan.md` leaves the integration approach open ("decided in S3") between calling `marcomoauro/substack-mcp` as an MCP client and reimplementing the few calls Underdoc needs. The plan also asks, if substack-mcp is used, that its version be pinned, and that publishing stay disabled.

The actual package was inspected on 2026-12-05 (github.com/marcomoauro/substack-mcp, main at c148a3b): it is a Node.js ESM MCP server published to npm as `substack-mcp` and to Docker Hub, with 27 tools including `publish_draft`, speaking stdio. It talks to Substack's unofficial web API with a session cookie: `POST {publication}/api/v1/image` uploads an image encoded as a data URI, and `POST {publication}/api/v1/drafts` creates a draft from a JSON body whose `draft_body` is a stringified ProseMirror document. Underdoc is a Python 3.14 FastMCP server, deployed later as a container on Cloud Run (s4-003).

## Decision

Implement the two calls Underdoc needs in Python behind one small interface, `src/utils/substack.py`: `upload_image` and `create_draft`. Do not depend on substack-mcp.

- Publishing is impossible by construction, not by configuration: the interface has no publish method, and the HTTP client refuses every endpoint except `/api/v1/image` and `/api/v1/drafts`. Tests prove both.
- Testable offline: the tool takes the client as an argument, so tests inject a fake; no Node process and no network.
- Fewer dependencies and one runtime: Python only. substack-mcp would add Node.js (plus an npm install or a Docker image) beside Python in the same container.
- Clear auth failure: the client reads `SUBSTACK_PUBLICATION_URL`, `SUBSTACK_SESSION_TOKEN` and `SUBSTACK_USER_ID` from settings and raises a named error that lists what is missing.

The tool takes the body as Markdown (Brown writes Markdown), converts it to Substack's document structure with `markdown-it-py`, uploads every referenced image first, and creates the draft afterwards.

## Alternatives rejected

- (a) Call substack-mcp as an MCP client over stdio. Rejected: it adds a Node.js runtime and a second MCP server to the container; the upstream tool list includes `publish_draft`, so "publishing disabled" could only be a filter we maintain around a process that can still publish; offline tests would need the Node package running.
- Vendor or fork substack-mcp. Rejected: same runtime cost, and it puts JavaScript code we would own inside a Python repo.
- Use an existing Python Substack library. Rejected: the ones seen (for example `python-substack`) are stale and model the API differently; Underdoc needs two POSTs, not a client library.

## Consequences

- Underdoc owns two Substack endpoints plus the cookie header. If Substack changes them, one module changes.
- The draft URL is constructed as `{publication}/publish/post/{id}` and is unverified against the real API until the manual run, which is blocked on s0-007 (cookie auth from the cloud) and on Ricardo.
- No version pin is needed because substack-mcp is not a dependency; the plan's pin requirement applies only to option (a).
- The cookie and the unofficial endpoints can break at any time, so a Substack failure must never block a post. Amended 2026-12-06: when any Substack call fails (missing or rejected cookie, HTTP error, unexpected answer), `create_substack_draft` writes `substack-export.html` next to the article and returns `status: "exported"` with the reason (cookie redacted), the export path and the images to upload by hand. Content errors (missing image, unsupported Markdown) still fail before any call, since the export cannot fix them. Cookie handling: [docs/runbooks/substack-cookie.md](../runbooks/substack-cookie.md).
- Auth is still unverified (s0-007). Nothing here calls the real Substack API in tests, and no code path publishes.
