"""How much of a draft do its sources support?

The judge reads the brief, the author's notes, the research and the author profile, then checks the draft one
sentence at a time. It only points at text: a flag counts when its quote is really in the draft and is not the
author's own sentence. The score is the share of sentences without a flag.

A sample needs author notes (`evals/notes/`). Without them every true detail of a post looks invented: on 2026-12-27
the judge flagged 21 of the 22 sentences of a published post against its short brief, and none once the notes were in.
"""

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from evals.dataset import REPO_ROOT, Sample
from evals.judges import CriterionScore, JudgeVerdict, fingerprint
from evals.likeness import Judge as Ask

AUTHOR_PROFILE = REPO_ROOT / "packages" / "brown" / "inputs" / "profiles" / "underdoc" / "character_profiles" / "ricardo_heredia.md"
SYSTEM = "You are a careful fact checker."
PROMPT = """You check a newsletter post before its author publishes it under their own name. Find every claim that the sources do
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


class SupportedFactsJudge:
    """The `Judge` protocol over one question to the model per draft."""

    name = "supported_facts"

    def __init__(self, ask: Ask) -> None:
        self.ask = ask
        schema = json.dumps(FactCheckOutput.model_json_schema())
        self.fingerprint = fingerprint(SYSTEM, PROMPT, schema, AUTHOR_PROFILE.read_text(encoding="utf-8"))

    def applies(self, sample: Sample) -> bool:
        return sample.has_notes

    def __call__(self, sample: Sample, draft: str) -> JudgeVerdict:
        sentences = split_sentences(draft)
        if not sentences:
            raise ValueError(f"the draft of {sample.slug} has no prose to check")
        prompt = PROMPT.format(
            article_guideline=sample.guideline,
            research=sample.research,
            character_profile=AUTHOR_PROFILE.read_text(encoding="utf-8"),
            sentences="\n".join(f"{number}. {sentence}" for number, sentence in enumerate(sentences, 1)),
        )
        output: Any = self.ask(SYSTEM, prompt, FactCheckOutput)
        # A judge that skips sentences would hand out free points.
        if {check.number for check in output.checks} != set(range(1, len(sentences) + 1)):
            raise ValueError(f"the judge answered for {len(output.checks)} of {len(sentences)} sentences of {sample.slug}")
        flags = keep_real_flags(output.checks, draft, sample.guideline)
        reason = json.dumps([{"quote": flag.unsupported_part, "reason": flag.reason} for flag in flags], ensure_ascii=False)
        flagged = len({flag.number for flag in flags})
        return JudgeVerdict(
            metric=self.name, criteria=[CriterionScore(name="sentences", score=1 - flagged / len(sentences), reason=reason)]
        )


def split_sentences(markdown: str) -> list[str]:
    """The prose sentences of a draft. Code, diagrams, headings, images and rules claim nothing."""
    text = re.sub(r"^```.*?^```[^\n]*$", "", markdown, flags=re.DOTALL | re.MULTILINE)
    lines = [line.strip() for line in text.splitlines()]
    prose = [line for line in lines if re.search(r"\w", line) and not re.match(r"#|!\[|</?\w+>$", line)]
    end = r"(?:(?<=[.!?])|(?<=[.!?][\"\u201d*]))\s+(?=[A-Z\"\u201c*\[])"
    return [sentence for line in prose for sentence in re.split(end, line)]


def keep_real_flags(flags: list[SentenceCheck], article: str, brief: str) -> list[SentenceCheck]:
    """Drop quotes that are not in the article, repeats, and the author's own words from the brief."""
    article_words, brief_words = _words(article), _words(brief)
    kept, seen = [], set()
    for flag in flags:
        quote = _words(flag.unsupported_part)
        if not quote.strip() or quote in seen or quote not in article_words or quote in brief_words:
            continue
        seen.add(quote)
        kept.append(flag)
    return kept


def _words(text: str) -> str:
    """Lowercase words only, padded so that a match never starts or ends inside a word."""
    return f" {' '.join(re.findall(r'[a-z0-9]+', text.lower().replace(chr(39), '').replace(chr(8217), '')))} "
