# Runbook: the Substack session cookie

Substack has no official write API. `create_substack_draft` calls the unofficial web API (`POST {publication}/api/v1/image` and `POST {publication}/api/v1/drafts`) with a browser session cookie. The cookie expires, so this runbook covers getting it, storing it, noticing it expired and refreshing it. Background: [ADR 0002](../build-log/0002-substack-integration.md). Code: `src/utils/substack.py`.

## Where the session comes from

`create_substack_draft` looks for the session in this order and reports the one it used in `session_source`:

1. `chrome` (local): the `substack.sid` cookie for the publication in your local Chrome profile, read with `browser_cookie3`. On macOS the first read asks for Keychain access to "Chrome Safe Storage"; allow it. Being logged in to Substack in Chrome is enough, nothing to copy. Set `SUBSTACK_CHROME_COOKIE=false` to skip this step.
2. `env`: `SUBSTACK_SESSION_TOKEN` from the env file, or on Cloud Run from the Secret Manager secret `substack-session-cookie` (see "Where it lives").
3. No session, or any Substack call fails: the paste-ready export (see "If the API fails"), with `session_source` naming the session that was tried, or `null`.

The cookie value is never logged, printed or returned, whichever source it came from.

When the cookie is missing or expired the post still ships: the tool writes a ready-to-paste export instead of a draft (see "If the API fails" below).

## The settings

Read by `src/config/settings.py` from the env file:

| Setting | What it is |
| --- | --- |
| `SUBSTACK_PUBLICATION_URL` | The publication URL, for example `https://yourname.substack.com`. Requests go to this host. |
| `SUBSTACK_SESSION_TOKEN` | The value of the `substack.sid` cookie. Secret. Used when Chrome has no cookie (always on Cloud Run). |
| `SUBSTACK_CHROME_COOKIE` | `true` by default. `false` skips the local Chrome profile. |
| `SUBSTACK_USER_ID` | Your numeric Substack user id, used as the draft byline. Must be digits only. |

The client sends the token as both `substack.sid` and `connect.sid` in the `Cookie` header, so you only copy one value.

## Get the cookie

1. Log in to Substack in your browser.
2. Open your publication (the `SUBSTACK_PUBLICATION_URL` host).
3. Open DevTools: Application (Chrome) or Storage (Firefox), then Cookies, then the site.
4. Copy the value of `substack.sid`. Copy the value only, not the name and not the `;`.

The user id: in DevTools, Network tab, save any draft in the Substack editor and open the request to `/api/v1/drafts`. Its payload has `draft_bylines`, and the `id` in it is your user id.

## Where it lives

- Local: `.env` in the repo root (copy `.env.sample`, which has fake values only). `.env` is never committed.
- Cloud: Secret Manager secret `substack-session-cookie` in the GCP project `nova-brown`, exposed to the service as the env var `SUBSTACK_SESSION_TOKEN` (the same name `.env` uses locally). Cloud auth is checked by s0-007 and the deploy is s4-003.

Never paste the cookie into an issue, a PR, a commit, a chat log or a test. Anyone with it can act as you on Substack.

## How to tell it expired

`create_substack_draft` returns `status: "exported"` instead of `"draft_created"`, and `error` says one of:

- `Substack rejected the session cookie on /api/v1/image (HTTP 401): refresh SUBSTACK_SESSION_TOKEN` (or HTTP 403): the cookie expired or was revoked (for example after logging out everywhere).
- `Substack /api/v1/image returned invalid JSON: ...`: usually a redirect or an HTML login page instead of an API answer, which also means the cookie is no longer valid. The client does not follow redirects.
- `Substack credentials are not set: add ...`: a setting is missing from the env file or the secret is not mounted, and Chrome had no `substack.sid` cookie either.

A different HTTP error (5xx) or a message about an unexpected payload points at Substack itself or a changed endpoint, not the cookie. Refreshing will not help; use the export and check ADR 0002 against the current editor requests.

## Check it from the cloud

The Cloud Run job `substack-cookie-check` makes one read-only call (list drafts) to prove the cookie works from a datacenter IP. It exits 1 with a line starting with `FAIL` when it does not. It never creates, changes or publishes anything.

1. Store the cookie once, without showing it: `read -rs COOKIE; printf '%s' "$COOKIE" | gcloud secrets create substack-session-cookie --project nova-brown --data-file=-; unset COOKIE`.
2. Let the job's service account read that secret (role `roles/secretmanager.secretAccessor` on `substack-session-cookie`).
3. Deploy with an image from Artifact Registry that has the `filter=draft` fix (image `40a8922` and older do not have it, and answer HTTP 400): `SUBSTACK_PUBLICATION_URL=<url> SUBSTACK_USER_ID=<digits> scripts/deploy_cookie_check.sh <image:tag>`.
4. Run it with the command the script prints and read the job's log. A refusal (HTTP 401, 403 or a redirect) means the cookie was rejected or Google's IP is blocked: if the same cookie works from your laptop, it is the IP.

## Refresh it

Local with Chrome: log in to Substack again in Chrome and rerun the tool; it reads the fresh cookie. The steps below are for the env token.

1. Get a new `substack.sid` value (steps above). Logging out and back in gives a fresh one.
2. Local: replace `SUBSTACK_SESSION_TOKEN` in `.env` and restart the MCP server (settings are read at startup).
3. Cloud: add a new version of `substack-session-cookie` in Secret Manager (project `nova-brown`), for example `printf '%s' "<new value>" | gcloud secrets versions add substack-session-cookie --project nova-brown --data-file=-`, and redeploy or restart the service so it reads the new version. Disable the old version.
4. Run `create_substack_draft` again on the same article. It returns `status: "draft_created"` with the draft URL.

## If the API fails

The tool writes `substack-export.html` into `base_dir` (the article's folder) and returns:

- `error`: why the API failed, with the cookie value redacted.
- `export_path`: the HTML file.
- `images_to_upload`: the local images, in order.

To ship by hand: open the HTML file in a browser, select all, copy, and paste into a new Substack draft. Set the title and subtitle in the editor fields. Images do not paste from local files: delete each pasted image placeholder and upload the file from `images_to_upload` in its place. The tool never publishes, in either path.
