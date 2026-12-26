"""The one Substack call the cookie check job makes (s0-007): list drafts, read-only.

The draft tool's client (substack.py) stays limited to image upload and draft creation.
"""

from __future__ import annotations

import httpx

from ..config.settings import settings
from .substack import DEFAULT_TIMEOUT, DRAFT_ENDPOINT, SubstackAuthError, SubstackError, SubstackHttpClient
from .substack_session import SubstackSession


def list_drafts(session: SubstackSession | None) -> list[object]:
    """The newest draft of the publication, as a list. Substack answers 403 without a valid cookie."""
    SubstackHttpClient.from_settings(session)  # same missing-setting errors as the draft client
    cookie = f"substack.sid={session.token}; connect.sid={session.token};"
    url = f"{settings.substack_publication_url.rstrip('/')}{DRAFT_ENDPOINT}"
    try:
        response = httpx.get(url, params={"offset": 0, "limit": 1}, headers={"Cookie": cookie}, timeout=DEFAULT_TIMEOUT)
    except httpx.HTTPError as error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} request failed: {error}") from error
    if response.status_code in (401, 403) or response.is_redirect:
        raise SubstackAuthError(f"Substack rejected the session cookie on GET {DRAFT_ENDPOINT} (HTTP {response.status_code})")
    if response.is_error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} returned HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError as error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} returned invalid JSON") from error
    if not isinstance(data, list):
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} answered with {type(data).__name__}, expected a list of drafts")
    return data
