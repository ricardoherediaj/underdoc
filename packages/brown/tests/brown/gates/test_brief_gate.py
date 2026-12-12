"""Tests for the brief gate: no draft starts without the author's own material."""

from pathlib import Path

import pytest

from brown.entities.exceptions import InputNotFoundException
from brown.gates import REQUIRED_FIELDS, BriefIncompleteException, missing_brief_fields, require_complete_brief

TEMPLATE = Path(__file__).resolve().parents[5] / "voice" / "pipeline" / "article_guideline.md"

FILLED = {
    "story": "The CI runner image changed under me and every job went red overnight.",
    "number": "Editing the first Brown draft took about 1 h.",
    "mistake": "I thought more output checks would fix the drafts; better input did.",
    "stance": "A draft pipeline should refuse to start without the author's own material.",
}


def brief(**overrides: str | None) -> str:
    values = {**FILLED, **overrides}
    lines = [f"- **{field.capitalize()}:** {value}" for field, value in values.items() if value is not None]
    return "# Article Guideline\n\n- **Working title:** Test\n\n## Author material\n\n" + "\n".join(lines) + "\n"


def test_complete_brief_passes(tmp_path: Path) -> None:
    path = tmp_path / "article_guideline.md"
    path.write_text(brief(), encoding="utf-8")

    assert missing_brief_fields(brief()) == []
    require_complete_brief(path)


@pytest.mark.parametrize("field", REQUIRED_FIELDS)
def test_each_absent_field_refuses_and_is_named(tmp_path: Path, field: str) -> None:
    path = tmp_path / "article_guideline.md"
    path.write_text(brief(**{field: None}), encoding="utf-8")

    with pytest.raises(BriefIncompleteException) as error:
        require_complete_brief(path)

    assert error.value.missing == [field]
    assert field in str(error.value)


@pytest.mark.parametrize("placeholder", ["", "<a measurement you took, with its unit>", "TODO", "tbd"])
def test_placeholder_text_counts_as_missing(placeholder: str) -> None:
    assert missing_brief_fields(brief(number=placeholder)) == ["number"]


def test_fields_inside_html_comments_do_not_count() -> None:
    text = "<!-- - **Story:** an example story -->\n" + brief(story=None)

    assert missing_brief_fields(text) == ["story"]


def test_missing_brief_file_refuses(tmp_path: Path) -> None:
    with pytest.raises(InputNotFoundException):
        require_complete_brief(tmp_path / "article_guideline.md")


@pytest.mark.skipif(not TEMPLATE.is_file(), reason="voice/ template not in this checkout")
def test_unfilled_template_lacks_all_four() -> None:
    assert missing_brief_fields(TEMPLATE.read_text(encoding="utf-8")) == list(REQUIRED_FIELDS)


@pytest.mark.asyncio
async def test_generate_article_tool_refuses_before_any_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from brown.mcp import server

    def must_not_run(*args: object, **kwargs: object) -> None:
        raise AssertionError("the workflow started on an incomplete brief")

    monkeypatch.setattr(server, "build_short_term_memory", must_not_run)
    monkeypatch.setattr(server, "build_generate_article_workflow", must_not_run)
    (tmp_path / server.app_config.context.article_guideline_uri).write_text(brief(stance="<the claim>"), encoding="utf-8")

    with pytest.raises(BriefIncompleteException, match="stance"):
        await server.generate_article(tmp_path, ctx=None)
