"""Online section-survival rate: what share of a draft's sections survive into the published post.

Definition (docs/product/capstone-plan.md, section 7): split both versions into sections on their
section headings. Match sections by normalized heading text; unmatched sections fall back to matching
by position. A section survives when difflib's SequenceMatcher ratio between the draft and published
section text is 0.7 or higher on whitespace-normalized text. A draft section with no match does not
survive.

The ratio is computed over word tokens with autojunk off. With the default autojunk, any character
that fills more than 1% of a text over 200 characters is ignored, so letters and spaces drop out and
the ratio of a lightly edited section falls (0.67 instead of 0.85 on the 2026-10-24 post). Over
characters, unrelated English text still scores about 0.5 because the letters are shared.

Section headings are H2. When a document has no H2 (Brown and the Substack RSS export write sections
as H3), the shallowest heading level below H1 is used instead.

Usage:
    uv run python -m evals.section_survival DRAFT_SNAPSHOT.md PUBLISHED.md
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

SURVIVAL_THRESHOLD = 0.7
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)


@dataclass(frozen=True)
class Section:
    heading: str
    text: str


@dataclass(frozen=True)
class SectionResult:
    draft_heading: str
    published_heading: str | None
    matched_by: str | None  # "heading", "position" or None when no match
    ratio: float
    survived: bool


@dataclass(frozen=True)
class SurvivalReport:
    sections: list[SectionResult]

    @property
    def rate(self) -> float:
        if not self.sections:
            return 0.0
        return sum(s.survived for s in self.sections) / len(self.sections)


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _normalize_heading(heading: str) -> str:
    return re.sub(r"[^\w\s]", "", heading.lower()).strip()


def split_sections(markdown: str) -> list[Section]:
    """Split markdown on its section headings (H2, or the shallowest level below H1 when there is no H2)."""
    lines = _FRONT_MATTER.sub("", markdown).splitlines()
    levels = [len(m.group(1)) for line in lines if (m := _HEADING.match(line))]
    section_levels = [level for level in levels if level >= 2]
    if not section_levels:
        return []
    level = 2 if 2 in section_levels else min(section_levels)

    sections: list[Section] = []
    heading: str | None = None
    body: list[str] = []
    for line in lines:
        m = _HEADING.match(line)
        if m and len(m.group(1)) <= level:
            if heading is not None:
                sections.append(Section(heading, _normalize_ws("\n".join(body))))
            # A heading above the section level (the H1 title) closes a section without opening one.
            heading = m.group(2) if len(m.group(1)) == level else None
            body = []
        elif heading is not None:
            body.append(line)
    if heading is not None:
        sections.append(Section(heading, _normalize_ws("\n".join(body))))
    return sections


def section_survival(draft: str, published: str) -> SurvivalReport:
    draft_sections = split_sections(draft)
    published_sections = split_sections(published)

    match: dict[int, tuple[int, str]] = {}
    used: set[int] = set()
    by_heading = {}
    for j, section in enumerate(published_sections):
        by_heading.setdefault(_normalize_heading(section.heading), j)
    for i, section in enumerate(draft_sections):
        j = by_heading.get(_normalize_heading(section.heading))
        if j is not None and j not in used:
            match[i] = (j, "heading")
            used.add(j)
    for i in range(len(draft_sections)):
        if i not in match and i < len(published_sections) and i not in used:
            match[i] = (i, "position")
            used.add(i)

    results = []
    for i, section in enumerate(draft_sections):
        if i not in match:
            results.append(SectionResult(section.heading, None, None, 0.0, False))
            continue
        j, how = match[i]
        ratio = SequenceMatcher(None, section.text.split(), published_sections[j].text.split(), autojunk=False).ratio()
        results.append(SectionResult(section.heading, published_sections[j].heading, how, ratio, ratio >= SURVIVAL_THRESHOLD))
    return SurvivalReport(results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Section survival rate between a draft snapshot and the published post.")
    parser.add_argument("draft", type=Path, help="Draft snapshot (markdown), e.g. drafts/<slug>/snapshot_brown.md")
    parser.add_argument("published", type=Path, help="Published post (markdown from the RSS feed), e.g. drafts/<slug>/published_rss.md")
    args = parser.parse_args(argv)

    report = section_survival(args.draft.read_text(encoding="utf-8"), args.published.read_text(encoding="utf-8"))
    if not report.sections:
        print("No sections found in the draft.", file=sys.stderr)
        return 1
    for s in report.sections:
        mark = "survived" if s.survived else "rewritten"
        target = f"{s.published_heading!r} by {s.matched_by}" if s.published_heading else "no match"
        print(f"{s.ratio:.2f} {mark:9} {s.draft_heading!r} -> {target}")
    survived = sum(s.survived for s in report.sections)
    print(f"Section survival rate: {report.rate:.0%} ({survived}/{len(report.sections)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
