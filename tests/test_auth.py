"""Tests for Descope authentication (s4-002)."""

from unittest.mock import AsyncMock, patch

import pytest
from fastmcp.server.auth.providers.descope import DescopeProvider
from fastmcp.server.auth.providers.jwt import RSAKeyPair
from starlette.testclient import TestClient

from src.config.settings import Settings
from src.server import create_mcp_server

PROJECT_ID = "P3NOLdzc2L2cUR93vU4o73oLDEh2"
DESCOPE_BASE_URL = "https://api.descope.com"
PROJECT_ISSUER = f"{DESCOPE_BASE_URL}/v1/apps/{PROJECT_ID}"

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "auth-test", "version": "0"},
    },
}
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def make_settings(**overrides):
    with patch.dict("os.environ", {}, clear=True):
        return Settings(_env_file=None, **overrides)


def descope_settings():
    return make_settings(descope_project_id=PROJECT_ID, SERVER_URL="https://example.com")


class TestDescopeAuthWiring:
    """The server creates a DescopeProvider only when credentials are present."""

    def test_no_auth_without_descope_settings(self):
        settings = make_settings()
        with patch("src.server.settings", settings):
            mcp = create_mcp_server()
        assert mcp.auth is None

    def test_auth_with_descope_settings(self):
        with patch("src.server.settings", descope_settings()):
            mcp = create_mcp_server()
        assert mcp.auth is not None

    def test_no_auth_without_server_url(self):
        settings = make_settings(descope_project_id=PROJECT_ID)
        with patch("src.server.settings", settings):
            mcp = create_mcp_server()
        assert mcp.auth is None

    def test_refuses_to_start_on_cloud_run_without_descope(self):
        """Cloud Run is public at the IAM layer, so missing Descope settings must fail closed."""
        with (
            patch("src.server.settings", make_settings()),
            patch.dict("os.environ", {"K_SERVICE": "underdoc-mcp-server"}),
            pytest.raises(RuntimeError, match="refusing to start unauthenticated"),
        ):
            create_mcp_server()

    def test_starts_on_cloud_run_with_descope(self):
        with (
            patch("src.server.settings", descope_settings()),
            patch.dict("os.environ", {"K_SERVICE": "underdoc-mcp-server"}),
        ):
            mcp = create_mcp_server()
        assert isinstance(mcp.auth, DescopeProvider)


class TestDescopeAuthHttp:
    """Over HTTP, calls without a valid Descope token are rejected and valid ones accepted.

    Descope's JWKS is replaced by a local RSA key so no network call is made; the
    verifier still checks signature, issuer, audience and expiry.
    """

    @pytest.fixture
    def keys(self):
        return RSAKeyPair.generate()

    @pytest.fixture
    def client(self, keys):
        with patch("src.server.settings", descope_settings()):
            mcp = create_mcp_server()
        assert isinstance(mcp.auth, DescopeProvider)
        verifier = mcp.auth.token_verifier
        with (
            patch.object(verifier, "_get_jwks_key", AsyncMock(return_value=keys.public_key)),
            TestClient(mcp.http_app(path="/mcp")) as test_client,
        ):
            yield test_client

    def call(self, client, token=None):
        headers = dict(MCP_HEADERS)
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return client.post("/mcp", json=INITIALIZE, headers=headers)

    def test_rejects_call_without_token(self, client):
        response = self.call(client)
        assert response.status_code == 401
        assert "Bearer" in response.headers.get("www-authenticate", "")

    def test_rejects_malformed_token(self, client):
        assert self.call(client, "not-a-jwt").status_code == 401

    def test_rejects_token_signed_by_another_key(self, client):
        other = RSAKeyPair.generate()
        token = other.create_token(issuer=PROJECT_ISSUER, audience=PROJECT_ID)
        assert self.call(client, token).status_code == 401

    def test_rejects_token_for_another_project(self, client, keys):
        token = keys.create_token(issuer=f"{DESCOPE_BASE_URL}/v1/apps/Pother", audience="Pother")
        assert self.call(client, token).status_code == 401

    def test_rejects_expired_token(self, client, keys):
        token = keys.create_token(issuer=PROJECT_ISSUER, audience=PROJECT_ID, expires_in_seconds=-60)
        assert self.call(client, token).status_code == 401

    def test_accepts_valid_descope_token(self, client, keys):
        token = keys.create_token(issuer=PROJECT_ISSUER, audience=PROJECT_ID)
        response = self.call(client, token)
        assert response.status_code == 200
        assert "serverInfo" in response.text
