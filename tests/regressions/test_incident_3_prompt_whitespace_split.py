"""Incident 3 (docs/incidents.md): the post prompt failed with "unknown bucket 'use'" in Claude Code.

Claude Code splits the text after a prompt command on whitespace, ignores quotes, maps the words to the
declared arguments in order and drops the rest. Bad code: `src/routers/prompts.py` at 95ca799
(`idea, bucket, examples` arguments). Fixed in #17 (bae9376).
"""

import asyncio

import pytest
from fastmcp import Client

from src import server

PROMPT = "post_angle_and_structure"


def claude_code_get_prompt(typed: str) -> str:
    """Call the prompt the way Claude Code 2.1.337 does with `/mcp__underdoc__post_angle_and_structure <typed>`."""

    async def run():
        async with Client(server.create_mcp_server()) as client:
            prompt = next(p for p in await client.list_prompts() if p.name == PROMPT)
            names = [argument.name for argument in prompt.arguments or []]
            arguments = dict(zip(names, typed.split()))
            return await client.get_prompt(PROMPT, arguments)

    return asyncio.run(run()).messages[0].content.text


@pytest.mark.parametrize(
    ("typed", "bucket"),
    [
        ('"I use AI agents to pull data from WhoScored and FotMob"', "builds"),
        ("bucket:explainers How retrieval works", "explainers"),
    ],
    ids=["quoted-sentence", "leading-bucket"],
)
def test_incident_3_a_sentence_typed_in_claude_code_renders_the_prompt(typed, bucket):
    text = claude_code_get_prompt(typed)

    assert f"Bucket: {bucket}" in text
