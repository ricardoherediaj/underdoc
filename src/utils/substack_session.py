"""Where the Substack session cookie comes from (s3-004).

Order: the substack.sid cookie in the local Chrome profile, then
SUBSTACK_SESSION_TOKEN from the environment (on Cloud Run it is mounted from
Secret Manager). When neither exists the draft tool falls back to the export.
The cookie value is a secret: nothing here logs or prints it.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

from ..config.settings import settings

logger = logging.getLogger(__name__)

COOKIE_NAME = "substack.sid"


@dataclass(frozen=True)
class SubstackSession:
    source: Literal["chrome", "env"]
    token: str = field(repr=False)


def read_chrome_session(publication_url: str) -> str | None:
    """The substack.sid cookie for the publication from the local Chrome profile, or None.

    On macOS the first read asks for Keychain access to "Chrome Safe Storage". Any
    failure (no Chrome, no profile, access denied, library missing) means None.
    """
    host = urlparse(publication_url).hostname or ""
    try:
        import browser_cookie3

        for domain in dict.fromkeys(filter(None, (host, "substack.com"))):
            for cookie in browser_cookie3.chrome(domain_name=domain):
                if cookie.name == COOKIE_NAME and cookie.value:
                    return cookie.value
    except Exception as error:  # noqa: BLE001 - Chrome is optional; fall back to the env token
        logger.info("No Substack cookie from Chrome (%s); trying SUBSTACK_SESSION_TOKEN", type(error).__name__)
    return None


def resolve_session(chrome_reader: Callable[[str], str | None] | None = None) -> SubstackSession | None:
    """The session to use: Chrome first, then the env token, else None. Never raises."""
    reader = chrome_reader or read_chrome_session
    if settings.substack_chrome_cookie and settings.substack_publication_url:
        token = reader(settings.substack_publication_url)
        if token:
            logger.info("Substack session from the local Chrome profile")
            return SubstackSession(source="chrome", token=token)
    if settings.substack_session_token and settings.substack_session_token.get_secret_value():
        return SubstackSession(source="env", token=settings.substack_session_token.get_secret_value())
    return None
