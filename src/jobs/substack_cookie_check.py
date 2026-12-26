"""Substack cookie check, run as a Cloud Run job (s0-007).

Makes one authenticated, read-only call. Substack refuses it without a valid cookie, so a
200 proves the cookie works from a datacenter IP. Exits 0 on success; on failure prints one
line that starts with "FAIL" and exits 1. The cookie is never printed, and neither is
anything from the drafts.

Usage: python -m src.jobs.substack_cookie_check
"""

from __future__ import annotations

import sys

from ..utils.substack import SubstackAuthError, SubstackError
from ..utils.substack_check import list_drafts
from ..utils.substack_session import resolve_session

RUNBOOK = "docs/runbooks/substack-cookie.md"


def main() -> int:
    try:
        drafts = list_drafts(resolve_session())
    except SubstackAuthError as error:
        print(f"FAIL substack cookie check: {str(error).rstrip('.')}. Refresh the cookie; see {RUNBOOK}.", file=sys.stderr)
        return 1
    except SubstackError as error:
        print(f"FAIL substack cookie check: {str(error).rstrip('.')}. This is not the cookie; see {RUNBOOK}.", file=sys.stderr)
        return 1
    print(f"OK substack cookie check: the authenticated call answered with {len(drafts)} draft(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
