"""Incident 6 (docs/incidents.md): the writer model returned finish_reason content_filter with no text.

First seen 2026-10-24 with deepseek-v4.1-flash, again 2026-12-05 with deepseek-v4-pro. The empty answer must
stop the run with the finish reason, never render as an article. Bad code: `brown/nodes/article_writer.py`
at 6c876ae (no empty-output check). Fixed in d494073. The model switch for the 2026-12-05 recurrence is PR #22.
"""

import pytest
from langchain_core.messages import AIMessage

from brown.nodes.article_writer import ArticleWriter


class FilteringModel:
    """A provider that filtered the answer: empty text, finish_reason content_filter."""

    async def ainvoke(self, *args, **kwargs) -> AIMessage:
        return AIMessage(content="", response_metadata={"finish_reason": "content_filter"})


@pytest.mark.asyncio
async def test_incident_6_a_filtered_answer_stops_the_writer_with_its_finish_reason(
    mock_article_guideline_simple,
    mock_research_simple,
    mock_article_profiles_simple,
    mock_media_items,
    mock_article_examples_simple,
) -> None:
    writer = ArticleWriter(
        article_guideline=mock_article_guideline_simple,
        research=mock_research_simple,
        article_profiles=mock_article_profiles_simple,
        media_items=mock_media_items,
        article_examples=mock_article_examples_simple,
        model=FilteringModel(),
    )
    writer.model = FilteringModel()

    with pytest.raises(Exception, match="content_filter"):
        await writer.ainvoke()
