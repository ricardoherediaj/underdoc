"""The supported-facts judge, with a fake model."""

import importlib.util
import sys

import pytest

from evals.dataset import NOTES_DIR, REPO_ROOT, Sample, load_dataset
from evals.facts import AUTHOR_PROFILE, FactCheckOutput, SentenceCheck, SupportedFactsJudge, split_sentences

DRAFT = """# Title

I built a scraper. It ran for six weeks! Nobody asked me for it.

```python
print("Not a claim.")
```

![A chart](chart.png)

My notes say *it was fun.* Then I stopped.
"""


def sample(guideline="I built a scraper. It was fun.", has_notes=True):
    return Sample(slug="post", bucket="builds", split="test", guideline=guideline, research="r", ground_truth="t", has_notes=has_notes)


def judge(flags, count=5):
    def ask(_system, prompt, _schema):
        ask.prompt = prompt
        return FactCheckOutput(
            checks=[SentenceCheck(number=n, evidence="", unsupported_part=flags.get(n, ""), reason="") for n in range(1, count + 1)]
        )

    return SupportedFactsJudge(ask), ask


def test_only_prose_sentences_are_checked():
    assert split_sentences(DRAFT) == [
        "I built a scraper.",
        "It ran for six weeks!",
        "Nobody asked me for it.",
        "My notes say *it was fun.*",
        "Then I stopped.",
    ]


def test_the_score_is_the_share_of_sentences_without_a_flag():
    checker, ask = judge({2: "for six weeks"})
    [criterion] = checker(sample(), DRAFT).criteria
    assert criterion.score == pytest.approx(0.8)
    assert "for six weeks" in criterion.reason
    assert "2. It ran for six weeks!" in ask.prompt
    assert AUTHOR_PROFILE.read_text(encoding="utf-8")[:80] in ask.prompt


def test_flags_that_quote_nothing_real_or_the_authors_own_words_do_not_count():
    checker, _ = judge({1: "I built a scraper", 2: "for ten years"})
    assert checker(sample(), DRAFT).criteria[0].score == 1


def test_a_judge_that_skips_sentences_is_refused():
    checker, _ = judge({}, count=3)
    with pytest.raises(ValueError, match="3 of 5 sentences"):
        checker(sample(), DRAFT)


def test_posts_without_author_notes_are_skipped():
    checker, _ = judge({})
    assert checker.applies(sample())
    assert not checker.applies(sample(has_notes=False))


def test_the_noise_posts_have_notes_that_do_not_copy_the_post():
    script = REPO_ROOT / "packages" / "brown" / "scripts" / "check_underdoc_leakage.py"
    spec = importlib.util.spec_from_file_location("check_underdoc_leakage", script)
    leakage = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(leakage)
    noise = load_dataset(noise_subset=True)
    assert all(item.has_notes for item in noise)
    for item in noise:
        notes = (NOTES_DIR / f"{item.slug}.md").read_text(encoding="utf-8")
        assert notes in item.guideline
        assert not leakage.shared_ngram_length(notes, item.ground_truth), item.slug


def test_the_fingerprint_follows_the_prompt(monkeypatch):
    before = SupportedFactsJudge(None).fingerprint
    monkeypatch.setattr("evals.facts.PROMPT", "another question")
    assert SupportedFactsJudge(None).fingerprint != before
