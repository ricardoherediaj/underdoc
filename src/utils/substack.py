"""The Substack draft API, behind one small interface (s3-004).

Only two calls are implemented: upload an image and create a draft. There is no
publish method, and the HTTP client refuses every endpoint but those two, so
Underdoc cannot publish a post even by mistake. See docs/build-log/0002.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config.settings import settings
from .substack_session import SubstackSession

IMAGE_ENDPOINT = "/api/v1/image"
DRAFT_ENDPOINT = "/api/v1/drafts"
ALLOWED_ENDPOINTS = frozenset({IMAGE_ENDPOINT, DRAFT_ENDPOINT})

DEFAULT_TIMEOUT = 30.0


class SubstackError(RuntimeError):
    """A Substack call failed."""


class SubstackAuthError(SubstackError):
    """Substack credentials are missing or rejected."""


class SubstackImageError(SubstackError):
    """An image referenced by the draft body cannot be uploaded."""


@dataclass(frozen=True)
class UploadedImage:
    url: str
    content_type: str
    bytes: int
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True)
class Draft:
    id: int
    url: str


class SubstackClient(Protocol):
    """The Substack operations Underdoc needs. There is deliberately no publish."""

    def upload_image(self, image: bytes, content_type: str) -> UploadedImage: ...

    def create_draft(self, *, title: str, subtitle: str | None, body: dict[str, object]) -> Draft: ...


def image_payload(image: bytes, content_type: str) -> dict[str, str]:
    """The body of POST /api/v1/image: the image as a data URI."""
    return {"image": f"data:{content_type};base64,{base64.b64encode(image).decode('ascii')}"}


def draft_payload(*, title: str, subtitle: str | None, body: dict[str, object], user_id: int) -> dict[str, object]:
    """The body of POST /api/v1/drafts, in the shape the Substack editor sends."""
    return {
        "draft_title": title,
        "draft_subtitle": subtitle,
        "draft_body": json.dumps(body),
        "draft_bylines": [{"id": user_id, "is_guest": False}],
        "audience": "everyone",
        "write_comment_permissions": "everyone",
        "section_chosen": True,
    }


class SubstackHttpClient:
    """The real client: two authenticated POSTs to the publication API."""

    def __init__(self, *, publication_url: str, session_token: str, user_id: str, timeout: float = DEFAULT_TIMEOUT) -> None:
        self.publication_url = publication_url.rstrip("/")
        self._session_token = session_token
        self._user_id = user_id
        self._timeout = timeout

    @classmethod
    def from_settings(cls, session: SubstackSession | None) -> SubstackHttpClient:
        """The client for the configured publication, signed in with the resolved session."""
        missing = [
            name
            for name, value in (
                ("SUBSTACK_PUBLICATION_URL", settings.substack_publication_url),
                ("SUBSTACK_SESSION_TOKEN", session),
                ("SUBSTACK_USER_ID", settings.substack_user_id),
            )
            if not value
        ]
        if missing:
            raise SubstackAuthError(
                "Substack credentials are not set: add "
                + ", ".join(missing)
                + " to the env file (see .env.sample); no substack.sid cookie was found in Chrome either."
            )
        return cls(
            publication_url=settings.substack_publication_url,
            session_token=session.token,
            user_id=settings.substack_user_id,
        )

    def upload_image(self, image: bytes, content_type: str) -> UploadedImage:
        data = self._post(IMAGE_ENDPOINT, image_payload(image, content_type))
        url = data.get("url")
        if not url:
            raise SubstackError(f"Substack {IMAGE_ENDPOINT} answered without an image url: {data!r}")
        return UploadedImage(
            url=str(url),
            content_type=str(data.get("contentType") or content_type),
            bytes=int(data.get("bytes") or len(image)),
            width=data.get("imageWidth"),
            height=data.get("imageHeight"),
        )

    def create_draft(self, *, title: str, subtitle: str | None, body: dict[str, object]) -> Draft:
        try:
            user_id = int(self._user_id)
        except ValueError as error:
            raise SubstackAuthError(f"SUBSTACK_USER_ID must be numeric, got {self._user_id!r}") from error
        data = self._post(DRAFT_ENDPOINT, draft_payload(title=title, subtitle=subtitle, body=body, user_id=user_id))
        try:
            draft_id = int(data["id"])
        except (KeyError, TypeError, ValueError) as error:
            raise SubstackError(f"Substack {DRAFT_ENDPOINT} answered without a draft id: {data!r}") from error
        return Draft(id=draft_id, url=f"{self.publication_url}/publish/post/{draft_id}")

    def _post(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        if path not in ALLOWED_ENDPOINTS:
            raise SubstackError(
                f"refusing the Substack endpoint {path}: Underdoc only uploads images and creates drafts, it never publishes"
            )
        headers = {
            "Cookie": f"substack.sid={self._session_token}; connect.sid={self._session_token};",
            "Referer": f"{self.publication_url}/publish/post",
        }
        try:
            response = httpx.post(f"{self.publication_url}{path}", json=payload, headers=headers, timeout=self._timeout)
        except httpx.HTTPError as error:
            raise SubstackError(f"Substack {path} request failed: {error}") from error
        if response.status_code in (401, 403):
            raise SubstackAuthError(
                f"Substack rejected the session cookie on {path} (HTTP {response.status_code}): refresh SUBSTACK_SESSION_TOKEN"
            )
        if response.is_error:
            raise SubstackError(f"Substack {path} returned HTTP {response.status_code}: {response.text[:300]}")
        try:
            data = response.json()
        except ValueError as error:
            raise SubstackError(f"Substack {path} returned invalid JSON: {response.text[:300]}") from error
        if not isinstance(data, dict):
            raise SubstackError(f"Substack {path} returned an unexpected payload: {data!r}")
        return data
