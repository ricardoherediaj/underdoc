import os
import subprocess
import sys
from importlib.util import find_spec

import pytest
from pydantic import ValidationError

from evals.dataset import REPO_ROOT, Sample, load_dataset, load_labels
from evals.judges import BROWN_METRICS, DEFAULT_JUDGE_MODEL, BrownMetricJudge, CriterionScore, JudgeVerdict, fingerprint, writer_models
from evals.run import compare, format_comparison, main, run_eval, summarize


def sample(slug="post", has_research=True):
    return Sample(slug=slug, bucket="builds", split="test", has_research=has_research, guideline="g", research="r", ground_truth="t")


class FakeJudge:
    name = "voice"

    def __init__(self, scores, prompt="p", metric="voice"):
        self.scores = iter(scores)
        self.fingerprint = fingerprint(prompt)
        self.metric = metric

    def applies(self, _sample):
        return True

    def __call__(self, _sample, _draft):
        return JudgeVerdict(metric=self.metric, criteria=[CriterionScore(name="likeness", score=next(self.scores))])


def test_dataset_has_26_labeled_posts_and_each_one_loads():
    splits = [label.split for label in load_labels()]
    assert {split: splits.count(split) for split in set(splits)} == {"few_shot": 2, "validation": 2, "test": 22}
    assert len(load_dataset(include_reserved=True, include_sealed=True)) == 26


def test_sealed_posts_stay_out_unless_asked_for():
    sealed = {label.slug for label in load_labels() if label.sealed}
    assert len(sealed) == 10
    assert not sealed & {item.slug for item in load_dataset()}
    noise = load_dataset(noise_subset=True)
    assert len(noise) == 5
    assert {item.bucket for item in noise} == {"builds", "explainers", "bridge", "field-notes"}


def test_the_default_judge_does_not_write_the_drafts():
    assert DEFAULT_JUDGE_MODEL not in writer_models()


def test_a_judge_that_writes_the_drafts_is_refused():
    with pytest.raises(SystemExit):
        main(["run", "--name", "x", "--judge-model", "google_genai:gemini-3.7-flash"])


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


def test_a_gain_must_be_twice_the_noise_of_the_difference():
    """One run against one: sd 0.1, so the difference has sd 0.14 and needs 0.28. Chance alone passes 0.1 about 24% of the time."""
    noise = run_eval("noise", [sample()], lambda s: "draft", [FakeJudge([0.4, 0.5, 0.6])], repeats=3)
    baseline = run_eval("base", [sample()], lambda s: "draft", [FakeJudge([0.5])])
    lucky = run_eval("lucky", [sample()], lambda s: "draft", [FakeJudge([0.7])])
    real = run_eval("real", [sample()], lambda s: "draft", [FakeJudge([0.8])])
    assert compare(lucky, baseline, noise)[0].beats_noise is False
    assert compare(real, baseline, noise)[0].beats_noise is True


def test_more_repeats_let_a_smaller_gain_count():
    noise = run_eval("noise", [sample()], lambda s: "draft", [FakeJudge([0.4, 0.5, 0.6])], repeats=3)
    baseline = run_eval("base", [sample()], lambda s: "draft", [FakeJudge([0.5] * 5)], repeats=5)
    new = run_eval("new", [sample()], lambda s: "draft", [FakeJudge([0.7] * 5)], repeats=5)
    assert compare(new, baseline, noise)[0].beats_noise is True


def test_a_judge_that_failed_its_calibration_never_gives_a_yes():
    def run(name, score):
        return run_eval(name, [sample()], lambda s: "draft", [FakeJudge([score] * 2, metric="likeness")], repeats=2)

    table = format_comparison(compare(run("new", 0.9), run("base", 0.1)))
    assert "reported only" in table
    assert "yes" not in table


def test_a_changed_judge_prompt_scores_the_cached_draft_again(tmp_path):
    drafts = iter(["draft"])
    run_eval("r", [sample()], lambda s: next(drafts), [FakeJudge([0.65], prompt="old")], out_dir=tmp_path)
    changed = run_eval("r", [sample()], lambda s: next(drafts), [FakeJudge([0.1], prompt="new")], out_dir=tmp_path)
    assert summarize(changed)["voice.likeness"].mean == 0.1


def test_runs_scored_with_different_prompts_are_not_compared():
    old = run_eval("old", [sample()], lambda s: "draft", [FakeJudge([0.2], prompt="old")])
    new = run_eval("new", [sample()], lambda s: "draft", [FakeJudge([0.9], prompt="new")])
    with pytest.raises(ValueError, match="voice"):
        compare(new, old)


@pytest.mark.parametrize("metric", BROWN_METRICS)
def test_each_brown_judge_has_its_own_fingerprint(metric):
    others = {BrownMetricJudge(name).fingerprint for name in BROWN_METRICS if name != metric}
    assert BrownMetricJudge(metric).fingerprint not in others


def test_a_rerun_reuses_cached_drafts_and_verdicts(tmp_path):
    first = run_eval("r", [sample()], lambda s: "draft", [FakeJudge([0.7])], out_dir=tmp_path)

    def never(_sample):
        raise AssertionError("the draft was generated again")

    assert summarize(run_eval("r", [sample()], never, [FakeJudge([])], out_dir=tmp_path)) == summarize(first)


def test_cached_drafts_are_never_reported_under_another_model(tmp_path):
    run_eval("r", [sample()], lambda s: "draft", [FakeJudge([0.7])], out_dir=tmp_path, generator_name="brown:a")
    with pytest.raises(ValueError, match="brown:a"):
        run_eval("r", [sample()], lambda s: "draft", [FakeJudge([0.7])], out_dir=tmp_path, generator_name="brown:b")


def test_runs_over_different_posts_or_judges_are_not_compared():
    one = run_eval("one", [sample("a")], lambda s: "draft", [FakeJudge([0.2])])
    other_post = run_eval("two", [sample("b")], lambda s: "draft", [FakeJudge([0.9])])
    other_judge = run_eval("three", [sample("a")], lambda s: "draft", [FakeJudge([0.9])], judge_model="another")
    with pytest.raises(ValueError, match="different posts"):
        compare(other_post, one)
    with pytest.raises(ValueError, match="different judges"):
        compare(other_judge, one)


def test_only_known_posts_can_be_picked():
    with pytest.raises(SystemExit):
        main(["run", "--name", "x", "--posts", "no-such-post"])


@pytest.mark.skipif(find_spec("brown") is None, reason="needs packages/brown: uv sync --all-packages")
def test_the_brown_generator_loads_brown_from_the_repo_root():
    """In a fresh process: Brown reads its config, with relative paths, when it is first imported."""
    code = """
import os
from evals.generators import BrownGenerator
from evals.dataset import load_dataset

os.environ.pop("CONFIG_FILE", None)
generator = BrownGenerator()

def stop(self, *_args):
    raise SystemExit("brown loaded")

import langgraph.pregel
langgraph.pregel.Pregel.ainvoke = stop
generator(load_dataset(noise_subset=True)[0])
"""
    environment = {key: value for key, value in os.environ.items() if key not in ("CONFIG_FILE", "UNDERDOC_HARNESS_PATH")}
    done = subprocess.run([sys.executable, "-c", code], check=False, cwd=REPO_ROOT, env=environment, capture_output=True, text=True)
    assert "brown loaded" in done.stderr
