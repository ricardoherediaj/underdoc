"""Underdoc MCP server."""

import os
import re
from argparse import ArgumentParser
from collections.abc import Mapping
from dataclasses import dataclass

from fastmcp import FastMCP
from fastmcp.server.auth import AccessToken
from fastmcp.server.auth.providers.descope import DescopeProvider, _DescopeJWTVerifier

from .config.settings import Settings, settings
from .routers.prompts import register_mcp_prompts
from .routers.resources import register_mcp_resources
from .routers.tools import register_mcp_tools
from .utils.observability import configure_opik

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


LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class OwnerOnlyDescopeProvider(DescopeProvider):
    """Descope provider that also checks who the caller is and through which client.

    DescopeProvider accepts any valid token minted by the project, so anyone able to
    sign up would get in. This provider also requires:
    - the token subject to be on an allowlist (who);
    - for tokens issued by an MCP Server resource (OAuth clients registered through
      DCR, such as Claude), the client ID to be on an allowlist too (through which
      client). Otherwise anyone could register a client and phish the owner into
      signing in, getting a token whose subject is the owner;
    - the token not to be a Descope refresh token (drn DSR).
    Any other token is treated as invalid (401).
    """

    def __init__(self, *, allowed_subjects: frozenset[str], allowed_clients: frozenset[str], agentic_issuer_prefix: str, **kwargs):
        super().__init__(**kwargs)
        self.allowed_subjects = allowed_subjects
        self.allowed_clients = allowed_clients
        self.agentic_issuer_prefix = agentic_issuer_prefix

    async def verify_token(self, token: str) -> AccessToken | None:
        access_token = await super().verify_token(token)
        if access_token is None or access_token.subject not in self.allowed_subjects:
            return None
        claims = access_token.claims or {}
        if claims.get("drn") == "DSR":
            return None
        if str(claims.get("iss", "")).startswith(self.agentic_issuer_prefix):
            client_id = claims.get("client_id") or claims.get("azp")
            if client_id not in self.allowed_clients:
                return None
        return access_token


def _split_ids(value: str) -> frozenset[str]:
    return frozenset(s for s in re.split(r"[\s,;]+", value) if s)


def build_auth_provider(config: Settings) -> OwnerOnlyDescopeProvider | None:
    """Build the Descope provider, or None when Descope is not configured at all.

    A partial configuration is an error, never a silent fallback to no auth.
    """
    project_id = (config.descope_project_id or "").strip()
    server_url = (config.server_base_url or "").strip()
    mcp_server_id = (config.descope_mcp_server_id or "").strip()
    subjects = _split_ids(config.descope_allowed_subjects)
    clients = _split_ids(config.descope_allowed_clients)
    if not (project_id or server_url or subjects or mcp_server_id or clients):
        return None
    missing = [
        name
        for name, value in (("DESCOPE_PROJECT_ID", project_id), ("SERVER_URL", server_url), ("DESCOPE_ALLOWED_SUBJECTS", subjects))
        if not value
    ]
    if missing:
        raise RuntimeError(f"Descope auth is partially configured; missing {', '.join(missing)}.")
    base = config.descope_base_url.strip().rstrip("/")
    resource_uri = f"{server_url.rstrip('/')}/mcp"
    # Tokens a client gets for the Descope MCP Server resource carry the resource URI in
    # aud; access-key and project tokens carry the project ID. Either is accepted, and the
    # subject allowlist still applies to both.
    verifier = _DescopeJWTVerifier(
        descope_base_url=base,
        project_id=project_id,
        jwks_uri=f"{base}/{project_id}/.well-known/jwks.json",
        issuer=f"{base}/v1/apps/{project_id}",
        algorithm="RS256",
        audience=[project_id, resource_uri],
    )
    if mcp_server_id:
        # Advertise the MCP Server resource's issuer, where clients register (DCR).
        location = {"config_url": f"{base}/v1/apps/agentic/{project_id}/{mcp_server_id}/.well-known/openid-configuration"}
    else:
        location = {"project_id": project_id, "descope_base_url": base}
    return OwnerOnlyDescopeProvider(
        allowed_subjects=subjects,
        allowed_clients=clients,
        agentic_issuer_prefix=f"{base}/v1/apps/agentic/{project_id}/",
        base_url=server_url,
        token_verifier=verifier,
        # Only scopes a dynamically registered client can be granted; advertising any
        # other (Descope's discovery lists phone) makes sign-in fail with invalid_scope.
        scopes_supported=["openid", "profile", "email", "offline_access"],
        **location,
    )


def create_mcp_server() -> FastMCP:
    """Create and configure the MCP server instance."""
    auth_provider = build_auth_provider(settings)
    if auth_provider is None and os.environ.get("K_SERVICE"):
        # Cloud Run sets K_SERVICE. The service is public at the IAM layer and Descope
        # is its only auth, so refuse to start rather than serve without it.
        raise RuntimeError("Running on Cloud Run without Descope settings; refusing to start unauthenticated.")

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

    mcp = create_mcp_server()
    exposed = config.transport == "http" and config.host not in LOOPBACK_HOSTS
    if exposed and getattr(mcp, "auth", None) is None and not settings.allow_unauthenticated:
        raise RuntimeError(
            f"Refusing to serve HTTP on {config.host} without Descope auth. "
            "Set the Descope settings, bind to 127.0.0.1, or set UNDERDOC_ALLOW_UNAUTHENTICATED=true."
        )
    mcp.run(**run_kwargs)


if __name__ == "__main__":
    configure_opik(settings)
    main()
