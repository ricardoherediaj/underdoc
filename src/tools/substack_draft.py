"""The Substack draft tool (s3-004): create a draft with images, never publish.

Every image the body references is uploaded before the draft is created, and
the draft is only created once all uploads succeeded. When Substack fails, the
tool writes a ready-to-paste export instead, so the post still ships. See
docs/build-log/0002 and docs/runbooks/substack-cookie.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel

from ..config.settings import settings
from ..utils.observability import traced
from ..utils.substack import (
    SubstackClient,
    SubstackError,
    SubstackHttpClient,
    SubstackImageError,
)
from ..utils.substack_document import apply_uploads, parse_body, render_export_html
from ..utils.substack_session import SubstackSession, resolve_session

EXPORT_FILENAME = "substack-export.html"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm", b"hevs", b"mif1", b"msf1"}


class SubstackDraftResult(BaseModel):
    """What the tool did.

    status "draft_created": the draft exists in Substack (draft_id, url).
    status "exported": the Substack API failed (error says why, never a secret), and a
    ready-to-paste HTML export was written to export_path; images_to_upload lists the
    local images to add by hand in the Substack editor.
    session_source says which session cookie was used: "chrome" (local Chrome profile),
    "env" (SUBSTACK_SESSION_TOKEN) or None (no session found).
    """

    status: Literal["draft_created", "exported"]
    title: str
    images_uploaded: int
    draft_id: int | None = None
    url: str | None = None
    subtitle: str | None = None
    error: str | None = None
    export_path: str | None = None
    images_to_upload: list[str] = []
    session_source: Literal["chrome", "env"] | None = None


def read_image(path: Path) -> tuple[bytes, str]:
    """Read one local image and detect its type from the bytes, not the extension."""
    if not path.is_file():
        raise SubstackImageError(f"image not found: {path} (the draft body references it)")
    size = path.stat().st_size
    if size > MAX_IMAGE_BYTES:
        raise SubstackImageError(f"image {path} is {size} bytes, over the {MAX_IMAGE_BYTES}-byte limit")
    data = path.read_bytes()
    if len(data) > MAX_IMAGE_BYTES:
        raise SubstackImageError(f"image {path} is {len(data)} bytes, over the {MAX_IMAGE_BYTES}-byte limit")
    content_type = sniff_image_type(data)
    if content_type is None:
        raise SubstackImageError(f"image {path} is not a supported image (PNG, JPEG, GIF or WebP)")
    return data, content_type


def sniff_image_type(data: bytes) -> str | None:
    """The content type of an image from its magic bytes, or None when unrecognised.

    HEIC raises instead of returning None: Substack refuses it, and "convert to JPG" is a
    better message than "unsupported image".
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        raise SubstackImageError("HEIC/HEIF images are not accepted by Substack: convert it to JPG or PNG first")
    return None


@dataclass(frozen=True)
class LocalImage:
    """One image the body references, read and checked before any Substack call."""

    path: Path
    data: bytes
    content_type: str


@dataclass(frozen=True)
class PreparedBody:
    document: dict[str, object]
    images: dict[str, LocalImage]


def prepare_body(body: str, base_dir: str | Path | None = None) -> PreparedBody:
    """Parse the body and read every image it references, without touching Substack.

    Content problems (unsupported Markdown, a missing or unsupported image) raise here,
    because neither the API nor the fallback export can fix them.
    """
    parsed = parse_body(body)
    directory = Path(base_dir) if base_dir is not None else Path.cwd()
    images: dict[str, LocalImage] = {}
    for raw in parsed.image_paths:
        if raw in images:
            continue
        if raw.startswith(("http://", "https://")):
            raise SubstackImageError(f"remote images are not supported yet: {raw}; download it and reference the local file")
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = directory / path
        data, content_type = read_image(path)
        images[raw] = LocalImage(path=path, data=data, content_type=content_type)
    return PreparedBody(document=parsed.document, images=images)


def send_draft(client: SubstackClient, prepared: PreparedBody, *, title: str, subtitle: str | None) -> SubstackDraftResult:
    """Upload every image, then create the draft. Every Substack call happens here."""
    uploads = {raw: client.upload_image(image.data, image.content_type) for raw, image in prepared.images.items()}
    document = apply_uploads(prepared.document, uploads)
    draft = client.create_draft(title=title, subtitle=subtitle, body=document)
    return SubstackDraftResult(status="draft_created", draft_id=draft.id, url=draft.url, title=title, images_uploaded=len(uploads))


def create_draft(
    client: SubstackClient,
    *,
    title: str,
    body: str,
    subtitle: str | None = None,
    base_dir: str | Path | None = None,
) -> SubstackDraftResult:
    """Create one Substack draft from a Markdown body, uploading its images first."""
    return send_draft(client, prepare_body(body, base_dir), title=title, subtitle=subtitle)


def write_export(
    *, title: str, subtitle: str | None, body: str, prepared: PreparedBody, base_dir: str | Path | None, reason: str
) -> SubstackDraftResult:
    """Write the ready-to-paste export next to the article and describe it."""
    directory = (Path(base_dir) if base_dir is not None else Path.cwd()).expanduser().resolve()
    sources: dict[str, str] = {}
    for raw, image in prepared.images.items():
        resolved = image.path.expanduser().resolve()
        try:
            sources[raw] = resolved.relative_to(directory).as_posix()
        except ValueError:
            sources[raw] = resolved.as_uri()
    export_path = directory / EXPORT_FILENAME
    export_path.write_text(render_export_html(body, title=title, image_sources=sources), encoding="utf-8")
    images = [str(image.path.expanduser().resolve()) for image in prepared.images.values()]
    return SubstackDraftResult(
        status="exported",
        title=title,
        subtitle=subtitle,
        images_uploaded=0,
        error=reason,
        export_path=str(export_path),
        images_to_upload=images,
    )


def safe_reason(error: Exception, session: SubstackSession | None = None) -> str:
    """Why the Substack call failed, with every known session cookie value removed."""
    message = str(error) if isinstance(error, SubstackError) else f"unexpected {type(error).__name__} from Substack: {error}"
    tokens = {settings.substack_session_token.get_secret_value() if settings.substack_session_token else ""}
    if session is not None:
        tokens.add(session.token)
    for token in filter(None, tokens):
        message = message.replace(token, "[redacted]")
    return message


@traced("create_substack_draft", span_type="tool")
def create_substack_draft(
    title: Annotated[str, "The draft title."],
    body: Annotated[
        str,
        "The draft body in Markdown: headings, paragraphs, lists, quotes, code fences and images. "
        "Write an image as ![alt](path) alone on its line; relative paths resolve against base_dir.",
    ],
    subtitle: Annotated[str | None, "Optional subtitle."] = None,
    base_dir: Annotated[
        str | None,
        "Directory of the article: relative image paths resolve here, and the fallback export is written here. "
        "Defaults to the server's working directory.",
    ] = None,
) -> SubstackDraftResult:
    """Create a Substack draft from a Markdown body, uploading every image it references first.

    The session cookie comes from the local Chrome profile when available, else from
    SUBSTACK_SESSION_TOKEN (Secret Manager on Cloud Run). If there is no session or
    any Substack call fails (missing or expired cookie, HTTP error, unexpected
    answer), the post still ships: the tool writes a ready-to-paste HTML export next
    to the article and returns status "exported" with the reason and the images to
    upload by hand. It never publishes, and there is no code path that could.
    """
    prepared = prepare_body(body, base_dir)
    session = resolve_session()
    source = session.source if session else None
    try:
        client = SubstackHttpClient.from_settings(session)
        result = send_draft(client, prepared, title=title, subtitle=subtitle)
    except Exception as error:  # noqa: BLE001 - any Substack failure falls back to the export
        reason = safe_reason(error, session)
        result = write_export(title=title, subtitle=subtitle, body=body, prepared=prepared, base_dir=base_dir, reason=reason)
    return result.model_copy(update={"session_source": source})
