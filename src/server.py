"""Underdoc MCP server."""

import os
from argparse import ArgumentParser
from collections.abc import Mapping
from dataclasses import dataclass

from fastmcp import FastMCP
from fastmcp.server.auth.providers.descope import DescopeProvider

from .config.settings import settings
from .routers.prompts import register_mcp_prompts
from .routers.resources import register_mcp_resources
from .routers.tools import register_mcp_tools

DEFAULT_TRANSPORT = "stdio"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


@dataclass(frozen=True)
class ServerConfig:
    """Where and how the MCP server listens."""

    transport: str
    host: str
    port: int


def resolve_server_config(
    transport: str | None = None,
    host: str | None = None,
    port: int | None = None,
    env: Mapping[str, str] | None = None,
) -> ServerConfig:
    """Resolve transport, host and port from flags, then environment, then defaults.

    Flags win over environment variables. Locally the defaults stay stdio on
    127.0.0.1:8000. The Docker image sets UNDERDOC_TRANSPORT=http and
    UNDERDOC_HOST=0.0.0.0, and Cloud Run provides the port in PORT.
    """
    env = os.environ if env is None else env
    if port is None:
        port = int(env.get("UNDERDOC_PORT") or env.get("PORT") or DEFAULT_PORT)
    return ServerConfig(
        transport=transport or env.get("UNDERDOC_TRANSPORT") or DEFAULT_TRANSPORT,
        host=host or env.get("UNDERDOC_HOST") or DEFAULT_HOST,
        port=port,
    )


def create_mcp_server() -> FastMCP:
    """Create and configure the MCP server instance."""
    auth_provider = None
    if settings.descope_project_id and settings.server_base_url:
        auth_provider = DescopeProvider(
            project_id=settings.descope_project_id,
            descope_base_url=settings.descope_base_url,
            base_url=settings.server_base_url,
        )
    elif os.environ.get("K_SERVICE"):
        # Cloud Run sets K_SERVICE. The service is public at the IAM layer and Descope
        # is its only auth, so refuse to start rather than serve without it.
        raise RuntimeError("Running on Cloud Run without DESCOPE_PROJECT_ID and SERVER_URL; refusing to start unauthenticated.")

    mcp = FastMCP(name=settings.server_name, version=settings.version, auth=auth_provider)

    register_mcp_tools(mcp)
    register_mcp_resources(mcp)
    register_mcp_prompts(mcp)

    return mcp


def main() -> None:
    parser = ArgumentParser(description="Underdoc MCP server")
    parser.add_argument(
        "--transport",
        "-t",
        choices=["stdio", "http"],
        default=None,
        help="The transport protocol to use for the MCP server (default: stdio, or $UNDERDOC_TRANSPORT).",
    )
    parser.add_argument(
        "--host",
        default=None,
        help=f"The host to bind for HTTP (default: {DEFAULT_HOST}, or $UNDERDOC_HOST).",
    )
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        default=None,
        help=f"The port to bind for HTTP (default: {DEFAULT_PORT}, or $UNDERDOC_PORT/$PORT).",
    )
    args = parser.parse_args()

    config = resolve_server_config(args.transport, args.host, args.port)
    run_kwargs: dict[str, object] = {"transport": config.transport}
    if config.transport == "http":
        run_kwargs |= {"host": config.host, "port": config.port}

    create_mcp_server().run(**run_kwargs)


if __name__ == "__main__":
    main()
