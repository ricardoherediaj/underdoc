"""s3-004: the Substack draft tool, tested offline with a fake client."""

import asyncio

import pytest
from fastmcp import Client

from src import server
from src.config.settings import settings
from src.tools.substack_draft import create_draft, create_substack_draft
from src.utils.substack import (
    Draft,
    SubstackAuthError,
    SubstackError,
    SubstackHttpClient,
    SubstackImageError,
    UploadedImage,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16
JPEG = b"\xff\xd8\xff" + b"0" * 16
HEIC = b"\x00\x00\x00\x18ftypheic" + b"0" * 8


class FakeSubstackClient:
    """Records every call so tests can assert order, payloads and failures."""

    def __init__(self, *, upload_error=None, draft_error=None):
        self.calls = []
        self.drafts = []
        self.upload_error = upload_error
        self.draft_error = draft_error

    def upload_image(self, image, content_type):
        self.calls.append(("upload", content_type))
        if self.upload_error:
            raise self.upload_error
        url = f"https://substack-post-media.s3.amazonaws.com/{len(self.calls)}.{content_type.split('/')[-1]}"
        return UploadedImage(url=url, content_type=content_type, bytes=len(image), width=10, height=20)

    def create_draft(self, *, title, subtitle, body):
        self.calls.append(("draft", title))
        if self.draft_error:
            raise self.draft_error
        draft = Draft(id=42, url="https://example.substack.com/publish/post/42")
        self.drafts.append({"title": title, "subtitle": subtitle, "body": body, "draft": draft})
        return draft


@pytest.fixture
def images(tmp_path):
    (tmp_path / "one.png").write_bytes(PNG)
    (tmp_path / "two.jpg").write_bytes(JPEG)
    return tmp_path


def test_creates_the_draft_with_title_structure_and_uploaded_image(images):
    client = FakeSubstackClient()

    result = create_draft(
        client,
        title="Draft title",
        subtitle="Draft subtitle",
        body="## Section\n\nHello **world**\n\n![a diagram](one.png)\n",
        base_dir=images,
    )

    draft = client.drafts[0]
    assert draft["title"] == "Draft title"
    assert draft["subtitle"] == "Draft subtitle"
    document = draft["body"]
    assert document["type"] == "doc"
    assert document["content"][0] == {
        "type": "heading",
        "attrs": {"level": 2},
        "content": [{"type": "text", "text": "Section"}],
    }
    assert document["content"][1]["content"] == [
        {"type": "text", "text": "Hello "},
        {"type": "text", "text": "world", "marks": [{"type": "strong"}]},
    ]
    image = document["content"][2]["content"][0]
    assert image["type"] == "image2"
    assert image["attrs"]["src"].startswith("https://substack-post-media.s3.amazonaws.com/")
    assert image["attrs"]["alt"] == "a diagram"
    assert image["attrs"]["width"] == 10
    assert result.draft_id == 42
    assert result.url == "https://example.substack.com/publish/post/42"


def test_every_image_is_uploaded_before_the_draft_is_created(images):
    client = FakeSubstackClient()

    result = create_draft(client, title="T", body="![a](one.png)\n\n![b](two.jpg)\n", base_dir=images)

    assert [call[0] for call in client.calls] == ["upload", "upload", "draft"]
    assert result.images_uploaded == 2


def test_the_same_image_is_uploaded_once(images):
    client = FakeSubstackClient()

    result = create_draft(client, title="T", body="![a](one.png)\n\n![again](one.png)\n", base_dir=images)

    assert [call[0] for call in client.calls] == ["upload", "draft"]
    assert result.images_uploaded == 1


def test_a_missing_image_fails_before_anything_is_uploaded(tmp_path):
    client = FakeSubstackClient()

    with pytest.raises(SubstackError, match="image not found: .*missing.png"):
        create_draft(client, title="T", body="![x](missing.png)\n", base_dir=tmp_path)

    assert client.calls == []
    assert client.drafts == []


def test_an_unsupported_file_fails_loudly(tmp_path):
    (tmp_path / "notes.txt").write_text("not an image")
    client = FakeSubstackClient()

    with pytest.raises(SubstackImageError, match="not a supported image"):
        create_draft(client, title="T", body="![x](notes.txt)\n", base_dir=tmp_path)

    assert client.calls == []


def test_heic_fails_with_a_convert_message(tmp_path):
    (tmp_path / "photo.heic").write_bytes(HEIC)
    client = FakeSubstackClient()

    with pytest.raises(SubstackImageError, match="HEIC"):
        create_draft(client, title="T", body="![x](photo.heic)\n", base_dir=tmp_path)


def test_a_remote_image_is_refused_for_now():
    client = FakeSubstackClient()

    with pytest.raises(SubstackImageError, match="remote images are not supported"):
        create_draft(client, title="T", body="![x](https://example.com/a.png)\n")


def test_an_upload_error_is_reported_and_no_draft_is_created(images):
    client = FakeSubstackClient(upload_error=SubstackError("Substack /api/v1/image returned HTTP 500: boom"))

    with pytest.raises(SubstackError, match="HTTP 500"):
        create_draft(client, title="T", body="![a](one.png)\n", base_dir=images)

    assert client.drafts == []


def test_a_draft_error_is_reported(images):
    client = FakeSubstackClient(draft_error=SubstackError("Substack /api/v1/drafts returned HTTP 400: bad draft"))

    with pytest.raises(SubstackError, match="HTTP 400"):
        create_draft(client, title="T", body="![a](one.png)\n", base_dir=images)


def test_missing_credentials_fail_with_a_clear_message(monkeypatch):
    for name in ("substack_publication_url", "substack_session_token", "substack_user_id"):
        monkeypatch.setattr(settings, name, None)

    with pytest.raises(SubstackAuthError) as error:
        create_substack_draft(title="T", body="Hello")

    message = str(error.value)
    assert "SUBSTACK_PUBLICATION_URL" in message
    assert "SUBSTACK_SESSION_TOKEN" in message
    assert "SUBSTACK_USER_ID" in message


def test_the_server_registers_the_draft_tool():
    async def list_tools():
        async with Client(server.create_mcp_server()) as client:
            return await client.list_tools()

    tools = asyncio.run(list_tools())

    assert [tool.name for tool in tools] == ["create_substack_draft"]


def test_the_mcp_tool_reports_the_draft_id_and_url(monkeypatch, tmp_path):
    (tmp_path / "one.png").write_bytes(PNG)
    fake = FakeSubstackClient()
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls: fake))

    async def call():
        async with Client(server.create_mcp_server()) as client:
            return await client.call_tool(
                "create_substack_draft",
                {"title": "T", "body": "![a](one.png)", "base_dir": str(tmp_path)},
            )

    result = asyncio.run(call())

    assert result.data.draft_id == 42
    assert result.data.url == "https://example.substack.com/publish/post/42"
    assert result.data.images_uploaded == 1
