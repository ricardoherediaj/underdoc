"""MCP tools registration."""

from fastmcp import FastMCP

from ..tools.approval import approve_angle_and_structure
from ..tools.interview import interview_author, write_brief
from ..tools.substack_draft import create_substack_draft


def register_mcp_tools(mcp: FastMCP) -> None:
    """Register all MCP tools with the server instance."""
    mcp.tool(create_substack_draft)
    mcp.tool(interview_author)
    mcp.tool(approve_angle_and_structure)
    mcp.tool(write_brief)
