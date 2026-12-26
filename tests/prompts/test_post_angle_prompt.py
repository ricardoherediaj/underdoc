"""The HITL prompt (s3-003): voice context loaded, approval gate before any writing."""

import asyncio

import pytest
from fastmcp import Client

from src import server
from src.prompts.post_angle_prompt import parse_request, voice_context
from src.resources import voice


def get_prompt(**arguments):
    async def run():
        async with Client(server.create_mcp_server()) as client:
            return await client.get_prompt("post_angle_and_structure", arguments)

    return asyncio.run(run()).messages[0].content.text


def test_prompt_loads_the_voice_resources_into_context():
    text = get_prompt(request="How I built the Underdoc harness bucket:explainers")
    assert "## voice://skill/SKILL.md" in text
    assert "## voice://skill/references/voice-structure.md" in text
    assert "## voice://skill/references/explainer-post-structure.md" in text
    assert text.count("## voice://corpus/") == 2


def test_prompt_loads_the_chosen_corpus_examples():
    root = voice.voice_dir()
    posts = sorted((root / "corpus").glob("*.md"))[:2]
    text = get_prompt(request="An idea examples:" + ",".join(post.stem for post in posts))
    for post in posts:
        assert f"## {voice.resource_uri(root, post)}" in text
    assert text.count("## voice://corpus/") == 2


def test_prompt_gates_writing_behind_the_approval_tool():
    text = get_prompt(request="An idea")
    approval, writing = text.index("approve_angle_and_structure"), text.index("create_substack_draft")
    assert approval < writing
    assert "Never call a writing or draft tool before the approval tool returned `approved`" in text
    assert "`revise`: go back to step 2" in text
    assert "`cancelled` or `unsupported`: stop" in text


def test_prompt_asks_ricardo_before_proposing_and_writes_the_brief_after_approval():
    text = get_prompt(request="An idea")
    steps = [
        text.index(name) for name in ("`interview_author`", "`approve_angle_and_structure`", "`write_brief`", "`create_substack_draft`")
    ]
    assert steps == sorted(steps)


def test_unknown_bucket_and_missing_examples_are_rejected():
    root = voice.voice_dir()
    with pytest.raises(ValueError, match="unknown bucket"):
        voice_context(root, "poetry", [])
    with pytest.raises(ValueError, match="corpus posts not found"):
        voice_context(root, "builds", ["no-such-post"])


def test_claude_code_whitespace_split_call_renders_with_defaults():
    # Claude Code splits on whitespace, ignores quotes and drops words past the declared arguments,
    # so `/mcp__underdoc__post_angle_and_structure "I use AI agents ..."` sends only the first word.
    text = get_prompt(request='"I')
    assert 'Post idea: "I' in text
    assert "Bucket: builds" in text
    assert "## voice://skill/references/build-story-structure.md" in text
    assert "the post idea is the full text Ricardo typed after the command" in text


def test_whole_sentence_with_explicit_bucket_and_examples():
    root = voice.voice_dir()
    post = min((root / "corpus").glob("*.md"))
    request = f"I use AI agents to rank Venezuelan players bucket:explainers examples:{post.stem}"
    assert parse_request(request) == ("I use AI agents to rank Venezuelan players", "explainers", post.stem)
    text = get_prompt(request=request)
    assert "Post idea: I use AI agents to rank Venezuelan players\n" in text
    assert "Bucket: explainers" in text
    assert "## voice://skill/references/explainer-post-structure.md" in text
    assert f"## {voice.resource_uri(root, post)}" in text
    assert text.count("## voice://corpus/") == 1


def test_explicit_unknown_bucket_is_a_clear_error():
    with pytest.raises(Exception, match="unknown bucket 'poetry'"):
        get_prompt(request="An idea bucket:poetry")
