#!/usr/bin/env bash
# Deploy an already-built Underdoc image to Cloud Run, using the caller's gcloud auth.
# Same flags as .github/workflows/deploy.yml. The image reference (registry path plus
# tag) is an argument; this script never builds and never invents a tag.
set -euo pipefail

PROJECT_ID="nova-brown"
REGION="europe-west1"
SERVICE="underdoc-mcp-server"

usage() {
  cat >&2 <<'EOF'
Usage: scripts/deploy.sh <image>

  <image>  Full image reference including the tag, for example:
           europe-west1-docker.pkg.dev/nova-brown/underdoc/underdoc-mcp-server:<commit-sha>

Deploys that image to Cloud Run as underdoc-mcp-server in nova-brown/europe-west1.
EOF
}

if [ "$#" -ne 1 ]; then
  usage
  exit 2
fi

image="$1"

# A reference without a tag (or digest) would default to :latest, which is not a
# reproducible deploy. Refuse instead of guessing.
last_segment="${image##*/}"
case "$image" in
  *@sha256:*) ;;
  *)
    case "$last_segment" in
      *:*) ;;
      *)
        echo "ERROR: '$image' has no tag. Pass the full image reference with its tag." >&2
        exit 2
        ;;
    esac
    ;;
esac

echo "==> Deploying $image to Cloud Run service $SERVICE ($PROJECT_ID/$REGION)"

gcloud run deploy "$SERVICE" \
  --image "$image" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --port 8080 \
  --min-instances 0 \
  --max-instances 1 \
  --set-env-vars UNDERDOC_HARNESS_PATH=/app/voice \
  --no-allow-unauthenticated \
  --quiet

url="$(gcloud run services describe "$SERVICE" \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --format='value(status.url)')"

echo "==> Deployed: $url"
echo "    The service is private: unauthenticated calls get 403 until s4-002 adds auth."
