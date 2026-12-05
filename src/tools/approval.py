"""The HITL approval step (s3-003): Ricardo approves the angle and structure before any writing.

The server enforces the approval through MCP elicitation (spec 2025-06-18): the question goes to the
human in the client, not to the client LLM, so the LLM cannot approve its own proposal. Accepting
with approval continues; rejecting (with or without feedback) sends the chain back to the angle step;
a client without elicitation fails closed. See the 2026-11-02 decision in feature_list.json (s3-003).
"""

from __future__ import annotations

import difflib
from typing import Literal

from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.elicitation import AcceptedElicitation, CancelledElicitation, DeclinedElicitation
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel, Field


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


async def approve_angle_and_structure(
    angle: str,
    structure: str,
    ctx: Context,
    previous_angle: str | None = None,
    previous_structure: str | None = None,
) -> ApprovalResult:
    """Ask Ricardo to approve the post's angle and structure (as a diff when revising) before any writing.

    Only an `approved` status allows writing. `revise` returns to the angle step with his feedback.
    `cancelled` and `unsupported` stop the chain: nothing is written.
    """
    message = approval_message(angle, structure, previous_angle, previous_structure)
    try:
        answer = await ctx.elicit(message, response_type=ApprovalAnswer)
    except (MCPError, ToolError) as error:
        return ApprovalResult(
            status="unsupported",
            next_step=f"Stop. The client could not ask Ricardo for approval ({error}); write nothing.",
        )

    if isinstance(answer, AcceptedElicitation):
        if answer.data.approve:
            return ApprovalResult(
                status="approved",
                feedback=answer.data.feedback,
                next_step="Write the draft with the approved angle and structure.",
            )
        return ApprovalResult(
            status="revise",
            feedback=answer.data.feedback,
            next_step="Go back to the angle step, apply the feedback and ask for approval again with the diff.",
        )
    if isinstance(answer, DeclinedElicitation):
        return ApprovalResult(
            status="revise",
            next_step="Go back to the angle step, propose a different angle and ask for approval again with the diff.",
        )
    assert isinstance(answer, CancelledElicitation)
    return ApprovalResult(status="cancelled", next_step="Stop. Ricardo cancelled the approval; write nothing.")
