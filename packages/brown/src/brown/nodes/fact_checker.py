"""Find the claims in a draft that neither the brief nor the research supports.

The article reviewer is also asked for them, but it shares a small cap of reviews with every style
rule, and on 2026-12-26 nine reviews in a row went to style while ten invented phrases stayed in. This node has
one job and no cap. The model only points at text: a finding survives when its quote is really in the
draft and is not the author's own sentence.
"""

import re
from typing import cast

from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from brown.entities.articles import Article
from brown.entities.exceptions import InvalidOutputTypeException
from brown.entities.guidelines import ArticleGuideline
from brown.entities.profiles import CharacterProfile
from brown.entities.research import Research
from brown.models import FakeModel

from .base import Node, Toolkit


class UnsupportedClaim(BaseModel):
    quote: str
    reason: str


class SentenceCheck(BaseModel):
    number: int = Field(description="The number of the sentence.")
    evidence: str = Field(
        description="The words of the brief, the research or the author profile that support the whole sentence, copied exactly. "
        "Empty when there are none or when the sentence claims nothing."
    )
    unsupported_part: str = Field(
        description="The exact words of the sentence that go beyond the evidence, copied character by character. Empty when nothing does."
    )
    reason: str = Field(description="For an unsupported part: what the sources say instead, in one sentence. Otherwise empty.")


class FactCheckOutput(BaseModel):
    checks: list[SentenceCheck]


class FactChecker(Node):
    system_prompt_template = """
You check a newsletter post before its author publishes it under their own name. Find every claim that the sources do
not support. The author will be embarrassed by each one you miss, and annoyed by each one you raise wrongly.

## Sources

The brief. Its author material and notes are the author's own words, and they are true:
{article_guideline}

The research, including the limits it states for each study:
{research}

What is already known about the author:
{character_profile}

## Article, one numbered sentence per line

{sentences}

## What to flag

1. **Something about the author that the sources do not say**: an event, a result, a number, a duration ("for weeks"), a
   habit ("I always ask"), a feeling, a motive, or a detail added to a real event that makes it bigger or more precise.
2. **Research made stronger than it is**: a described idea told as a proven effect, support told as proof, a limit left
   out so that the claim reads wider than the study.
3. **A general claim stated as fact, or an opinion given to the author, that the sources do not contain**, including
   absolute words ("every single time", "always") added to a claim that the sources make more softly.
4. **An illustrative scenario or example** that appears in no source.

## What not to flag

- The author's own words from the brief, even with grammar fixed or in a different order.
- A faithful paraphrase of the brief or the research, and the definition of a common term or acronym.
- The section intents of the brief carried out: the reframe, the questions and the prompts for the reader that it asks for.
- Plain linking sentences, questions, instructions to the reader, headings, the sign-off, and anything about style.
- `[EXPERIENCE: ...]` markers.

Return one entry for every numbered sentence, in order, skipping none. For each one, first copy the evidence, then compare
the sentence with it word by word: a sentence can be mostly supported and still add one detail, one stronger verb or one
conclusion that the evidence does not contain. That added part is what you flag.
"""

    def __init__(
        self,
        article: Article,
        article_guideline: ArticleGuideline,
        research: Research,
        character_profile: CharacterProfile,
        model: Runnable,
    ) -> None:
        self.article = article
        self.article_guideline = article_guideline
        self.research = research
        self.character_profile = character_profile

        super().__init__(model, toolkit=Toolkit(tools=[]))

    def _extend_model(self, model: Runnable) -> Runnable:
        model = cast(BaseChatModel, super()._extend_model(model))
        return model.with_structured_output(FactCheckOutput)

    async def ainvoke(self) -> list[UnsupportedClaim]:
        sentences = split_sentences(self.article.to_markdown())
        prompt = self.system_prompt_template.format(
            article_guideline=self.article_guideline.to_context(),
            research=self.research.to_context(),
            character_profile=self.character_profile.to_context(),
            sentences="\n".join(f"{number}. {sentence}" for number, sentence in enumerate(sentences, 1)),
        )
        output = await self.model.ainvoke([{"role": "user", "content": self.build_user_input_content(inputs=[prompt])}])
        if not isinstance(output, FactCheckOutput):
            raise InvalidOutputTypeException(FactCheckOutput, type(output))

        claims = [UnsupportedClaim(quote=check.unsupported_part, reason=check.reason) for check in output.checks]
        return keep_real_claims(claims, self.article.to_markdown(), self.article_guideline.content)

    def _set_default_model_mocked_responses(self, model: FakeModel) -> FakeModel:
        model.responses = [FactCheckOutput(checks=[]).model_dump_json()]

        return model


def split_sentences(markdown: str) -> list[str]:
    """The prose sentences of a draft. Code, diagrams, headings, images and rules claim nothing."""
    text = re.sub(r"^```.*?^```[^\n]*$", "", markdown, flags=re.DOTALL | re.MULTILINE)
    lines = [line.strip() for line in text.splitlines()]
    prose = [line for line in lines if re.search(r"\w", line) and not re.match(r"#|!\[|</?\w+>$", line)]
    return [sentence for line in prose for sentence in re.split(r"(?<=[.!?])[\"\u201d*]*\s+(?=[A-Z\"\u201c*\[])", line)]


def keep_real_claims(claims: list[UnsupportedClaim], article: str, brief: str) -> list[UnsupportedClaim]:
    """Drop quotes that are not in the article, repeats, and the author's own words from the brief."""
    article_words, brief_words = _words(article), _words(brief)
    kept, seen = [], set()
    for claim in claims:
        quote = _words(claim.quote)
        if not quote.strip() or quote in seen or quote not in article_words or quote in brief_words:
            continue
        seen.add(quote)
        kept.append(claim)
    return kept


def _words(text: str) -> str:
    """Lowercase words only, padded so that a match never starts or ends inside a word."""
    return f" {' '.join(re.findall(r'[a-z0-9]+', text.lower().replace(chr(39), '').replace(chr(8217), '')))} "
