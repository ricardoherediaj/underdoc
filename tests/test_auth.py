"""Tests for Descope authentication (s4-002)."""

from unittest.mock import patch

from src.config.settings import Settings
from src.server import create_mcp_server


def make_settings(**overrides):
    with patch.dict("os.environ", {}, clear=True):
        return Settings(_env_file=None, **overrides)


class TestDescopeAuth:
    """The server creates a DescopeProvider when credentials are present."""

    def test_no_auth_without_descope_settings(self):
        """Without DESCOPE_PROJECT_ID, the server has no auth."""
        settings = make_settings()
        with patch("src.server.settings", settings):
            mcp = create_mcp_server()
        assert mcp.auth is None

    def test_auth_with_descope_settings(self):
        """With DESCOPE_PROJECT_ID and SERVER_URL, the server has an auth provider."""
        settings = make_settings(
            descope_project_id="P3NOLdzc2L2cUR93vU4o73oLDEh2",
            SERVER_URL="https://example.com",
        )
        with patch("src.server.settings", settings):
            mcp = create_mcp_server()
        assert mcp.auth is not None

    def test_no_auth_without_server_url(self):
        """Without SERVER_URL, the server has no auth even with project ID."""
        settings = make_settings(descope_project_id="P3NOLdzc2L2cUR93vU4o73oLDEh2")
        with patch("src.server.settings", settings):
            mcp = create_mcp_server()
        assert mcp.auth is None
