import asyncio
import sys

from fastmcp import Client

from src import server


async def capabilities(mcp):
    async with Client(mcp) as client:
        return await client.list_tools(), await client.list_resources(), await client.list_prompts()


def test_server_builds_and_registers_routers(monkeypatch):
    called = []
    for name in ("register_mcp_tools", "register_mcp_resources", "register_mcp_prompts"):
        monkeypatch.setattr(server, name, lambda mcp, name=name: called.append(name))
    mcp = server.create_mcp_server()
    assert mcp.name == "underdoc"
    assert called == ["register_mcp_tools", "register_mcp_resources", "register_mcp_prompts"]


def test_server_exposes_voice_resources_tools_and_the_hitl_prompt():
    tools, resources, prompts = asyncio.run(capabilities(server.create_mcp_server()))
    assert [tool.name for tool in tools] == ["create_substack_draft", "interview_author", "approve_angle_and_structure", "write_brief"]
    assert resources and all(str(resource.uri).startswith("voice://") for resource in resources)
    assert [prompt.name for prompt in prompts] == ["post_angle_and_structure"]


def test_server_config_defaults_to_stdio_on_localhost():
    config = server.resolve_server_config(env={})
    assert config == server.ServerConfig(transport="stdio", host="127.0.0.1", port=8000)


def test_server_config_reads_environment():
    config = server.resolve_server_config(env={"UNDERDOC_TRANSPORT": "http", "UNDERDOC_HOST": "0.0.0.0", "UNDERDOC_PORT": "9000"})
    assert config == server.ServerConfig(transport="http", host="0.0.0.0", port=9000)


def test_server_config_port_reads_cloud_run_port_variable():
    assert server.resolve_server_config(env={"PORT": "8080"}).port == 8080
    assert server.resolve_server_config(env={"PORT": "8080", "UNDERDOC_PORT": "9000"}).port == 9000


def test_server_config_flags_override_environment():
    config = server.resolve_server_config(
        transport="http",
        host="0.0.0.0",
        port=8080,
        env={"UNDERDOC_TRANSPORT": "stdio", "UNDERDOC_HOST": "127.0.0.1", "UNDERDOC_PORT": "9000"},
    )
    assert config == server.ServerConfig(transport="http", host="0.0.0.0", port=8080)


class FakeMCP:
    def __init__(self):
        self.calls = []

    def run(self, **kwargs):
        self.calls.append(kwargs)


def clear_server_env(monkeypatch):
    for name in ("UNDERDOC_TRANSPORT", "UNDERDOC_HOST", "UNDERDOC_PORT", "PORT"):
        monkeypatch.delenv(name, raising=False)


def test_main_without_arguments_runs_stdio(monkeypatch):
    fake = FakeMCP()
    monkeypatch.setattr(server, "create_mcp_server", lambda: fake)
    monkeypatch.setattr(sys, "argv", ["src.server"])
    clear_server_env(monkeypatch)

    server.main()

    assert fake.calls == [{"transport": "stdio"}]


def test_main_flags_override_environment(monkeypatch):
    fake = FakeMCP()
    monkeypatch.setattr(server, "create_mcp_server", lambda: fake)
    monkeypatch.setattr(sys, "argv", ["src.server", "--transport", "http", "--host", "0.0.0.0", "--port", "8080"])
    monkeypatch.setattr(server.settings, "allow_unauthenticated", True)  # FakeMCP has no auth; see tests/test_auth.py
    monkeypatch.setenv("UNDERDOC_TRANSPORT", "stdio")
    monkeypatch.setenv("UNDERDOC_HOST", "127.0.0.1")
    monkeypatch.setenv("UNDERDOC_PORT", "9000")

    server.main()

    assert fake.calls == [{"transport": "http", "host": "0.0.0.0", "port": 8080}]
