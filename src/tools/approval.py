"""The HITL approval step (s3-003): Ricardo approves the angle and structure before any writing.

The server enforces the approval through MCP elicitation: the question goes to the human in the
client, not to the client LLM, so the LLM cannot approve its own proposal. Accepting with approval
continues; rejecting (with or without feedback) sends the chain back to the angle step; a client
without elicitation fails closed. See the 2026-11-02 decision in feature_list.json (s3-003).

Both protocol eras are supported:
- Handshake era (2025-06-18 and 2025-11-25): the server pushes the elicitation mid-call with `ctx.elicit`.
- 2026-07-28: there is no server-initiated request, so the tool returns an `InputRequiredResult`
  (SEP-2322) asking for the elicitation, and the client calls the tool again with the answer in
  `ctx.input_responses`.
"""

from __future__ import annotations

import difflib
from typing import Literal

import mcp.types as mcp_types
from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.elicitation import AcceptedElicitation, CancelledElicitation, get_elicitation_schema
from mcp.shared.exceptions import MCPError
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
from pydantic import BaseModel, Field, ValidationError

from ..utils.observability import traced

APPROVAL_REQUEST = "approval"


class ApprovalAnswer(BaseModel):
    """The form Ricardo fills in his client."""

    approve: bool = Field(title="Approve", description="Approve this angle and structure and start writing.")
    feedback: str = Field(default="", title="Feedback", description="What to change, if you do not approve.")


class ApprovalResult(BaseModel):
    """Ricardo's decision, and what the chain does next."""

    status: Literal["approved", "revise", "cancelled", "unsupported"]
    feedback: str = ""
    next_step: str


def proposal_text(angle: str, structure: str) -> str:
    return f"Angle:\n{angle.strip()}\n\nStructure:\n{structure.strip()}\n"


def approval_message(angle: str, structure: str, previous_angle: str | None, previous_structure: str | None) -> str:
    """The proposal as plain text, or as a unified diff against the previous proposal when revising."""
    proposal = proposal_text(angle, structure)
    if previous_angle is None and previous_structure is None:
        return f"Approve this angle and structure before writing?\n\n{proposal}"
    previous = proposal_text(previous_angle or "", previous_structure or "")
    diff = "".join(
        difflib.unified_diff(
            previous.splitlines(keepends=True),
            proposal.splitlines(keepends=True),
            fromfile="previous proposal",
            tofile="revised proposal",
        )
    )
    return f"Approve the revised angle and structure before writing?\n\n{diff or 'No changes.\n'}"


def decide(action: str, content: dict | None) -> ApprovalResult:
    """Map Ricardo's elicitation answer to the chain's next step. Only an explicit approval writes."""
    if action == "accept":
        try:
            answer = ApprovalAnswer.model_validate(content or {})
        except ValidationError as error:
            return unsupported(f"the approval answer was malformed: {error}")
        if answer.approve:
            return ApprovalResult(
                status="approved",
                feedback=answer.feedback,
                next_step="Write the draft with the approved angle and structure.",
            )
        return ApprovalResult(
            status="revise",
            feedback=answer.feedback,
            next_step="Go back to the angle step, apply the feedback and ask for approval again with the diff.",
        )
    if action == "decline":
        return ApprovalResult(
            status="revise",
            next_step="Go back to the angle step, propose a different angle and ask for approval again with the diff.",
        )
    return ApprovalResult(status="cancelled", next_step="Stop. Ricardo cancelled the approval; write nothing.")


def unsupported(reason: str) -> ApprovalResult:
    return ApprovalResult(
        status="unsupported",
        next_step=f"Stop. The client could not ask Ricardo for approval ({reason}); write nothing.",
    )


def is_modern(ctx: Context) -> bool:
    """True on a 2026-07-28 connection, where the server cannot push an elicitation."""
    request = ctx.request_context
    return request is not None and request.protocol_version in MODERN_PROTOCOL_VERSIONS


@traced("approve_angle_and_structure", span_type="tool")
async def approve_angle_and_structure(
    angle: str,
    structure: str,
    ctx: Context,
    previous_angle: str | None = None,
    previous_structure: str | None = None,
) -> ApprovalResult | mcp_types.InputRequiredResult:
    """Ask Ricardo to approve the post's angle and structure (as a diff when revising) before any writing.

    Only an `approved` status allows writing. `revise` returns to the angle step with his feedback.
    `cancelled` and `unsupported` stop the chain: nothing is written.
    """
    message = approval_message(angle, structure, previous_angle, previous_structure)

    responses = ctx.input_responses
    if responses is not None:
        answer = responses.get(APPROVAL_REQUEST)
        if not isinstance(answer, mcp_types.ElicitResult):
            return unsupported("the client did not return an approval answer")
        return decide(answer.action, answer.content)

    if is_modern(ctx):
        request = mcp_types.ElicitRequest(
            params=mcp_types.ElicitRequestFormParams(message=message, requested_schema=get_elicitation_schema(ApprovalAnswer))
        )
        return mcp_types.InputRequiredResult(input_requests={APPROVAL_REQUEST: request})

    try:
        answer = await ctx.elicit(message, response_type=ApprovalAnswer)
    except (MCPError, ToolError) as error:
        return unsupported(str(error))
    if isinstance(answer, AcceptedElicitation):
        return decide("accept", answer.data.model_dump())
    if isinstance(answer, CancelledElicitation):
        return decide("cancel", None)
    return decide("decline", None)
