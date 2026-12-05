"""The HITL prompt (s3-003): voice context loaded, approval gate before any writing."""

import asyncio

import pytest
from fastmcp import Client

from src import server
from src.prompts.post_angle_prompt import voice_context
from src.resources import voice


def get_prompt(**arguments):
    async def run():
        async with Client(server.create_mcp_server()) as client:
            return await client.get_prompt("post_angle_and_structure", arguments)

    return asyncio.run(run()).messages[0].content.text


def test_prompt_loads_the_voice_resources_into_context():
    text = get_prompt(idea="How I built the Underdoc harness", bucket="explainers")
    assert "## voice://skill/SKILL.md" in text
    assert "## voice://skill/references/voice-structure.md" in text
    assert "## voice://skill/references/explainer-post-structure.md" in text
    assert text.count("## voice://corpus/") == 2


def test_prompt_loads_the_chosen_corpus_examples():
    root = voice.voice_dir()
    posts = sorted((root / "corpus").glob("*.md"))[:2]
    text = get_prompt(idea="An idea", examples=", ".join(post.stem for post in posts))
    for post in posts:
        assert f"## {voice.resource_uri(root, post)}" in text
    assert text.count("## voice://corpus/") == 2


def test_prompt_gates_writing_behind_the_approval_tool():
    text = get_prompt(idea="An idea")
    approval, writing = text.index("approve_angle_and_structure"), text.index("create_substack_draft")
    assert approval < writing
    assert "Never call a writing or draft tool before the approval tool returned `approved`" in text
    assert "`revise`: go back to step 1" in text
    assert "`cancelled` or `unsupported`: stop" in text


def test_unknown_bucket_and_missing_examples_are_rejected():
    root = voice.voice_dir()
    with pytest.raises(ValueError, match="unknown bucket"):
        voice_context(root, "poetry", [])
    with pytest.raises(ValueError, match="corpus posts not found"):
        voice_context(root, "builds", ["no-such-post"])
