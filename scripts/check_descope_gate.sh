#!/usr/bin/env bash
# Check that the Underdoc MCP server at $1 only lets valid Descope tokens through (s4-002).
# Extra arguments are passed to every curl call, e.g. -H "X-Serverless-Authorization: Bearer <google id token>"
# to reach a Cloud Run service or revision that is private at the IAM layer.
#
# Environment (optional):
#   EXPECTED_RESOURCE    protected-resource metadata `resource` (default: $1/mcp). Set it when checking a
#                        revision tag URL, which advertises SERVER_URL rather than its own URL.
#   EXPECTED_AUTH_SERVER expected single entry of `authorization_servers` (skipped when unset).
#   WAIT_FOR_401_SECONDS poll the unauthenticated call for up to this long while it returns 403, which is
#                        what Cloud Run answers until a new allUsers binding has propagated (default: 0).
# Usage: scripts/check_descope_gate.sh https://host [curl args...]
set -euo pipefail

url="${1:?usage: check_descope_gate.sh URL [curl args...]}"
url="${url%/}"
shift
extra=("$@")
expected_resource="${EXPECTED_RESOURCE:-${url}/mcp}"
init='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"descope-gate-check","version":"0"}}}'
mcp_headers=(-H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream')
failed=0

status_of() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 30 ${extra[@]+"${extra[@]}"} "$@" || echo "curl-error"
}

wait_s="${WAIT_FOR_401_SECONDS:-0}"
deadline=$((SECONDS + wait_s))
while ((wait_s > 0)); do
  got="$(status_of -X POST "${mcp_headers[@]}" -d "${init}" "${url}/mcp")"
  [[ "${got}" != "403" ]] && break
  if ((SECONDS >= deadline)); then
    echo "Still 403 after ${wait_s}s (IAM binding not propagated?)" >&2
    break
  fi
  echo "Got 403, waiting for the IAM binding to propagate..."
  sleep 10
done

expect() {
  local want="$1" label="$2"
  shift 2
  local got
  got="$(status_of "$@")"
  if [[ "${got}" == "${want}" ]]; then
    echo "OK   ${label}: ${got}"
  else
    echo "FAIL ${label}: expected ${want}, got ${got}" >&2
    failed=1
  fi
}

expect 401 "POST /mcp without a token" -X POST "${mcp_headers[@]}" -d "${init}" "${url}/mcp"
expect 401 "POST /mcp with a malformed token" -X POST "${mcp_headers[@]}" -H 'Authorization: Bearer not-a-jwt' -d "${init}" "${url}/mcp"
expect 401 "GET /mcp without a token" -H 'Accept: text/event-stream' "${url}/mcp"

# OAuth metadata must advertise the resource clients use, or spec-following clients abort.
metadata="$(curl -s --max-time 30 ${extra[@]+"${extra[@]}"} "${url}/.well-known/oauth-protected-resource/mcp" || true)"
parsed="$(printf '%s' "${metadata}" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    d = {}
print(d.get("resource", "") or "-", ",".join(s.rstrip("/") for s in d.get("authorization_servers", [])) or "-")
' || echo "- -")"
resource="${parsed%% *}"
auth_servers="${parsed#* }"
if [[ "${resource%/}" == "${expected_resource%/}" ]]; then
  echo "OK   metadata resource: ${resource}"
else
  echo "FAIL metadata resource: expected ${expected_resource}, got '${resource}'" >&2
  failed=1
fi
if [[ -n "${EXPECTED_AUTH_SERVER:-}" ]]; then
  if [[ "${auth_servers}" == "${EXPECTED_AUTH_SERVER%/}" ]]; then
    echo "OK   metadata authorization_servers: ${auth_servers}"
  else
    echo "FAIL metadata authorization_servers: expected ${EXPECTED_AUTH_SERVER}, got '${auth_servers}'" >&2
    failed=1
  fi
fi

exit "${failed}"
