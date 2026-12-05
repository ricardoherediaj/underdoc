"""MCP prompts registration."""

from fastmcp import FastMCP

from ..prompts.post_angle_prompt import post_angle_and_structure_prompt as _post_angle_and_structure_prompt


def register_mcp_prompts(mcp: FastMCP) -> None:
    """Register all MCP prompts with the server instance."""

    @mcp.prompt(name="post_angle_and_structure", tags={"hitl", "voice"})
    def post_angle_and_structure(request: str) -> str:
        """Turn an approved post idea into an angle and structure, approved by Ricardo before any writing.

        `request` is the post idea as free text, with optional `bucket:<slug>` (builds, explainers,
        bridge or field-notes; default builds) and `examples:<a,b>` (corpus post names, see
        voice://corpus; default the two most recent posts) words. Loads the voice rules, the
        bucket's structure reference and corpus examples into context.
        """
        return _post_angle_and_structure_prompt(request)
