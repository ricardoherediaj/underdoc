#!/usr/bin/env bash
# Deploy the Substack cookie check (s0-007) as a Cloud Run job, using the caller's gcloud auth.
# Reuses the already-built Underdoc image. It does not run the job and never reads the secret.
# The secret substack-session-cookie must exist: see docs/runbooks/substack-cookie.md.
set -euo pipefail

if [ "$#" -ne 1 ] || [ -z "${SUBSTACK_PUBLICATION_URL:-}" ] || [ -z "${SUBSTACK_USER_ID:-}" ]; then
  echo "Usage: SUBSTACK_PUBLICATION_URL=<url> SUBSTACK_USER_ID=<digits> $0 <image:tag>" >&2
  exit 2
fi

gcloud run jobs deploy substack-cookie-check \
  --image "$1" \
  --project nova-brown \
  --region europe-west1 \
  --command python \
  --args="-m,src.jobs.substack_cookie_check" \
  --set-secrets "SUBSTACK_SESSION_TOKEN=substack-session-cookie:latest" \
  --set-env-vars "SUBSTACK_PUBLICATION_URL=${SUBSTACK_PUBLICATION_URL},SUBSTACK_USER_ID=${SUBSTACK_USER_ID},SUBSTACK_CHROME_COOKIE=false" \
  --max-retries 0 \
  --task-timeout 120s

echo "Run it: gcloud run jobs execute substack-cookie-check --project nova-brown --region europe-west1 --wait"
