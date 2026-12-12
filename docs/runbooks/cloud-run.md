# Cloud Run runbook

The root Underdoc MCP server (`src/`, the HTTP-capable image from PR #13) deployed to Cloud Run, with continuous deployment from GitHub Actions.

## What is deployed

- The image built from the root `Dockerfile`: FastMCP serving MCP over HTTP at `/mcp`, with the 42 `voice://` resources copied into `/app/voice`.
- The image sets `UNDERDOC_TRANSPORT=http`, `UNDERDOC_HOST=0.0.0.0` and `UNDERDOC_HARNESS_PATH=/app/voice`. Cloud Run passes `PORT=8080`, and `src/server.py` reads `PORT`.
- No Substack credentials and no other secrets are set on the service. Creating a draft through the cloud needs the secrets story of `s0-007` first.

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

The workflow authenticates with WIF, configures Docker for `europe-west1-docker.pkg.dev`, builds and pushes `.../underdoc-mcp-server:<commit-sha>`, then deploys with exactly these flags:

```sh
gcloud run deploy underdoc-mcp-server \
  --image europe-west1-docker.pkg.dev/nova-brown/underdoc/underdoc-mcp-server:<commit-sha> \
  --project nova-brown \
  --region europe-west1 \
  --port 8080 \
  --min-instances 0 \
  --max-instances 1 \
  --set-env-vars UNDERDOC_HARNESS_PATH=/app/voice \
  --no-allow-unauthenticated \
  --quiet
```

It finishes by asserting that an unauthenticated call to `/mcp` gets 401 or 403, so a deploy that accidentally makes the service public fails.

Same deploy with your own gcloud auth, for when Actions is not the way:

```sh
# Build and push first (Docker must be logged in to the registry), then:
scripts/deploy.sh europe-west1-docker.pkg.dev/nova-brown/underdoc/underdoc-mcp-server:<commit-sha>
```

`scripts/deploy.sh` takes the full image reference, tag included, and never builds or picks a tag itself.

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

Rolling back traffic does not delete the bad revision; the next successful deploy creates a new one. To roll back the image itself, redeploy the older SHA with `scripts/deploy.sh`.

## The service is private

`--no-allow-unauthenticated` stays on until `s4-002` adds Descope auth. Until then Cloud Run's IAM check is the only door: every call needs an identity token from an account with `roles/run.invoker` on the service, and an anonymous call gets 403.

To poke at the deployed server while it is private, either mint a token:

```sh
curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  https://underdoc-mcp-server-<hash>-ew.a.run.app/mcp
```

or proxy it to localhost and point an MCP client at the proxy:

```sh
gcloud run services proxy underdoc-mcp-server --project nova-brown --region europe-west1 --port 8081
```

Do not flip `--allow-unauthenticated` to make a client work; that publishes an unauthenticated MCP server.
