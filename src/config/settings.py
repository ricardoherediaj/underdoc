"""Server configuration settings."""

import os

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def env_file_path() -> str:
    return os.getenv("ENV_FILE_PATH", ".env")


class Settings(BaseSettings):
    """Application settings for the Underdoc MCP server."""

    model_config = SettingsConfigDict(env_file=env_file_path(), extra="ignore", env_file_encoding="utf-8")

    server_name: str = Field(default="underdoc", description="The name of the server")
    version: str = Field(default="0.1.0", description="The version of the server")

    opencode_api_key: SecretStr | None = Field(default=None, alias="OPENCODE_API_KEY", description="OpenCode Go key")
    opik_api_key: SecretStr | None = Field(default=None, alias="OPIK_API_KEY", description="Opik observability key")
    opik_workspace: str | None = Field(default=None, alias="OPIK_WORKSPACE", description="Opik workspace")
    opik_project_name: str = Field(default="underdoc", alias="OPIK_PROJECT_NAME", description="Opik project the server traces to")
    underdoc_harness_path: str | None = Field(default=None, alias="UNDERDOC_HARNESS_PATH", description="Path to the voice rules")

    substack_publication_url: str | None = Field(default=None, alias="SUBSTACK_PUBLICATION_URL", description="Substack publication URL")
    substack_session_token: SecretStr | None = Field(default=None, alias="SUBSTACK_SESSION_TOKEN", description="Substack session cookie")
    substack_user_id: str | None = Field(default=None, alias="SUBSTACK_USER_ID", description="Substack user id")
    substack_chrome_cookie: bool = Field(
        default=True, alias="SUBSTACK_CHROME_COOKIE", description="Read substack.sid from the local Chrome profile before the env token"
    )

    # Descope authentication
    descope_project_id: str | None = Field(default=None, alias="DESCOPE_PROJECT_ID", description="Descope project ID for auth")
    descope_base_url: str = Field(default="https://api.descope.com", alias="DESCOPE_BASE_URL", description="Descope API base URL")
    server_base_url: str | None = Field(default=None, alias="SERVER_URL", description="Public URL for OAuth callbacks")
    descope_mcp_server_id: str | None = Field(
        default=None,
        alias="DESCOPE_MCP_SERVER_ID",
        description="Descope MCP Server resource ID (RS...); when set, OAuth metadata advertises its issuer for DCR",
    )
    descope_allowed_subjects: str = Field(
        default="",
        alias="DESCOPE_ALLOWED_SUBJECTS",
        description="Descope subjects (user or access key IDs) allowed to call the server, separated by commas, spaces or semicolons",
    )
    descope_allowed_clients: str = Field(
        default="",
        alias="DESCOPE_ALLOWED_CLIENTS",
        description="OAuth client IDs (DCR clients such as Claude) allowed to use MCP Server tokens; empty rejects every such token",
    )
    allow_unauthenticated: bool = Field(
        default=False,
        alias="UNDERDOC_ALLOW_UNAUTHENTICATED",
        description="Allow HTTP on a non-loopback host without Descope (never on Cloud Run)",
    )


settings = Settings()
