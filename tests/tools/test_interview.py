"""The author interview: Ricardo's own words reach the brief without the client LLM rewriting them.

Driven through FastMCP's in-memory client on both protocol eras, like the approval tests.
"""

import asyncio
import json
import os
import subprocess
import sys

import pytest
from fastmcp import Client
from fastmcp.client.elicitation import ElicitResult
from fastmcp.exceptions import ToolError

from evals.judges import BROWN_DIR
from src import server

both_eras = pytest.mark.parametrize("mode", ["legacy", "2026-07-28"])

NOTE = "write about building underdoc. i dont want to be eternally building the thing that builds the thing"
STORY = "i was taking a shower, man,\nand then... here comes the but"
MISTAKE = "rules over rules over rules  (cause yeah, i thought it helped)"
STANCE = "think of evals first"
QUESTIONS = {"story": "What happened?", "mistake": "What went wrong?", "stance": "What would you tell a friend?"}
ANSWERS = {"What happened?": STORY, "What went wrong?": MISTAKE, "What would you tell a friend?": STANCE}


def call(tool, arguments, *, mode="legacy", handler=None):
    """Call a tool as a client would. `handler` plays Ricardo: it maps a question to his answer."""
    asked = []

    async def elicitation_handler(message, response_type, params, context):
        asked.append(message)
        reply = handler(message)
        return reply if isinstance(reply, ElicitResult) else {"answer": reply}

    async def run():
        kwargs = {"elicitation_handler": elicitation_handler} if handler else {}
        async with Client(server.create_mcp_server(), mode=mode, **kwargs) as client:
            return (await client.call_tool(tool, arguments)).structured_content

    return asyncio.run(run()), asked


def interview(tmp_path, *, mode="legacy", handler=ANSWERS.get, **arguments):
    defaults = {"draft_dir": str(tmp_path), "note": NOTE, "questions": QUESTIONS}
    return call("interview_author", defaults | arguments, mode=mode, handler=handler)


def write_brief(tmp_path, **arguments):
    defaults = {
        "draft_dir": str(tmp_path),
        "title": "Building the thing that builds the thing",
        "bucket": "builds",
        "audience": "engineers who write",
        "angle": "Evals before rules.",
        "sections": [
            {"intent": "Open with the shower thought.", "words": ["story"]},
            {"intent": "Where it went wrong.", "words": ["mistake", "stance"]},
        ],
        "number": "1 of 5 sections survived my edit",
        "sources": ["research.md"],
    }
    call("write_brief", defaults | arguments)
    return (tmp_path / "article_guideline.md").read_text(encoding="utf-8")


def missing_for_brown(brief):
    """Ask Brown's own gate, in a separate process because importing Brown reads its config from its folder."""
    code = "import json, sys; from brown.gates.brief import missing_brief_fields as m; print(json.dumps(m(sys.stdin.read())))"
    env = os.environ | {"CONFIG_FILE": "configs/underdoc-gemini.yaml", "OPIK_ENABLED": "false"}
    done = subprocess.run(  # noqa: PLW1510 - the assert below shows Brown's error
        [sys.executable, "-W", "ignore", "-c", code], input=brief, cwd=BROWN_DIR, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


@both_eras
def test_answers_are_kept_word_for_word(tmp_path, mode):
    result, asked = interview(tmp_path, mode=mode)
    assert result["status"] == "complete"
    assert result["words"] == {"story": STORY, "mistake": MISTAKE, "stance": STANCE}
    assert len(asked) == 3


@both_eras
def test_only_what_the_note_does_not_cover_is_asked(tmp_path, mode):
    quote = "i dont want to be eternally building the thing that builds the thing"
    questions = {"story": "What happened?", "mistake": "What went wrong?"}
    result, asked = interview(tmp_path, mode=mode, quotes={"stance": quote}, questions=questions)
    assert result["status"] == "complete"
    assert result["words"]["stance"] == quote
    assert len(asked) == 2


def test_a_note_that_covers_everything_asks_nothing(tmp_path):
    note = f"{STORY}. {MISTAKE}. {STANCE}"
    quotes = {"story": STORY, "mistake": MISTAKE, "stance": STANCE}
    result, asked = interview(tmp_path, note=note, quotes=quotes, questions={}, handler=None)
    assert result["status"] == "complete"
    assert asked == []


def test_a_quote_that_is_not_in_the_note_is_refused(tmp_path):
    with pytest.raises(ToolError, match="stance"):
        interview(tmp_path, quotes={"stance": "Evaluation-first development is paramount."})
    assert list(tmp_path.iterdir()) == []


def test_a_field_with_no_quote_and_no_question_is_refused(tmp_path):
    with pytest.raises(ToolError, match="mistake"):
        interview(tmp_path, questions={"story": "What happened?", "stance": "What would you tell a friend?"})


@both_eras
def test_a_skipped_question_is_reported_and_asked_again_without_losing_the_rest(tmp_path, mode):
    first, _ = interview(tmp_path, mode=mode, handler=(ANSWERS | {"What went wrong?": "  "}).get)
    assert first["status"] == "incomplete"
    assert first["missing"] == ["mistake"]

    second, asked = interview(tmp_path, mode=mode, handler=lambda message: MISTAKE)
    assert second["status"] == "complete"
    assert second["words"] == {"story": STORY, "mistake": MISTAKE, "stance": STANCE}
    assert len(asked) == 1


@both_eras
def test_declining_one_question_skips_only_that_one(tmp_path, mode):
    declined = ANSWERS | {"What happened?": ElicitResult(action="decline")}
    result, _ = interview(tmp_path, mode=mode, handler=declined.get)
    assert result["status"] == "incomplete"
    assert result["missing"] == ["story"]
    assert result["words"] == {"mistake": MISTAKE, "stance": STANCE}


@both_eras
def test_cancelling_stops_the_chain_but_keeps_the_answers_already_given(tmp_path, mode):
    cancelled = ANSWERS | {"What went wrong?": ElicitResult(action="cancel")}
    result, _ = interview(tmp_path, mode=mode, handler=cancelled.get)
    assert result["status"] == "cancelled"
    assert result["words"]["story"] == STORY
    resumed, asked = interview(tmp_path, mode=mode)
    assert resumed["status"] == "complete"
    assert "What happened?" not in asked


def test_a_client_that_cannot_ask_invents_nothing(tmp_path):
    result, _ = interview(tmp_path, handler=None)
    assert result["status"] == "unsupported"
    assert result["words"] == {}


def test_brief_carries_the_answers_and_passes_browns_gate(tmp_path):
    interview(tmp_path)
    brief = write_brief(tmp_path)
    assert "- **Story:** i was taking a shower, man, and then... here comes the but\n" in brief
    assert "- **Mistake:** rules over rules over rules (cause yeah, i thought it helped)\n" in brief
    assert "- **Stance:** think of evals first\n" in brief
    assert NOTE in brief
    assert "1. Open with the shower thought. (my words: Story)\n2. Where it went wrong. (my words: Mistake, Stance)\n" in brief
    assert "- research.md" in brief
    assert missing_for_brown(brief) == []


def test_brief_keeps_the_rule_against_invented_facts(tmp_path):
    interview(tmp_path)
    assert "Do not invent an illustrative scenario" in write_brief(tmp_path)


def test_a_skipped_answer_or_number_stays_missing_so_brown_refuses_to_write(tmp_path):
    interview(tmp_path, handler=(ANSWERS | {"What went wrong?": ""}).get)
    assert missing_for_brown(write_brief(tmp_path, number="")) == ["number", "mistake"]


def test_brief_without_an_interview_is_refused(tmp_path):
    with pytest.raises(ToolError, match="interview_author"):
        write_brief(tmp_path)


def test_an_existing_brief_is_never_overwritten(tmp_path):
    interview(tmp_path)
    (tmp_path / "article_guideline.md").write_text("edited by hand")
    with pytest.raises(ToolError, match="already exists"):
        write_brief(tmp_path)
    assert (tmp_path / "article_guideline.md").read_text() == "edited by hand"
