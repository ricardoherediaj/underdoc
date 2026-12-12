"""s3-004: the Substack draft tool, tested offline with a fake client."""

import asyncio

import httpx
import pytest
from fastmcp import Client
from pydantic import SecretStr

from src import server
from src.config.settings import settings
from src.tools.substack_draft import EXPORT_FILENAME, create_draft, create_substack_draft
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


def test_the_server_registers_the_draft_tool():
    async def list_tools():
        async with Client(server.create_mcp_server()) as client:
            return await client.list_tools()

    tools = asyncio.run(list_tools())

    assert "create_substack_draft" in [tool.name for tool in tools]


def test_the_mcp_tool_reports_the_draft_id_and_url(monkeypatch, tmp_path):
    (tmp_path / "one.png").write_bytes(PNG)
    fake = FakeSubstackClient()
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    async def call():
        async with Client(server.create_mcp_server()) as client:
            return await client.call_tool(
                "create_substack_draft",
                {"title": "T", "body": "![a](one.png)", "base_dir": str(tmp_path)},
            )

    result = asyncio.run(call())

    assert result.data.status == "draft_created"
    assert result.data.draft_id == 42
    assert result.data.url == "https://example.substack.com/publish/post/42"
    assert result.data.images_uploaded == 1


# Fallback export: a Substack failure never blocks the post.

ARTICLE = "## Section\n\nHello **world**\n\n![a diagram](one.png)\n\n![a photo](two.jpg)\n"
TOKEN = "s%3Afake-session-cookie-value"


@pytest.fixture
def credentials(monkeypatch):
    monkeypatch.setattr(settings, "substack_publication_url", "https://example.substack.com")
    monkeypatch.setattr(settings, "substack_session_token", SecretStr(TOKEN))
    monkeypatch.setattr(settings, "substack_user_id", "7")


def answer_with(monkeypatch, response):
    """Make the real HTTP client receive one canned answer for every POST, and record the paths."""
    paths = []

    def fake_post(url, *, json, headers, timeout):
        paths.append(url.removeprefix("https://example.substack.com"))
        return httpx.Response(request=httpx.Request("POST", url), **response)

    monkeypatch.setattr(httpx, "post", fake_post)
    return paths


def assert_exported(result, directory):
    assert result.status == "exported"
    assert result.draft_id is None and result.url is None
    assert result.images_uploaded == 0
    export = directory / EXPORT_FILENAME
    assert result.export_path == str(export.resolve())
    html = export.read_text()
    assert "<h2>Section</h2>" in html
    assert "<strong>world</strong>" in html
    assert '<img src="one.png" alt="a diagram"' in html
    assert '<img src="two.jpg" alt="a photo"' in html
    assert result.images_to_upload == [str((directory / "one.png").resolve()), str((directory / "two.jpg").resolve())]
    assert TOKEN not in result.model_dump_json()
    assert TOKEN not in html


def test_an_auth_failure_writes_the_export(credentials, monkeypatch, images):
    paths = answer_with(monkeypatch, {"status_code": 401, "text": "unauthorized"})

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "rejected the session cookie" in result.error
    assert "HTTP 401" in result.error
    assert paths == ["/api/v1/image"]


def test_an_http_5xx_writes_the_export(credentials, monkeypatch, images):
    answer_with(monkeypatch, {"status_code": 502, "text": "bad gateway"})

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "HTTP 502" in result.error


def test_a_malformed_response_writes_the_export(credentials, monkeypatch, images):
    answer_with(monkeypatch, {"status_code": 200, "json": {"unexpected": True}})

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "without an image url" in result.error


def test_invalid_json_writes_the_export(credentials, monkeypatch, images):
    answer_with(monkeypatch, {"status_code": 200, "text": "<html>login</html>"})

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "invalid JSON" in result.error


def test_a_network_error_writes_the_export(credentials, monkeypatch, images):
    def fail(url, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "post", fail)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "request failed" in result.error


def test_a_draft_failure_after_uploads_writes_the_export(monkeypatch, images):
    fake = FakeSubstackClient(draft_error=SubstackError("Substack /api/v1/drafts returned HTTP 503: down"))
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "HTTP 503" in result.error


def test_an_unexpected_client_exception_writes_the_export(monkeypatch, images):
    fake = FakeSubstackClient(upload_error=KeyError("contentType"))
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert "unexpected KeyError" in result.error


def test_missing_credentials_write_the_export_and_name_the_settings(monkeypatch, images):
    for name in ("substack_publication_url", "substack_session_token", "substack_user_id"):
        monkeypatch.setattr(settings, name, None)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    for name in ("SUBSTACK_PUBLICATION_URL", "SUBSTACK_SESSION_TOKEN", "SUBSTACK_USER_ID"):
        assert name in result.error


def test_the_cookie_value_never_reaches_the_result(credentials, monkeypatch, images):
    fake = FakeSubstackClient(upload_error=SubstackError(f"Substack echoed the cookie {TOKEN}"))
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert TOKEN not in result.error
    assert "[redacted]" in result.error


def test_an_image_outside_the_article_folder_is_referenced_by_file_uri(monkeypatch, tmp_path, images):
    article = tmp_path / "article"
    article.mkdir()
    monkeypatch.setattr(
        SubstackHttpClient, "from_settings", classmethod(lambda cls, session: FakeSubstackClient(upload_error=SubstackError("down")))
    )

    result = create_substack_draft(title="T", body=f"![x]({images / 'one.png'})\n", base_dir=str(article))

    html = (article / EXPORT_FILENAME).read_text()
    assert (images / "one.png").resolve().as_uri() in html
    assert result.images_to_upload == [str((images / "one.png").resolve())]


def test_a_content_error_still_fails_loudly_without_an_export(monkeypatch, tmp_path):
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: FakeSubstackClient()))

    with pytest.raises(SubstackImageError, match="image not found"):
        create_substack_draft(title="T", body="![x](missing.png)\n", base_dir=str(tmp_path))

    assert not (tmp_path / EXPORT_FILENAME).exists()


def test_the_success_path_creates_the_draft_and_writes_no_export(monkeypatch, images):
    fake = FakeSubstackClient()
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    result = create_substack_draft(title="T", subtitle="S", body=ARTICLE, base_dir=str(images))

    assert result.status == "draft_created"
    assert result.draft_id == 42
    assert result.images_uploaded == 2
    assert result.error is None and result.export_path is None
    assert [call[0] for call in fake.calls] == ["upload", "upload", "draft"]
    assert not (images / EXPORT_FILENAME).exists()


def test_the_mcp_tool_reports_the_export(monkeypatch, images):
    fake = FakeSubstackClient(upload_error=SubstackAuthError("Substack rejected the session cookie (HTTP 401)"))
    monkeypatch.setattr(SubstackHttpClient, "from_settings", classmethod(lambda cls, session: fake))

    async def call():
        async with Client(server.create_mcp_server()) as client:
            return await client.call_tool("create_substack_draft", {"title": "T", "body": ARTICLE, "base_dir": str(images)})

    result = asyncio.run(call())

    assert result.data.status == "exported"
    assert result.data.export_path == str((images / EXPORT_FILENAME).resolve())
    assert len(result.data.images_to_upload) == 2


# Session source order: Chrome profile, then SUBSTACK_SESSION_TOKEN, then the export.

CHROME_TOKEN = "s%3Afake-chrome-cookie-value"


def answer_like_substack(monkeypatch, *, status_code=200):
    """The real HTTP client talks to a fake Substack that records the Cookie header it received."""
    cookies = []

    def fake_post(url, *, json, headers, timeout):
        cookies.append(headers["Cookie"])
        request = httpx.Request("POST", url)
        if status_code != 200:
            return httpx.Response(status_code, text="unauthorized", request=request)
        if url.endswith("/api/v1/image"):
            return httpx.Response(200, json={"url": "https://substack-post-media.s3.amazonaws.com/1.png"}, request=request)
        return httpx.Response(200, json={"id": 99}, request=request)

    monkeypatch.setattr(httpx, "post", fake_post)
    return cookies


def chrome_has(monkeypatch, token):
    monkeypatch.setattr("src.utils.substack_session.read_chrome_session", lambda publication_url: token)


def test_the_chrome_cookie_signs_the_draft_when_found(credentials, monkeypatch, images):
    chrome_has(monkeypatch, CHROME_TOKEN)
    cookies = answer_like_substack(monkeypatch)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert result.status == "draft_created"
    assert result.session_source == "chrome"
    assert cookies and all(f"substack.sid={CHROME_TOKEN};" in cookie for cookie in cookies)
    assert CHROME_TOKEN not in result.model_dump_json()


def test_without_a_chrome_cookie_the_env_token_signs_the_draft(credentials, monkeypatch, images):
    chrome_has(monkeypatch, None)
    cookies = answer_like_substack(monkeypatch)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert result.status == "draft_created"
    assert result.session_source == "env"
    assert cookies and all(f"substack.sid={TOKEN};" in cookie for cookie in cookies)


def test_no_chrome_cookie_and_no_env_token_write_the_export(credentials, monkeypatch, images):
    chrome_has(monkeypatch, None)
    monkeypatch.setattr(settings, "substack_session_token", None)
    cookies = answer_like_substack(monkeypatch)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert result.session_source is None
    assert "SUBSTACK_SESSION_TOKEN" in result.error
    assert cookies == []


def test_an_api_error_with_the_chrome_cookie_writes_the_export_without_leaking_it(credentials, monkeypatch, images):
    chrome_has(monkeypatch, CHROME_TOKEN)

    def fail(url, **kwargs):
        raise httpx.ConnectError(f"refused {CHROME_TOKEN}")

    monkeypatch.setattr(httpx, "post", fail)

    result = create_substack_draft(title="T", body=ARTICLE, base_dir=str(images))

    assert_exported(result, images)
    assert result.session_source == "chrome"
    assert CHROME_TOKEN not in result.model_dump_json()
    assert "[redacted]" in result.error
