"""Tests for Descope authentication (s4-002)."""

import sys
from unittest.mock import AsyncMock, patch

import pytest
from fastmcp.server.auth.providers.jwt import RSAKeyPair
from starlette.testclient import TestClient

from src import server
from src.config.settings import Settings
from src.server import OwnerOnlyDescopeProvider, create_mcp_server

PROJECT_ID = "P3NOLdzc2L2cUR93vU4o73oLDEh2"
DESCOPE_BASE_URL = "https://api.descope.com"
PROJECT_ISSUER = f"{DESCOPE_BASE_URL}/v1/apps/{PROJECT_ID}"
MCP_SERVER_ID = "RS3NOfqpq9dUrLSedyD5XeHUVNi25"
MCP_SERVER_ISSUER = f"{DESCOPE_BASE_URL}/v1/apps/agentic/{PROJECT_ID}/{MCP_SERVER_ID}"
RESOURCE_URI = "https://example.com/mcp"
OWNER = "K-owner-subject"
STRANGER = "U-signed-up-stranger"
CLAUDE_CLIENT = "claude-dcr-client"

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


def descope_settings(**overrides):
    values = {
        "DESCOPE_PROJECT_ID": PROJECT_ID,
        "SERVER_URL": "https://example.com",
        "DESCOPE_ALLOWED_SUBJECTS": f"{OWNER}, another-owner-key",
        "DESCOPE_ALLOWED_CLIENTS": CLAUDE_CLIENT,
    } | overrides
    return make_settings(**values)


class TestDescopeAuthWiring:
    """Descope is either fully configured, or absent; a partial config is an error."""

    def test_no_auth_without_descope_settings(self):
        with patch("src.server.settings", make_settings()):
            mcp = create_mcp_server()
        assert mcp.auth is None

    def test_auth_with_descope_settings(self):
        with patch("src.server.settings", descope_settings()):
            mcp = create_mcp_server()
        assert isinstance(mcp.auth, OwnerOnlyDescopeProvider)
        assert mcp.auth.allowed_subjects == frozenset({OWNER, "another-owner-key"})

    @pytest.mark.parametrize(
        ("overrides", "missing"),
        [
            ({"SERVER_URL": ""}, "SERVER_URL"),
            ({"DESCOPE_PROJECT_ID": "  "}, "DESCOPE_PROJECT_ID"),
            ({"DESCOPE_ALLOWED_SUBJECTS": " , "}, "DESCOPE_ALLOWED_SUBJECTS"),
        ],
    )
    def test_partial_config_is_an_error(self, overrides, missing):
        with (
            patch("src.server.settings", descope_settings(**overrides)),
            pytest.raises(RuntimeError, match=f"partially configured; missing {missing}"),
        ):
            create_mcp_server()

    def test_only_server_url_is_an_error(self):
        with (
            patch("src.server.settings", make_settings(SERVER_URL="https://example.com")),
            pytest.raises(RuntimeError, match="partially configured"),
        ):
            create_mcp_server()

    def test_only_mcp_server_id_is_an_error(self):
        with (
            patch("src.server.settings", make_settings(DESCOPE_MCP_SERVER_ID=MCP_SERVER_ID)),
            pytest.raises(RuntimeError, match="partially configured"),
        ):
            create_mcp_server()

    @pytest.mark.parametrize("project_id", [None, "", "   "])
    def test_refuses_to_start_on_cloud_run_without_descope(self, project_id):
        """Cloud Run is public at the IAM layer, so missing Descope settings must fail closed."""
        with (
            patch("src.server.settings", make_settings(DESCOPE_PROJECT_ID=project_id)),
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
        assert isinstance(mcp.auth, OwnerOnlyDescopeProvider)


class TestMainRefusesExposedHttpWithoutAuth:
    """The image binds 0.0.0.0; outside Cloud Run it must not serve tools without auth either."""

    class FakeMCP:
        auth = None

        def __init__(self):
            self.calls = []

        def run(self, **kwargs):
            self.calls.append(kwargs)

    def run_main(self, monkeypatch, host, config):
        fake = self.FakeMCP()
        monkeypatch.setattr(server, "create_mcp_server", lambda: fake)
        monkeypatch.setattr(server, "settings", config)
        monkeypatch.setattr(sys, "argv", ["src.server", "--transport", "http", "--host", host, "--port", "8080"])
        server.main()
        return fake

    def test_refuses_public_host_without_auth(self, monkeypatch):
        with pytest.raises(RuntimeError, match="Refusing to serve HTTP on 0.0.0.0"):
            self.run_main(monkeypatch, "0.0.0.0", make_settings())

    def test_allows_loopback_without_auth(self, monkeypatch):
        fake = self.run_main(monkeypatch, "127.0.0.1", make_settings())
        assert fake.calls == [{"transport": "http", "host": "127.0.0.1", "port": 8080}]

    def test_explicit_opt_out_allows_public_host(self, monkeypatch):
        fake = self.run_main(monkeypatch, "0.0.0.0", make_settings(UNDERDOC_ALLOW_UNAUTHENTICATED=True))
        assert fake.calls == [{"transport": "http", "host": "0.0.0.0", "port": 8080}]


class TestDescopeAuthHttp:
    """Over HTTP, only valid Descope tokens from an allowed subject get through.

    Descope's JWKS is replaced by a local RSA key so no network call is made; the
    verifier still checks signature, issuer, audience, expiry and subject.
    """

    @pytest.fixture
    def keys(self):
        return RSAKeyPair.generate()

    @pytest.fixture
    def client(self, keys):
        with patch("src.server.settings", descope_settings()):
            mcp = create_mcp_server()
        assert isinstance(mcp.auth, OwnerOnlyDescopeProvider)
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
        token = RSAKeyPair.generate().create_token(subject=OWNER, issuer=PROJECT_ISSUER, audience=PROJECT_ID)
        assert self.call(client, token).status_code == 401

    def test_rejects_token_for_another_project(self, client, keys):
        token = keys.create_token(subject=OWNER, issuer=f"{DESCOPE_BASE_URL}/v1/apps/Pother", audience="Pother")
        assert self.call(client, token).status_code == 401

    def test_rejects_expired_token(self, client, keys):
        token = keys.create_token(subject=OWNER, issuer=PROJECT_ISSUER, audience=PROJECT_ID, expires_in_seconds=-60)
        assert self.call(client, token).status_code == 401

    def test_rejects_valid_token_from_subject_not_on_allowlist(self, client, keys):
        """Anyone who signs up to the Descope project gets a valid token; it must not get in."""
        token = keys.create_token(subject=STRANGER, issuer=PROJECT_ISSUER, audience=PROJECT_ID)
        assert self.call(client, token).status_code == 401

    def test_rejects_stranger_through_tenant_issuer(self, client, keys):
        token = keys.create_token(subject=STRANGER, issuer=f"{PROJECT_ISSUER}/T-tenant", audience=PROJECT_ID)
        assert self.call(client, token).status_code == 401

    def test_accepts_owner_through_tenant_issuer(self, client, keys):
        """fastmcp accepts every issuer form of the project (tenant, agentic); the allowlist still applies."""
        token = keys.create_token(subject=OWNER, issuer=f"{PROJECT_ISSUER}/T-tenant", audience=PROJECT_ID)
        assert self.call(client, token).status_code == 200

    def test_accepts_valid_token_from_owner(self, client, keys):
        token = keys.create_token(subject=OWNER, issuer=PROJECT_ISSUER, audience=PROJECT_ID)
        response = self.call(client, token)
        assert response.status_code == 200
        assert "serverInfo" in response.text

    # Tokens Claude gets through the Descope MCP Server resource (DCR): agentic issuer,
    # aud = the resource URI (SERVER_URL + /mcp), not the project ID.
    def test_accepts_owner_mcp_server_token(self, client, keys):
        token = keys.create_token(
            subject=OWNER, issuer=MCP_SERVER_ISSUER, audience=[RESOURCE_URI], additional_claims={"azp": CLAUDE_CLIENT}
        )
        assert self.call(client, token).status_code == 200

    def test_rejects_owner_mcp_server_token_from_unlisted_client(self, client, keys):
        """Anyone can register a DCR client and phish the owner into signing in; that token has the owner's sub."""
        token = keys.create_token(
            subject=OWNER, issuer=MCP_SERVER_ISSUER, audience=[RESOURCE_URI], additional_claims={"azp": "attacker-client"}
        )
        assert self.call(client, token).status_code == 401

    def test_rejects_owner_mcp_server_token_without_client(self, client, keys):
        token = keys.create_token(subject=OWNER, issuer=MCP_SERVER_ISSUER, audience=[RESOURCE_URI])
        assert self.call(client, token).status_code == 401

    def test_rejects_refresh_token(self, client, keys):
        token = keys.create_token(subject=OWNER, issuer=PROJECT_ISSUER, audience=PROJECT_ID, additional_claims={"drn": "DSR"})
        assert self.call(client, token).status_code == 401

    def test_rejects_stranger_mcp_server_token(self, client, keys):
        token = keys.create_token(
            subject=STRANGER, issuer=MCP_SERVER_ISSUER, audience=[RESOURCE_URI], additional_claims={"azp": CLAUDE_CLIENT}
        )
        assert self.call(client, token).status_code == 401

    def test_rejects_owner_token_for_another_resource(self, client, keys):
        token = keys.create_token(
            subject=OWNER, issuer=MCP_SERVER_ISSUER, audience=["https://other.example.com/mcp"], additional_claims={"azp": CLAUDE_CLIENT}
        )
        assert self.call(client, token).status_code == 401


class TestOAuthMetadata:
    """Protected resource metadata points clients at the right Descope issuer."""

    def metadata(self, config):
        with patch("src.server.settings", config):
            mcp = create_mcp_server()
        with TestClient(mcp.http_app(path="/mcp")) as test_client:
            return test_client.get("/.well-known/oauth-protected-resource/mcp").json()

    def test_advertises_mcp_server_issuer_when_configured(self):
        data = self.metadata(descope_settings(DESCOPE_MCP_SERVER_ID=MCP_SERVER_ID))
        assert data["resource"] == RESOURCE_URI
        assert [s.rstrip("/") for s in data["authorization_servers"]] == [MCP_SERVER_ISSUER]
        assert data["scopes_supported"] == ["openid", "profile", "email", "offline_access"]

    def test_advertises_project_issuer_by_default(self):
        data = self.metadata(descope_settings())
        assert data["resource"] == RESOURCE_URI
        assert [s.rstrip("/") for s in data["authorization_servers"]] == [PROJECT_ISSUER]
