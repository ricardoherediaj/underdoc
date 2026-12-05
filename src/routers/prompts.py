"""MCP prompts registration."""

from fastmcp import FastMCP

from ..prompts.post_angle_prompt import post_angle_and_structure_prompt as _post_angle_and_structure_prompt


def register_mcp_prompts(mcp: FastMCP) -> None:
    """Register all MCP prompts with the server instance."""

    @mcp.prompt(name="post_angle_and_structure", tags={"hitl", "voice"})
    def post_angle_and_structure(idea: str, bucket: str = "builds", examples: str = "") -> str:
        """Turn an approved post idea into an angle and structure, approved by Ricardo before any writing.

        Loads the voice rules, the bucket's structure reference and corpus examples into context.
        `bucket` is builds, explainers, bridge or field-notes; `examples` is a comma-separated list
        of corpus post names (see voice://corpus), defaulting to the two most recent posts.
        """
        return _post_angle_and_structure_prompt(idea, bucket, examples)
