"""The author interview: Ricardo's own words reach Brown's brief without the client LLM rewriting them.

A brief summarised by an agent loses the author's wording before Brown starts, and Brown fills the
gaps by inventing. So `interview_author` takes what his note already says, asks him only for the rest
through MCP elicitation (the answer comes from the human, not from the client LLM) and saves it word
for word in `interview.json`. `write_brief` then fills the brief template from that file: the client
LLM chooses which section uses which answer, but it never retypes one.

Both protocol eras are supported, as in approval.py.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

import mcp.types as mcp_types
from fastmcp import Context
from fastmcp.exceptions import ToolError
from fastmcp.server.elicitation import AcceptedElicitation, CancelledElicitation, get_elicitation_schema
from mcp.shared.exceptions import MCPError
from pydantic import BaseModel, Field

from ..resources import voice
from ..utils.observability import traced
from .approval import is_modern

WordsField = Literal["story", "mistake", "stance"]
FIELDS: tuple[WordsField, ...] = ("story", "mistake", "stance")
INTERVIEW_FILENAME = "interview.json"
BRIEF_FILENAME = "article_guideline.md"

DraftDir = Annotated[str, "The post's folder, for example drafts/<date>-<slug>. The interview and the brief are saved here."]


class InterviewAnswer(BaseModel):
    """The form Ricardo fills in his client, one question at a time."""

    answer: str = Field(default="", title="Answer", description="Raw is fine: typos, half sentences, any language. Leave it empty to skip.")


class Interview(BaseModel):
    """What Ricardo has said about one post, exactly as he typed it."""

    note: str = ""
    words: dict[WordsField, str] = {}

    def missing(self) -> list[WordsField]:
        return [field for field in FIELDS if field not in self.words]


class InterviewResult(BaseModel):
    """What was captured, and what the chain does next."""

    status: Literal["complete", "incomplete", "cancelled", "unsupported"]
    words: dict[WordsField, str]
    missing: list[WordsField]
    next_step: str


class BriefSection(BaseModel):
    """One section of the approved structure."""

    intent: str = Field(description="What the section does, in one line. Not finished prose.")
    words: list[WordsField] = Field(default=[], description="Which of Ricardo's answers the section is built on.")


class BriefResult(BaseModel):
    path: str
    missing: list[str] = Field(description="Author material still empty. Brown refuses to write until it is filled.")


def one_line(text: str) -> str:
    """The same words on one line, as the brief's fields need."""
    return " ".join(text.split())


def load_interview(draft_dir: Path) -> Interview | None:
    path = draft_dir / INTERVIEW_FILENAME
    return Interview.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else None


def save_interview(draft_dir: Path, interview: Interview) -> None:
    draft_dir.mkdir(parents=True, exist_ok=True)
    (draft_dir / INTERVIEW_FILENAME).write_text(interview.model_dump_json(indent=2), encoding="utf-8")


def merge_note(saved: str, note: str) -> str:
    """Keep everything he wrote when a later call brings a different note."""
    if note.strip() in saved:
        return saved
    return note if saved.strip() in note else f"{saved}\n\n{note}"


def outcome(interview: Interview, stopped: Literal["cancelled", "unsupported"] | None = None) -> InterviewResult:
    missing = interview.missing()
    if stopped == "cancelled":
        next_step = "Stop. Ricardo cancelled the interview; the answers he already gave are saved. Write nothing."
    elif stopped == "unsupported":
        next_step = (
            "Stop. The client could not ask Ricardo. Ask him to type the missing parts in the chat, then call this tool again "
            "with that text in `note` and his exact words in `quotes`. Do not answer for him."
        )
    elif missing:
        next_step = (
            f"Ricardo skipped: {', '.join(missing)}. Ask him whether he wants to answer; if so, call this tool again. "
            "The saved answers are kept. Do not answer for him."
        )
    else:
        next_step = "Propose the angle and the structure from these words, then ask for approval."
    return InterviewResult(
        status=stopped or ("incomplete" if missing else "complete"), words=interview.words, missing=missing, next_step=next_step
    )


@traced("interview_author", span_type="tool")
async def interview_author(
    draft_dir: DraftDir,
    note: Annotated[str, "Ricardo's note or idea, exactly as he typed it. Do not fix, translate or summarise it."],
    ctx: Context,
    quotes: Annotated[dict[WordsField, str], "Parts the note already covers, copied from it word for word."] = {},  # noqa: B006
    questions: Annotated[
        dict[WordsField, str],
        "One question for each part the note does not cover. Ask about a real moment in this post's topic, in plain words. "
        "story: something that happened to him; mistake: what he got wrong or changed his mind on; stance: what he would defend.",
    ] = {},  # noqa: B006
) -> InterviewResult | mcp_types.InputRequiredResult:
    """Get the story, the mistake and the stance of a post in Ricardo's own words, before any angle or draft.

    What the note already covers goes in `quotes` and is not asked. The rest is asked, at most three questions.
    Answers are saved word for word in the draft folder. Call it again to ask only for what he skipped.
    """
    directory = Path(draft_dir).expanduser()
    interview = load_interview(directory) or Interview()
    interview.note = merge_note(interview.note, note)

    for field, quote in quotes.items():
        if not quote.strip() or one_line(quote) not in one_line(note):
            raise ToolError(f"the quote for {field} is not in the note; copy Ricardo's exact words or ask him a question instead")
        interview.words.setdefault(field, quote)

    pending = interview.missing()
    unplanned = [field for field in pending if not questions.get(field, "").strip()]
    if unplanned:
        raise ToolError(f"nothing covers {', '.join(unplanned)}: quote it from the note or add a question for it")

    if ctx.input_responses is None and pending and is_modern(ctx):
        params = {
            field: mcp_types.ElicitRequestFormParams(message=questions[field], requested_schema=get_elicitation_schema(InterviewAnswer))
            for field in pending
        }
        return mcp_types.InputRequiredResult(
            input_requests={field: mcp_types.ElicitRequest(params=param) for field, param in params.items()}
        )

    stopped: Literal["cancelled", "unsupported"] | None = None
    for field in pending:
        if ctx.input_responses is not None:
            reply = ctx.input_responses.get(field)
            if not isinstance(reply, mcp_types.ElicitResult):
                stopped = "unsupported"
                continue
            action, answer = reply.action, str((reply.content or {}).get("answer") or "")
        else:
            try:
                reply = await ctx.elicit(questions[field], response_type=InterviewAnswer)
            except MCPError, ToolError:
                stopped = "unsupported"
                break
            action = "cancel" if isinstance(reply, CancelledElicitation) else "accept"
            answer = reply.data.answer if isinstance(reply, AcceptedElicitation) else ""
        if action == "accept" and answer.strip():
            interview.words[field] = answer
            save_interview(directory, interview)  # after each answer, so a dropped connection loses none
        elif action == "cancel":
            stopped = "cancelled"
            if ctx.input_responses is None:
                break
    save_interview(directory, interview)
    return outcome(interview, stopped)


def fill_field(brief: str, name: str, value: str) -> str:
    """Fill one `- **Name:** ...` line of the template. An empty value leaves the template's prompt in place."""
    if not value.strip():
        return brief
    filled, count = re.subn(rf"^- \*\*{re.escape(name)}:\*\*.*$", lambda _: f"- **{name}:** {one_line(value)}", brief, flags=re.MULTILINE)
    if count != 1:
        raise ToolError(f"the brief template has {count} '{name}' lines, expected 1")
    return filled


def fill_list(brief: str, heading: str, lines: list[str]) -> str:
    """Replace the empty list item that ends one section of the template."""
    filled, count = re.subn(
        rf"(^## {re.escape(heading)}\n(?:(?!## ).*\n)*?)(?:1\.|-)[ \t]*$",
        lambda match: match[1] + "\n".join(lines),
        brief,
        flags=re.MULTILINE,
    )
    if count != 1:
        raise ToolError(f"the brief template has no empty list under '{heading}'")
    return filled


def section_line(number: int, section: BriefSection) -> str:
    words = f" (my words: {', '.join(field.capitalize() for field in section.words)})" if section.words else ""
    return f"{number}. {one_line(section.intent)}{words}"


@traced("write_brief", span_type="tool")
def write_brief(
    draft_dir: DraftDir,
    title: Annotated[str, "Working title."],
    bucket: Annotated[Literal["builds", "explainers", "bridge", "field-notes"], "The post type."],
    audience: Annotated[str, "Who the post is for."],
    angle: Annotated[str, "The approved angle."],
    sections: Annotated[list[BriefSection], "The approved structure, 3 to 6 sections, in order."],
    number: Annotated[
        str, "A measurement with its unit and source, from his note, the repo or the research. Empty if there is none; never guess."
    ] = "",
    sources: Annotated[list[str], "URLs, repos or files the research must read."] = [],  # noqa: B006
) -> BriefResult:
    """Write Brown's brief (article_guideline.md) from the saved interview, after the structure is approved.

    Ricardo's answers are copied from the interview, so they are not parameters. An existing brief is never overwritten.
    """
    directory = Path(draft_dir).expanduser()
    interview = load_interview(directory)
    if interview is None:
        raise ToolError(f"no interview in {directory}; call interview_author first")
    path = directory / BRIEF_FILENAME
    if path.exists():
        raise ToolError(f"{path} already exists; Ricardo may have edited it, so change it by hand or use another folder")

    template = (voice.voice_dir() / "pipeline" / BRIEF_FILENAME).read_text(encoding="utf-8")
    brief = re.sub(r"\n?<!--.*?-->\n", "", template, flags=re.DOTALL)
    fields = {"Working title": title, "Bucket": bucket, "Audience": audience, "Angle": angle, "Number": number}
    fields |= {field.capitalize(): interview.words.get(field, "") for field in FIELDS}
    for name, value in fields.items():
        brief = fill_field(brief, name, value)
    brief = fill_list(brief, "Section intents", [section_line(i, section) for i, section in enumerate(sections, 1)])
    brief = fill_list(brief, "Experience notes", [f"- My note, word for word: {one_line(interview.note)}"])
    brief = fill_list(brief, "Sources", [f"- {source}" for source in sources] or ["- None"])
    path.write_text(brief, encoding="utf-8")
    return BriefResult(path=str(path.resolve()), missing=[*interview.missing(), *([] if number.strip() else ["number"])])
