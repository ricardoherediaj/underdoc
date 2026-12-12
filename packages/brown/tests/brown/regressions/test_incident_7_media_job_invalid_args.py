"""Incident 7 (docs/incidents.md): one placeholder media call killed the whole article.

The media orchestrator emitted a mermaid call with only "No diagram needed"; the tool's ValidationError failed
`generate_media_items` and the retry policy repeated it three times. Bad code:
`brown/workflows/generate_article.py` at d494073. Fixed in 1b49456.
"""

import pytest
from langchain_core.tools import StructuredTool
from langgraph.func import entrypoint
from pydantic import BaseModel

from brown.entities.media_items import MermaidDiagram
from brown.workflows import generate_article


class DiagramArgs(BaseModel):
    description_of_the_diagram: str


async def draw(description_of_the_diagram: str) -> MermaidDiagram:
    """Draw a diagram."""
    return MermaidDiagram(location="", content=description_of_the_diagram, caption="")


class FakeToolkit:
    def __init__(self) -> None:
        self.tool = StructuredTool.from_function(coroutine=draw, name="mermaid_diagram_generator_tool", args_schema=DiagramArgs)

    def get_tool_by_name(self, name: str):
        return self.tool if name == self.tool.name else None


class FakeOrchestrator:
    """Plans one valid diagram and one placeholder call, as seen live."""

    def __init__(self, *, toolkit, **kwargs) -> None:
        self.toolkit = toolkit

    async def ainvoke(self):
        return [
            {"name": "mermaid_diagram_generator_tool", "args": {"description_of_the_diagram": "pipeline"}},
            {"name": "mermaid_diagram_generator_tool", "args": {"description": "No diagram needed", "diagram_title": "placeholder"}},
        ]


@pytest.mark.asyncio
async def test_incident_7_a_placeholder_media_call_is_skipped_not_fatal(monkeypatch, mock_article_guideline_simple, mock_research_simple):
    monkeypatch.setattr(generate_article, "build_model", lambda config, node: (None, FakeToolkit()))
    monkeypatch.setattr(generate_article, "MediaGeneratorOrchestrator", FakeOrchestrator)

    @entrypoint()
    async def run(_: str):
        return await generate_article.generate_media_items(mock_article_guideline_simple, mock_research_simple)

    media_items = await run.ainvoke("go")

    assert [item.content for item in media_items.media_items] == ["pipeline"]
