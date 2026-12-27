"""The one Substack call the cookie check job makes (s0-007): list drafts, read-only.

The draft tool's client (substack.py) stays limited to image upload and draft creation.
"""

from __future__ import annotations

import httpx

from ..config.settings import settings
from .substack import DEFAULT_TIMEOUT, DRAFT_ENDPOINT, SubstackAuthError, SubstackError, SubstackHttpClient
from .substack_session import SubstackSession

DRAFT_QUERY = {"filter": "draft", "offset": 0, "limit": 1}  # Substack answers 400 without the filter


def list_drafts(session: SubstackSession | None) -> list[object]:
    """The newest draft of the publication, as a list. Substack answers 403 without a valid cookie."""
    SubstackHttpClient.from_settings(session)  # same missing-setting errors as the draft client
    token = session.token.strip()  # a secret stored with a trailing newline is an illegal header value
    cookie = f"substack.sid={token}; connect.sid={token};"
    url = f"{settings.substack_publication_url.rstrip('/')}{DRAFT_ENDPOINT}"
    try:
        response = httpx.get(url, params=DRAFT_QUERY, headers={"Cookie": cookie}, timeout=DEFAULT_TIMEOUT)
    except httpx.HTTPError as error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} request failed: {type(error).__name__}") from None  # httpx quotes headers
    if response.status_code in (401, 403) or response.is_redirect:
        raise SubstackAuthError(
            f"Substack refused GET {DRAFT_ENDPOINT} (HTTP {response.status_code}): the cookie was rejected or this IP is blocked"
        )
    if response.is_error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} returned HTTP {response.status_code}")
    try:
        data = response.json()
    except ValueError as error:
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} returned invalid JSON") from error
    posts = data.get("posts") if isinstance(data, dict) else None
    if not isinstance(posts, list):
        raise SubstackError(f"Substack GET {DRAFT_ENDPOINT} answered without a list of drafts")
    return posts
