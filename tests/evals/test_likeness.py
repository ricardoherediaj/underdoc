import json

from evals import likeness
from evals.dataset import Sample
from evals.likeness import LikenessJudge, Pair, PairVerdict, Rate, SingleVerdict

PROSE = " ".join(["I built this scraper over a weekend and it broke twice."] * 10)


def test_clean_removes_formatting_that_gives_the_author_away():
    post = "---\ntitle: x\n---\nI use [uv](https://x.y) — it’s **fast**.\n\n![alt](https://img)\n\n```python\nsecret = 1\n```\n"
    assert likeness.clean(post).strip() == "I use uv — it's fast."


def test_passages_skip_lists_and_never_cross_a_heading():
    post = f"## One\n\n{PROSE}\n\n- a list item\n\n## Two\n\n{PROSE}\n\nToo short to stand alone.\n\n## Three\n\nTiny."
    found = likeness.passages(post)
    assert len(found) == 2
    assert "list item" not in found[0]
    assert found[1].endswith("Too short to stand alone.")


def test_scored_posts_are_neither_references_nor_sealed():
    scored = likeness.posts("extended").keys()
    assert scored
    assert not scored & likeness.posts("few_shot").keys()
    assert not scored & likeness.posts("test").keys()


def test_a_judge_with_a_position_bias_never_wins_a_pair():
    pair = Pair(source="p", kind="null", human="mine", other="fake")
    picks = likeness.judge_pair(lambda *_: PairVerdict(evidence="", author_wrote="A"), ["ref"], pair)
    assert picks == ["human", "other"]
    assert likeness.summarize([], [("null", picks)])["pair/null both orders right"].hits == 0


def test_a_judge_that_knows_the_author_wins_in_both_orders():
    def judge(_system, prompt, _schema):
        return PairVerdict(evidence="", author_wrote="A" if prompt.index("mine") < prompt.index("fake") else "B")

    assert likeness.judge_pair(judge, ["ref"], Pair(source="p", kind="null", human="mine", other="fake")) == ["human", "human"]


def test_a_judge_that_accepts_everything_fails_on_the_fakes():
    rates = likeness.summarize([("human", True), ("copyedit", True), ("null", True), ("impostor", True)], [])
    assert {name: rate.hits for name, rate in rates.items()} == {
        "single/human accepted": 1,
        "single/copyedit accepted": 1,
        "single/null rejected": 0,
        "single/impostor rejected": 0,
    }


def test_interval_stays_wide_on_a_small_perfect_score():
    low, high = Rate(hits=8, total=8).interval
    assert 0.6 < low < 0.7
    assert round(high, 6) == 1


def test_draft_pairs_drop_text_that_survived_the_edit():
    assert likeness.draft_pairs("post", PROSE, PROSE) == []


def test_draft_pairs_match_by_content_and_skip_passages_without_a_counterpart():
    scraper = " ".join(["The Transfermarkt scraper collects player values from League Two clubs every Monday."] * 8)
    scraper_mine = " ".join(["Every Monday my scraper grabs player values for League Two clubs, straight from Transfermarkt."] * 8)
    unrelated = " ".join(["Prince wrote Musicology after touring stadiums with nineteen dancers."] * 11)
    pairs = likeness.draft_pairs("post", f"{unrelated}\n\n## B\n\n{scraper}", f"{scraper_mine}\n\n## B\n\n{PROSE}")
    assert [(pair.human, pair.other) for pair in pairs] == [(scraper_mine, scraper)]


def test_passages_drop_lines_that_name_the_author_or_the_writer():
    lines = ["[COVER]", PROSE, "Thanks for reading The NetPass! Subscribe for free to receive new posts.", "Till next time,", "Ricardo."]
    assert likeness.passages("\n\n".join(lines)) == [PROSE]


def test_cached_judge_asks_again_only_when_the_prompt_changes(tmp_path):
    calls = []

    def judge(_system, prompt, _schema):
        calls.append(prompt)
        return SingleVerdict(evidence="", same_author=True)

    cached = likeness.cached_judge(judge, tmp_path, "model")
    for prompt in ("one", "one", "two"):
        cached("system", prompt, SingleVerdict)
    assert calls == ["one", "two"]


def test_claude_judge_runs_without_tools_outside_the_repo(monkeypatch):
    seen = {}

    def run(command, **kwargs):
        seen.update(command=command, cwd=kwargs["cwd"])
        verdict = {"structured_output": {"evidence": "e", "same_author": False}}
        return likeness.subprocess.CompletedProcess(command, 0, stdout=json.dumps(verdict), stderr="")

    monkeypatch.setattr(likeness.subprocess, "run", run)
    assert likeness.claude_judge("some-model")("system", "prompt", SingleVerdict).same_author is False
    assert seen["command"][seen["command"].index("--tools") + 1] == ""
    assert str(likeness.REPO_ROOT) not in seen["cwd"]


def test_likeness_of_a_draft_is_the_share_of_passages_the_judge_accepts():
    def ask(_system, prompt, _schema):
        return SingleVerdict(evidence="", same_author="twice" in prompt.split("Did the same author")[1])

    bland = " ".join(["The tool was developed quickly and it encountered problems."] * 12)
    sample = Sample(slug="p", bucket="builds", split="test", guideline="g", research="r", ground_truth="t")
    verdict = LikenessJudge(ask)(sample, f"## One\n\n{PROSE}\n\n## Two\n\n{bland}")
    assert [(criterion.name, criterion.score) for criterion in verdict.criteria] == [("passages", 0.5)]


def test_the_fingerprint_follows_the_prompt(monkeypatch):
    before = LikenessJudge(None).fingerprint
    monkeypatch.setattr("evals.likeness.SINGLE_PROMPT", "another question")
    assert LikenessJudge(None).fingerprint != before
