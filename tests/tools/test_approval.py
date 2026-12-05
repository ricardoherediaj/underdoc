"""The HITL approval step (s3-003), driven through FastMCP's in-memory client on both protocol eras.

- "legacy" negotiates the handshake era (2025-11-25 here; elicitation exists since 2025-06-18): the server pushes the elicitation mid-call with ctx.elicit.
- "2026-07-28": the tool returns an InputRequiredResult (SEP-2322) and the client retries the call
  with the answer.
"""

import asyncio

import pytest
from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult
from mcp.shared.exceptions import MCPError

from src import server
from src.tools.approval import decide

ANGLE = "Build the harness before the agent."
STRUCTURE = "1. The pain\n2. The harness\n3. What broke\n4. Takeaway"
ERAS = {"legacy": "2025-11-25", "2026-07-28": "2026-07-28"}
both_eras = pytest.mark.parametrize("mode", list(ERAS))


def call_approval(handler, mode, **arguments):
    """Call the approval tool as a client would; `handler` plays Ricardo answering the elicitation."""
    prompts = []

    async def recording_handler(message, response_type, params, context):
        prompts.append(message)
        return handler(message)

    async def run():
        kwargs = {"elicitation_handler": recording_handler} if handler else {}
        async with Client(server.create_mcp_server(), mode=mode, **kwargs) as client:
            assert client.protocol_version == ERAS[mode]
            result = await client.call_tool("approve_angle_and_structure", {"angle": ANGLE, "structure": STRUCTURE, **arguments})
            return result.structured_content

    return asyncio.run(run()), prompts


@both_eras
def test_accept_with_approval_lets_the_chain_write(mode):
    result, prompts = call_approval(lambda message: {"approve": True, "feedback": ""}, mode)
    assert result["status"] == "approved"
    assert "Write the draft" in result["next_step"]
    assert len(prompts) == 1
    assert ANGLE in prompts[0] and STRUCTURE.splitlines()[0] in prompts[0]


@both_eras
def test_rejection_with_feedback_returns_to_the_angle_step(mode):
    result, _ = call_approval(lambda message: {"approve": False, "feedback": "Lead with what broke."}, mode)
    assert result["status"] == "revise"
    assert result["feedback"] == "Lead with what broke."
    assert "angle step" in result["next_step"]


@both_eras
def test_decline_returns_to_the_angle_step(mode):
    result, _ = call_approval(lambda message: ElicitResult(action="decline"), mode)
    assert result["status"] == "revise"
    assert "angle step" in result["next_step"]


@both_eras
def test_cancel_stops_the_chain(mode):
    result, _ = call_approval(lambda message: ElicitResult(action="cancel"), mode)
    assert result["status"] == "cancelled"
    assert "write nothing" in result["next_step"]


@both_eras
def test_revision_is_shown_as_a_diff_against_the_previous_proposal(mode):
    _, prompts = call_approval(
        lambda message: {"approve": True, "feedback": ""},
        mode,
        previous_angle="Agents need tests.",
        previous_structure=STRUCTURE,
    )
    message = prompts[0]
    assert "--- previous proposal" in message and "+++ revised proposal" in message
    assert "-Agents need tests." in message and f"+{ANGLE}" in message
    assert "-1. The pain" not in message


def test_legacy_client_without_elicitation_fails_closed():
    result, prompts = call_approval(None, "legacy")
    assert result["status"] == "unsupported"
    assert "write nothing" in result["next_step"]
    assert prompts == []


def test_modern_client_without_elicitation_fails_closed():
    """The client refuses the input request, so the call errors and never returns approved."""
    with pytest.raises(MCPError, match="Elicitation not supported"):
        call_approval(None, "2026-07-28")


def test_malformed_or_missing_answers_never_approve():
    assert decide("accept", {"feedback": "no approve field"}).status == "unsupported"
    assert decide("accept", None).status == "unsupported"
    assert decide("cancel", None).status == "cancelled"
