#!/usr/bin/env bash
# Check that the Underdoc MCP server at $1 only lets valid Descope tokens through (s4-002).
# Extra arguments are passed to every curl call, e.g. -H "X-Serverless-Authorization: Bearer <google id token>"
# to reach a Cloud Run service that is still private at the IAM layer.
# Usage: scripts/check_descope_gate.sh https://host [curl args...]
set -euo pipefail

url="${1:?usage: check_descope_gate.sh URL [curl args...]}"
url="${url%/}"
shift
extra=("$@")
init='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"descope-gate-check","version":"0"}}}'
mcp_headers=(-H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream')
failed=0

expect() {
  local want="$1" label="$2"
  shift 2
  local got
  got="$(curl -s -o /dev/null -w '%{http_code}' ${extra[@]+"${extra[@]}"} "$@")"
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

# OAuth metadata must advertise this URL as the resource, or spec-following clients abort.
resource="$(curl -s ${extra[@]+"${extra[@]}"} "${url}/.well-known/oauth-protected-resource/mcp" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("resource",""))' || true)"
if [[ "${resource%/}" == "${url}/mcp" ]]; then
  echo "OK   protected-resource metadata resource: ${resource}"
else
  echo "FAIL protected-resource metadata resource: expected ${url}/mcp, got '${resource}'" >&2
  failed=1
fi

exit "${failed}"
