"""The Substack draft tool (s3-004): create a draft with images, never publish.

Every image the body references is uploaded before the draft is created, and
the draft is only created once all uploads succeeded. See docs/build-log/0002.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import BaseModel

from ..utils.substack import (
    SubstackClient,
    SubstackHttpClient,
    SubstackImageError,
    UploadedImage,
)
from ..utils.substack_document import apply_uploads, parse_body

MAX_IMAGE_BYTES = 10 * 1024 * 1024
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"hevm", b"hevs", b"mif1", b"msf1"}


class SubstackDraftResult(BaseModel):
    """What the tool did: the draft it created and how many images it uploaded."""

    draft_id: int
    url: str
    title: str
    images_uploaded: int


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


def create_draft(
    client: SubstackClient,
    *,
    title: str,
    body: str,
    subtitle: str | None = None,
    base_dir: str | Path | None = None,
) -> SubstackDraftResult:
    """Create one Substack draft from a Markdown body, uploading its images first."""
    parsed = parse_body(body)
    directory = Path(base_dir) if base_dir is not None else Path.cwd()
    uploads: dict[str, UploadedImage] = {}
    for raw in parsed.image_paths:
        if raw in uploads:
            continue
        if raw.startswith(("http://", "https://")):
            raise SubstackImageError(f"remote images are not supported yet: {raw}; download it and reference the local file")
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = directory / path
        data, content_type = read_image(path)
        uploads[raw] = client.upload_image(data, content_type)
    document = apply_uploads(parsed.document, uploads)
    draft = client.create_draft(title=title, subtitle=subtitle, body=document)
    return SubstackDraftResult(draft_id=draft.id, url=draft.url, title=title, images_uploaded=len(uploads))


def create_substack_draft(
    title: Annotated[str, "The draft title."],
    body: Annotated[
        str,
        "The draft body in Markdown: headings, paragraphs, lists, quotes, code fences and images. "
        "Write an image as ![alt](path) alone on its line; relative paths resolve against base_dir.",
    ],
    subtitle: Annotated[str | None, "Optional subtitle."] = None,
    base_dir: Annotated[str | None, "Directory for relative image paths. Defaults to the server's working directory."] = None,
) -> SubstackDraftResult:
    """Create a Substack draft from a Markdown body, uploading every image it references first.

    This only creates a draft for Ricardo to review in Substack. It never
    publishes, and there is no code path that could.
    """
    client = SubstackHttpClient.from_settings()
    return create_draft(client, title=title, body=body, subtitle=subtitle, base_dir=base_dir)
