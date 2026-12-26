import pytest
from pydantic import ValidationError

from evals.dataset import Sample, load_dataset, load_labels
from evals.judges import BrownMetricJudge, CriterionScore, JudgeVerdict
from evals.run import compare, run_eval, summarize


def sample(slug="post", has_research=True):
    return Sample(slug=slug, bucket="builds", split="test", has_research=has_research, guideline="g", research="r", ground_truth="t")


class FakeJudge:
    name = "voice"

    def __init__(self, scores):
        self.scores = iter(scores)

    def applies(self, _sample):
        return True

    def __call__(self, _sample, _draft):
        return JudgeVerdict(metric="voice", criteria=[CriterionScore(name="likeness", score=next(self.scores))])


def test_dataset_has_26_labeled_posts_and_each_one_loads():
    splits = [label.split for label in load_labels()]
    assert {split: splits.count(split) for split in set(splits)} == {"few_shot": 2, "validation": 2, "test": 22}
    assert len(load_dataset(include_reserved=True)) == 26


def test_a_score_outside_zero_to_one_is_refused():
    with pytest.raises(ValidationError):
        CriterionScore(name="x", score=1.5)


def test_user_intent_is_skipped_without_real_research():
    judge = BrownMetricJudge("user_intent")
    assert judge.applies(sample())
    assert not judge.applies(sample(has_research=False))


def test_a_gain_inside_the_noise_does_not_count():
    baseline = run_eval("base", [sample()], lambda s: "draft", [FakeJudge([0.5, 0.5])], repeats=2)
    noisy = run_eval("noisy", [sample()], lambda s: "draft", [FakeJudge([0.2, 1.0])], repeats=2)
    steady = run_eval("steady", [sample()], lambda s: "draft", [FakeJudge([0.9, 0.9])], repeats=2)
    assert compare(noisy, baseline)[0].beats_noise is False
    assert compare(steady, baseline)[0].beats_noise is True


def test_a_rerun_reuses_cached_drafts_and_verdicts(tmp_path):
    first = run_eval("r", [sample()], lambda s: "draft", [FakeJudge([0.7])], out_dir=tmp_path)

    def never(_sample):
        raise AssertionError("the draft was generated again")

    assert summarize(run_eval("r", [sample()], never, [FakeJudge([])], out_dir=tmp_path)) == summarize(first)
