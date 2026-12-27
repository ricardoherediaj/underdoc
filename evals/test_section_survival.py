from evals.section_survival import section_survival

KEPT = "I measured the retrieval step on forty questions and recall went from 0.61 to 0.83 after chunking by heading."
REWRITTEN = "This part changed completely: the published version tells a different story about the deploy."

DRAFT = f"""---
title: draft
---
# Title

Intro that is not a section.

## Where the cost comes from
{KEPT}

## The moment it hit me
The first version of this section said one thing about agents and the late nights.

## A short check
Ask yourself three questions before you open another agent session today.

## Cut in the edit
This section never made it into the published post at all.
"""

PUBLISHED = f"""# Title

A new intro.

## Where the Cost Comes From!
{KEPT}

## Something that has been bugging me
{REWRITTEN}

## A short check
Ask yourself three questions before you open another agent session today, please.
"""


def test_rate_counts_sections_kept_by_heading_or_position_and_drops_unmatched():
    report = section_survival(DRAFT, PUBLISHED)

    outcome = {s.draft_heading: (s.matched_by, s.survived) for s in report.sections}
    assert outcome == {
        "Where the cost comes from": ("heading", True),  # heading match ignores case and punctuation
        "The moment it hit me": ("position", False),  # renamed heading, matched by position, text rewritten
        "A short check": ("heading", True),  # small edit stays above the 0.7 ratio
        "Cut in the edit": (None, False),  # no published section left to match
    }
    assert report.rate == 0.5
