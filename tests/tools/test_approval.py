"""The HITL approval step (s3-003), driven through FastMCP's in-memory client."""

import asyncio

from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult

from src import server

ANGLE = "Build the harness before the agent."
STRUCTURE = "1. The pain\n2. The harness\n3. What broke\n4. Takeaway"


def call_approval(handler=None, mode="legacy", **arguments):
    """Call the approval tool as a client would; `handler` plays Ricardo answering the elicitation.

    `mode="legacy"` is the handshake era (spec 2025-06-18), where the server can send an elicitation
    request back to the client in the middle of a tool call.
    """
    prompts = []

    async def recording_handler(message, response_type, params, context):
        prompts.append(message)
        return handler(message)

    async def run():
        kwargs = {"elicitation_handler": recording_handler} if handler else {}
        kwargs["mode"] = mode
        async with Client(server.create_mcp_server(), **kwargs) as client:
            result = await client.call_tool("approve_angle_and_structure", {"angle": ANGLE, "structure": STRUCTURE, **arguments})
            return result.structured_content

    return asyncio.run(run()), prompts


def test_accept_with_approval_lets_the_chain_write():
    result, prompts = call_approval(lambda message: {"approve": True, "feedback": ""})
    assert result["status"] == "approved"
    assert "Write the draft" in result["next_step"]
    assert ANGLE in prompts[0] and STRUCTURE.splitlines()[0] in prompts[0]


def test_rejection_with_feedback_returns_to_the_angle_step():
    result, _ = call_approval(lambda message: {"approve": False, "feedback": "Lead with what broke."})
    assert result["status"] == "revise"
    assert result["feedback"] == "Lead with what broke."
    assert "angle step" in result["next_step"]


def test_decline_returns_to_the_angle_step():
    result, _ = call_approval(lambda message: ElicitResult(action="decline"))
    assert result["status"] == "revise"
    assert "angle step" in result["next_step"]


def test_cancel_stops_the_chain():
    result, _ = call_approval(lambda message: ElicitResult(action="cancel"))
    assert result["status"] == "cancelled"
    assert "write nothing" in result["next_step"]


def test_client_without_elicitation_fails_closed():
    result, prompts = call_approval(handler=None)
    assert result["status"] == "unsupported"
    assert "write nothing" in result["next_step"]
    assert prompts == []


def test_connection_without_server_initiated_requests_fails_closed():
    """On a 2026-07-28 connection the server cannot push an elicitation, so nothing is approved."""
    result, prompts = call_approval(lambda message: {"approve": True, "feedback": ""}, mode="auto")
    assert result["status"] == "unsupported"
    assert prompts == []


def test_revision_is_shown_as_a_diff_against_the_previous_proposal():
    _, prompts = call_approval(
        lambda message: {"approve": True, "feedback": ""},
        previous_angle="Agents need tests.",
        previous_structure=STRUCTURE,
    )
    message = prompts[0]
    assert "--- previous proposal" in message and "+++ revised proposal" in message
    assert "-Agents need tests." in message and f"+{ANGLE}" in message
    assert "-1. The pain" not in message
