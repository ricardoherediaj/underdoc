"""s3-004: the Substack interface only uploads images and creates drafts."""

import base64
import inspect
import json

import pytest

from src.tools import substack_draft
from src.utils import substack, substack_document
from src.utils.substack import (
    ALLOWED_ENDPOINTS,
    DRAFT_ENDPOINT,
    IMAGE_ENDPOINT,
    SubstackError,
    SubstackHttpClient,
    draft_payload,
    image_payload,
)


def test_image_payload_is_a_data_uri():
    assert image_payload(b"abc", "image/png") == {"image": "data:image/png;base64," + base64.b64encode(b"abc").decode()}


def test_draft_payload_has_the_editor_shape():
    payload = draft_payload(title="T", subtitle="S", body={"type": "doc", "content": []}, user_id=7)
    assert payload["draft_title"] == "T"
    assert payload["draft_subtitle"] == "S"
    assert json.loads(payload["draft_body"]) == {"type": "doc", "content": []}
    assert payload["draft_bylines"] == [{"id": 7, "is_guest": False}]
    assert "is_published" not in payload


def test_only_the_image_and_draft_endpoints_are_allowed():
    assert ALLOWED_ENDPOINTS == {IMAGE_ENDPOINT, DRAFT_ENDPOINT}
    assert not any("publish" in endpoint for endpoint in ALLOWED_ENDPOINTS)


def test_the_client_refuses_a_publish_endpoint():
    client = SubstackHttpClient(publication_url="https://example.substack.com", session_token="fake", user_id="1")
    with pytest.raises(SubstackError, match="refusing"):
        client._post("/api/v1/drafts/42/publish", {"send": True})


def test_the_interface_has_no_publish_method():
    for cls in (substack.SubstackClient, substack.SubstackHttpClient):
        public = {name for name in dir(cls) if not name.startswith("_")}
        assert not any("publish" in name for name in public), cls


def test_no_publish_call_in_the_source():
    for module in (substack, substack_draft, substack_document):
        source = inspect.getsource(module)
        assert "publish_draft" not in source, module.__name__
        assert '/publish"' not in source and "/publish'" not in source, module.__name__
