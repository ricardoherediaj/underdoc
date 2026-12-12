"""Incident 2 (docs/incidents.md): the approval tool always failed closed in Claude Code.

Claude Code negotiates MCP 2026-07-28, where the server cannot push `ctx.elicit`; the tool must return an
input request instead. Bad code: `src/tools/approval.py` at a85e525 (ctx.elicit only). Fixed in #11 (aefee9e).
"""

import asyncio

from fastmcp import Client

from src import server


def test_incident_2_approval_reaches_the_human_on_mcp_2026_07_28():
    prompts = []

    async def ricardo_approves(message, response_type, params, context):
        prompts.append(message)
        return {"approve": True, "feedback": ""}

    async def run():
        async with Client(server.create_mcp_server(), mode="2026-07-28", elicitation_handler=ricardo_approves) as client:
            assert client.protocol_version == "2026-07-28"
            result = await client.call_tool("approve_angle_and_structure", {"angle": "An angle.", "structure": "1. One"})
            return result.structured_content

    result = asyncio.run(run())

    assert result["status"] == "approved", result
    assert len(prompts) == 1
