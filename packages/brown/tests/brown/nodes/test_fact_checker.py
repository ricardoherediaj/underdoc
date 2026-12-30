"""Tests for brown.nodes.fact_checker module."""

from typing import Any

import pytest

from brown.entities.articles import Article
from brown.entities.exceptions import InvalidOutputTypeException
from brown.entities.guidelines import ArticleGuideline
from brown.entities.profiles import CharacterProfile
from brown.entities.research import Research
from brown.models import FakeModel
from brown.nodes.fact_checker import (
    FactChecker,
    FactCheckOutput,
    SentenceCheck,
    UnsupportedClaim,
    keep_real_claims,
    split_sentences,
)


class RecordingModel:
    """Captures the schema and prompt the node sends and returns a fixed output."""

    def __init__(self, output: Any) -> None:
        self.output = output
        self.schema: type[Any] | None = None
        self.prompt = ""

    def with_structured_output(self, schema: type[Any]) -> "RecordingModel":
        self.schema = schema
        return self

    async def ainvoke(self, inputs: list[dict[str, Any]], *args: Any, **kwargs: Any) -> Any:
        self.prompt = "".join(part["text"] for message in inputs for part in message["content"] if part.get("type") == "text")
        return self.output


def build_checker(
    model: Any,
    *,
    article: str,
    brief: str = "Brief content.",
    research: str = "Research content.",
    profile: str = "Author profile content.",
) -> FactChecker:
    return FactChecker(
        article=Article(content=article),
        article_guideline=ArticleGuideline(content=brief),
        research=Research(content=research),
        character_profile=CharacterProfile(name="author", content=profile),
        model=model,
    )


@pytest.mark.asyncio
async def test_supported_claims_return_no_findings() -> None:
    spy = RecordingModel(
        FactCheckOutput(
            checks=[
                SentenceCheck(
                    number=1,
                    evidence="DuckDB reads parquet files natively.",
                    unsupported_part="",
                    reason="",
                )
            ]
        )
    )
    checker = build_checker(
        spy,
        article="# Title\n\nDuckDB reads parquet files natively.\n",
        research="DuckDB reads parquet files natively.",
    )

    claims = await checker.ainvoke()

    assert claims == []
    assert spy.schema is FactCheckOutput


@pytest.mark.asyncio
async def test_invented_claim_is_returned_with_its_reason() -> None:
    spy = RecordingModel(
        FactCheckOutput(
            checks=[
                SentenceCheck(
                    number=1,
                    evidence="DuckDB reads parquet files natively.",
                    unsupported_part="",
                    reason="",
                ),
                SentenceCheck(
                    number=2,
                    evidence="",
                    unsupported_part="I benchmarked it for weeks",
                    reason="The sources do not mention a benchmark.",
                ),
            ]
        )
    )
    checker = build_checker(
        spy,
        article="# Title\n\nDuckDB reads parquet files natively. I benchmarked it for weeks and it never failed.\n",
        research="DuckDB reads parquet files natively.",
    )

    claims = await checker.ainvoke()

    assert claims == [
        UnsupportedClaim(
            quote="I benchmarked it for weeks",
            reason="The sources do not mention a benchmark.",
        )
    ]


@pytest.mark.asyncio
async def test_distorted_claim_is_returned_when_its_quote_is_in_the_article() -> None:
    spy = RecordingModel(
        FactCheckOutput(
            checks=[
                SentenceCheck(
                    number=1,
                    evidence="Some teams use DuckDB for analytics.",
                    unsupported_part="",
                    reason="",
                ),
                SentenceCheck(
                    number=2,
                    evidence="DuckDB reads parquet files natively.",
                    unsupported_part="Every single time",
                    reason="The research does not say this happens every time.",
                ),
            ]
        )
    )
    checker = build_checker(
        spy,
        article="# Title\n\nSome teams use DuckDB for analytics. Every single time, DuckDB reads parquet files natively.\n",
        brief="Some teams use DuckDB for analytics.",
        research="DuckDB reads parquet files natively.",
    )

    claims = await checker.ainvoke()

    assert claims == [
        UnsupportedClaim(
            quote="Every single time",
            reason="The research does not say this happens every time.",
        )
    ]


@pytest.mark.asyncio
async def test_author_words_from_the_brief_are_not_flagged() -> None:
    spy = RecordingModel(
        FactCheckOutput(
            checks=[
                SentenceCheck(
                    number=1,
                    evidence="Some teams use DuckDB for analytics.",
                    unsupported_part="Some teams use DuckDB for analytics",
                    reason="Flagged by mistake.",
                )
            ]
        )
    )
    checker = build_checker(
        spy,
        article="# Title\n\nSome teams use DuckDB for analytics.\n",
        brief="Some teams use DuckDB for analytics.",
    )

    assert await checker.ainvoke() == []


@pytest.mark.asyncio
async def test_prompt_includes_sources_and_numbered_sentences() -> None:
    spy = RecordingModel(FactCheckOutput(checks=[]))
    checker = build_checker(
        spy,
        article="# Heading\n\nFirst sentence here. Second sentence here.\n",
        brief="The brief text.",
        research="The research text.",
        profile="The author profile text.",
    )

    await checker.ainvoke()

    assert "The brief text." in spy.prompt
    assert "The research text." in spy.prompt
    assert "The author profile text." in spy.prompt
    assert "1. First sentence here." in spy.prompt
    assert "2. Second sentence here." in spy.prompt
    assert "# Heading" not in spy.prompt


@pytest.mark.asyncio
async def test_empty_fake_model_uses_the_default_no_findings_response() -> None:
    checker = build_checker(
        FakeModel(responses=[]),
        article="# Title\n\nDuckDB reads parquet files natively.\n",
    )

    assert await checker.ainvoke() == []


@pytest.mark.asyncio
async def test_fake_model_parses_structured_json_output() -> None:
    model = FakeModel(
        responses=[
            FactCheckOutput(
                checks=[
                    SentenceCheck(
                        number=1,
                        evidence="",
                        unsupported_part="DuckDB reads parquet files",
                        reason="The sources do not mention DuckDB.",
                    )
                ]
            ).model_dump_json()
        ]
    )
    checker = build_checker(
        model,
        article="# Title\n\nDuckDB reads parquet files natively.\n",
    )

    claims = await checker.ainvoke()

    assert claims == [
        UnsupportedClaim(
            quote="DuckDB reads parquet files",
            reason="The sources do not mention DuckDB.",
        )
    ]


@pytest.mark.asyncio
async def test_invalid_output_type_raises() -> None:
    spy = RecordingModel(object())
    checker = build_checker(spy, article="# Title\n\nA sentence.\n")

    with pytest.raises(InvalidOutputTypeException) as exc_info:
        await checker.ainvoke()

    assert exc_info.value.expected_type is FactCheckOutput
    assert exc_info.value.output_type is object


def test_keep_real_claims_drops_empty_repeats_hallucinations_and_brief_words() -> None:
    claims = [
        UnsupportedClaim(quote="never fails", reason="kept"),
        UnsupportedClaim(quote="Never fails.", reason="duplicate after normalization"),
        UnsupportedClaim(quote="dropped the database", reason="not in the article"),
        UnsupportedClaim(quote="the cache", reason="author's own words from the brief"),
        UnsupportedClaim(quote="fail", reason="only part of a word"),
        UnsupportedClaim(quote="   ", reason="empty"),
    ]

    kept = keep_real_claims(
        claims,
        article="The cache hits 99% of the time and never fails.",
        brief="The cache always misses.",
    )

    assert kept == [UnsupportedClaim(quote="never fails", reason="kept")]


def test_keep_real_claims_ignores_case_punctuation_and_apostrophes() -> None:
    claims = [UnsupportedClaim(quote="it doesn't fail, ever", reason="kept")]

    kept = keep_real_claims(claims, article="It doesn’t fail ever.", brief="Brief.")

    assert kept == claims


def test_split_sentences_drops_code_headings_images_rules_and_tags() -> None:
    markdown = """# Title

First sentence. Second sentence! Third question?

```python
claim = "ignored. sentence."
```

![diagram](path.png)
<figure>
---
Third line with **bold** ends here. “Quoted start” follows.
"""

    sentences = split_sentences(markdown)

    assert sentences == [
        "First sentence.",
        "Second sentence!",
        "Third question?",
        "Third line with **bold** ends here.",
        "“Quoted start” follows.",
    ]


def test_split_sentences_returns_empty_list_for_markdown_without_prose() -> None:
    assert split_sentences("# Title\n\n---\n\n![image](x.png)\n") == []
