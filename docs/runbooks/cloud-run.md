# Cloud Run runbook

The root Underdoc MCP server (`src/`, the HTTP-capable image from PR #13) deployed to Cloud Run, with continuous deployment from GitHub Actions.

## What is deployed

- The image built from the root `Dockerfile`: FastMCP serving MCP over HTTP at `/mcp`, with the 42 `voice://` resources copied into `/app/voice`.
- The image sets `UNDERDOC_TRANSPORT=http`, `UNDERDOC_HOST=0.0.0.0` and `UNDERDOC_HARNESS_PATH=/app/voice`. Cloud Run passes `PORT=8080`, and `src/server.py` reads `PORT`.
- No Substack credentials and no other secrets are set on the service. `s0-007` is passing and the `substack-session-cookie` secret exists in Secret Manager, but it is not yet mounted on `underdoc-mcp-server`, so the service cannot create drafts.

## Where

| Thing | Value |
| --- | --- |
| Project | `nova-brown` (project number `213003370824`) |
| Region | `europe-west1` |
| Service | `underdoc-mcp-server` |
| Image | `europe-west1-docker.pkg.dev/nova-brown/underdoc/underdoc-mcp-server:<commit-sha>` |
| Artifact Registry repo | `underdoc` in `europe-west1` |
| Runtime identity | the Cloud Run default compute service account |
| Deploy identity | `github-actions-deployer@nova-brown.iam.gserviceaccount.com` via Workload Identity Federation (pool `github-actions-pool`, provider `github-provider`) |

The service `nova-mcp-server`, which runs Nova, is separate; nothing here touches it.

### One-time infrastructure the workflow depends on

Already in place; recorded here so a rebuild does not have to rediscover it.

- Workload Identity pool `github-actions-pool` and provider `github-provider` in `nova-brown`, attribute condition `assertion.repository_owner == 'ricardoherediaj'`, with `attribute.repository` mapped.
- `github-actions-deployer@nova-brown.iam.gserviceaccount.com` holds `roles/run.admin`, `roles/artifactregistry.writer`, `roles/secretmanager.secretAccessor` and `roles/iam.serviceAccountUser`.
- The provider may impersonate that account for **this** repository. Without this binding the auth action fails with `iam.serviceAccounts.getAccessToken denied`; a sibling repo's binding does not cover this one:

  ```sh
  gcloud iam service-accounts add-iam-policy-binding github-actions-deployer@nova-brown.iam.gserviceaccount.com \
    --project nova-brown \
    --role roles/iam.workloadIdentityUser \
    --member "principalSet://iam.googleapis.com/projects/213003370824/locations/global/workloadIdentityPools/github-actions-pool/attribute.repository/ricardoherediaj/underdoc"
  ```

- Artifact Registry repo `underdoc` in `europe-west1` (`europe-west1-docker.pkg.dev/nova-brown/underdoc`).

## Cost shape

- `--min-instances 0`: no instance runs while idle, so idle cost is zero (cold starts instead; the first request after a quiet period waits for the container to boot).
- `--max-instances 1`: a runaway client or a retry loop cannot fan out into many instances; the worst case is one instance of CPU and memory.
- Default resources (1 vCPU, 512 MiB) and request-based billing on the Cloud Run free tier: 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests per month, which one small MCP server does not approach.
- A 5 EUR budget alert guards the project. Check it under Billing, then Budgets and alerts, in the `nova-brown` project.

## Deploy

Normally nobody deploys by hand: `.github/workflows/deploy.yml` deploys on every push to `main` that touches `src/`, `voice/`, `Dockerfile`, `.dockerignore`, `pyproject.toml`, `uv.lock` or the workflow itself. It can also be run from the Actions tab with `workflow_dispatch`.

The workflow authenticates with WIF, configures Docker for `europe-west1-docker.pkg.dev`, builds and pushes `.../underdoc-mcp-server:<commit-sha>`, then rolls out in checked steps (s4-002: Descope is the auth layer and the service is public at the IAM layer):

1. Check the repo variables `DESCOPE_ALLOWED_SUBJECTS` (required: Descope user or access key IDs) and `DESCOPE_ALLOWED_CLIENTS` (OAuth client IDs of MCP clients such as Claude; empty rejects every MCP-client token).
2. Deploy a candidate revision with `--no-traffic --tag c-<sha7>` and the Descope env (`DESCOPE_PROJECT_ID`, `DESCOPE_MCP_SERVER_ID`, `SERVER_URL`, both allowlists). Deploying never touches IAM.
3. Run `scripts/check_descope_gate.sh` against the candidate's tag URL, with a Google ID token in `X-Serverless-Authorization`. The token's audience is the service URL (`SERVER_URL`), not the tag URL: Cloud Run rejects a tag-URL audience with 401 at the IAM layer. Calls without a valid Descope token must get 401, and the OAuth metadata must advertise `SERVER_URL/mcp` and the Descope MCP Server issuer.
4. Move 100% of traffic to the candidate, bind `allUsers` to `roles/run.invoker` (a no-op after the first deploy), and run the gate check again on the public URL. It waits up to 5 minutes while Cloud Run still answers 403 for a new binding.
5. Remove the candidate tag. If a step fails after the traffic switch, the workflow removes `allUsers`, so the service goes private (an outage, never an exposure). A failure before the switch leaves the previous checked revision serving.

While the service is already public, the candidate's tag URL is reachable during step 3. It is unlisted, and it is removed in step 5.

`scripts/deploy.sh` does not set the Descope env. A revision deployed with it refuses to start (it fails closed on Cloud Run without Descope), so use the workflow.

## Logs

```sh
gcloud run services logs read underdoc-mcp-server \
  --project nova-brown \
  --region europe-west1 \
  --limit 100
```

Add `--freshness=1h` for the last hour, or `--log-filter='severity>=ERROR'` to see only failures.

## Roll back

List the revisions, newest first:

```sh
gcloud run revisions list \
  --service underdoc-mcp-server \
  --project nova-brown \
  --region europe-west1 \
  --format='table(name,creationTimestamp,active)'
```

Send 100% of the traffic to the previous good revision:

```sh
gcloud run services update-traffic underdoc-mcp-server \
  --to-revisions <previous-revision-name>=100 \
  --project nova-brown \
  --region europe-west1
```

Rolling back traffic does not delete the bad revision; the next successful deploy creates a new one.

**Never send traffic to a revision older than the Descope rollout (PR #33).** Those revisions have no auth, and the service is public at the IAM layer. If you must, first remove public access: `gcloud run services remove-iam-policy-binding underdoc-mcp-server --member=allUsers --role=roles/run.invoker --project nova-brown --region europe-west1`.

## Who can call the service

Cloud Run lets anyone reach the service (`allUsers` has `roles/run.invoker`). The server itself (`src/server.py`, `OwnerOnlyDescopeProvider`) accepts a call only when the Descope token:

- is signed by the project and issued for it (aud is the project ID or `SERVER_URL/mcp`), and is not expired;
- has a subject on `DESCOPE_ALLOWED_SUBJECTS`;
- if it came from the Descope MCP Server resource (an MCP client such as Claude), has a client ID on `DESCOPE_ALLOWED_CLIENTS`;
- is not a refresh token.

Everything else gets 401.

Descope setup (project `P3NOLdzc2L2cUR93vU4o73oLDEh2`):

- MCP Server resource `RS3NOfqpq9dUrLSedyD5XeHUVNi25`, for uri `SERVER_URL/mcp`, with DCR enabled. It uses the `sign-in` flow (existing users only, no sign-up) and skips consent.
- To add a new MCP client: connect it once (it registers and gets 401), find its client ID in the Descope console under the MCP Server's clients (or `SearchMcpServerClients`), add it to the `DESCOPE_ALLOWED_CLIENTS` repo variable, and re-run the deploy workflow.
- The MCP Server resource's Client Registration Flow (`dynamicRegistrationSettings.dynamicRegistration.flowId`) must be empty. Descope only accepts a management flow there; with the user `sign-in` flow set, DCR answers 403 `E102005` ("... is not a management flow") and clients such as Claude Code report "This service doesn't accept sign-ins from Claude Code". 2026-12-20: flowId cleared on the resource (version 2).

To call it as the owner, exchange the test access key for a session JWT and send it as `Authorization: Bearer <jwt>`:

```sh
curl -s -X POST https://api.descope.com/v1/auth/accesskey/exchange \
  -H "Authorization: Bearer ${DESCOPE_PROJECT_ID}:${DESCOPE_TEST_ACCESS_KEY}" -d '{}' | jq -r .sessionJwt
```
