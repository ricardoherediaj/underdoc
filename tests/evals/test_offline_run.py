import json
import os
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.dataset import REPO_ROOT, Sample, load_dataset, load_labels
from evals.generators import BrownGenerator
from evals.judges import (
    BROWN_DIR,
    BROWN_METRICS,
    DEFAULT_JUDGE_MODEL,
    BrownMetricJudge,
    CriterionScore,
    JudgeVerdict,
    fingerprint,
    writer_models,
)
from evals.run import RESULT_FILE, compare, format_comparison, main, run_eval, summarize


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


def test_judges_none_generates_drafts_without_running_judges(tmp_path):
    validation_posts = load_dataset(split="validation")
    code = main(
        [
            "run",
            "--name",
            "drafts-only",
            "--generator",
            "ground-truth",
            "--split",
            "validation",
            "--judges",
            "none",
            "--out",
            str(tmp_path),
        ]
    )
    assert code == 0

    run_dir = tmp_path / "drafts-only"
    saved = json.loads((run_dir / RESULT_FILE).read_text(encoding="utf-8"))
    assert saved["judges"] == {}
    assert len(saved["results"]) == len(validation_posts)
    for item in validation_posts:
        post_dir = run_dir / "r1" / item.slug
        assert (post_dir / "draft.md").read_text(encoding="utf-8") == item.ground_truth
        assert [p.name for p in post_dir.iterdir()] == ["draft.md"]


@pytest.mark.parametrize("judges_arg", [["none", "supported_facts"], ["supported_facts", "none"]])
def test_judges_none_cannot_be_combined_with_other_judges(tmp_path, capsys, judges_arg):
    with pytest.raises(SystemExit) as exc:
        main(["run", "--name", "bad", "--judges", *judges_arg, "--out", str(tmp_path)])
    assert exc.value.code != 0
    assert "none" in capsys.readouterr().err.lower()


def test_judges_none_then_supported_facts_reuses_cached_drafts(tmp_path, monkeypatch):
    import evals.run as eval_run

    noise_post = load_dataset(noise_subset=True)[0]
    generated: list[str] = []

    def fake_generator(s: Sample) -> str:
        generated.append(s.slug)
        return f"cached draft for {s.slug}"

    monkeypatch.setattr(eval_run, "ground_truth_generator", fake_generator)
    assert (
        main(
            [
                "run",
                "--name",
                "gemma-reuse",
                "--generator",
                "ground-truth",
                "--posts",
                noise_post.slug,
                "--judges",
                "none",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert generated == [noise_post.slug]

    def fail_if_regenerated(_s: Sample) -> str:
        raise AssertionError("draft was regenerated instead of reusing cache")

    scored_drafts: list[str] = []

    class FakeSupportedFacts:
        name = "supported_facts"
        fingerprint = "fakefp123456"

        def applies(self, _sample: Sample) -> bool:
            return True

        def __call__(self, _sample: Sample, draft: str) -> JudgeVerdict:
            scored_drafts.append(draft)
            return JudgeVerdict(metric="supported_facts", criteria=[CriterionScore(name="supported", score=0.9)])

    monkeypatch.setattr(eval_run, "ground_truth_generator", fail_if_regenerated)
    monkeypatch.setattr(eval_run, "build_judges", lambda names, _model: [FakeSupportedFacts()] if names == ["supported_facts"] else [])

    assert (
        main(
            [
                "run",
                "--name",
                "gemma-reuse",
                "--generator",
                "ground-truth",
                "--posts",
                noise_post.slug,
                "--judges",
                "supported_facts",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert scored_drafts == [f"cached draft for {noise_post.slug}"]


def test_judges_none_does_not_lock_judge_model_for_later_runs(tmp_path, monkeypatch):
    """A draft-only run leaves judge_model unset in manifest.json so a later judged run can pick another --judge-model."""
    import evals.run as eval_run

    noise_post = load_dataset(noise_subset=True)[0]
    generated: list[str] = []

    class FakeBrown:
        def __init__(self, _config, run_name=None):
            pass

        def __call__(self, s: Sample) -> str:
            generated.append(s.slug)
            return f"luna draft for {s.slug}"

    class FakeSupportedFacts:
        name = "supported_facts"
        fingerprint = "fakefp123456"

        def applies(self, _sample: Sample) -> bool:
            return True

        def __call__(self, _sample: Sample, _draft: str) -> JudgeVerdict:
            return JudgeVerdict(metric="supported_facts", criteria=[CriterionScore(name="supported", score=0.8)])

    monkeypatch.setattr(eval_run, "BrownGenerator", FakeBrown)
    monkeypatch.setattr(eval_run, "build_judges", lambda names, _model: [FakeSupportedFacts()] if names else [])

    # configs/underdoc-luna.yaml writes with DEFAULT_JUDGE_MODEL, so a later judged run must pass another --judge-model.
    assert (
        main(
            [
                "run",
                "--name",
                "luna-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-luna.yaml",
                "--posts",
                noise_post.slug,
                "--judges",
                "none",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert generated == [noise_post.slug]
    manifest = json.loads((tmp_path / "luna-run" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["judge_model"] is None

    # Resuming with a non-default --judge-model reuses the cached draft and records that judge_model.
    assert (
        main(
            [
                "run",
                "--name",
                "luna-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-luna.yaml",
                "--posts",
                noise_post.slug,
                "--judges",
                "supported_facts",
                "--judge-model",
                "opencode_go:deepseek-v4-pro",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert generated == [noise_post.slug]

    # Once a judge model has been recorded, switching to a third --judge-model is still refused.
    with pytest.raises(ValueError, match="deepseek-v4-pro"):
        main(
            [
                "run",
                "--name",
                "luna-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-luna.yaml",
                "--posts",
                noise_post.slug,
                "--judges",
                "supported_facts",
                "--judge-model",
                "google_genai:gemini-3.7-flash",
                "--out",
                str(tmp_path),
            ]
        )


def test_judges_none_resumes_existing_manifest_without_clearing_judge_model(tmp_path, monkeypatch):
    """Resuming a pre-existing judged folder with --judges none keeps its saved judge_model and still guards mismatches."""
    import evals.run as eval_run

    post_a, post_b = load_dataset(noise_subset=True)[:2]
    run_dir = tmp_path / "existing-run"
    existing_manifest = {
        "generator": "brown:configs/underdoc-local-openai.yaml",
        "judge_model": f"{DEFAULT_JUDGE_MODEL} + {eval_run.WRITING_JUDGE_MODEL}",
    }
    (run_dir / "r1" / post_a.slug).mkdir(parents=True)
    (run_dir / "manifest.json").write_text(json.dumps(existing_manifest, indent=2), encoding="utf-8")
    (run_dir / "r1" / post_a.slug / "draft.md").write_text("existing draft a", encoding="utf-8")

    generated: list[str] = []

    class FakeBrown:
        def __init__(self, _config, run_name=None):
            pass

        def __call__(self, s: Sample) -> str:
            generated.append(s.slug)
            return f"generated draft for {s.slug}"

    scored: list[str] = []

    class FakeSupportedFacts:
        name = "supported_facts"
        fingerprint = "fakefp123456"

        def applies(self, _sample: Sample) -> bool:
            return True

        def __call__(self, s: Sample, draft: str) -> JudgeVerdict:
            scored.append(f"{s.slug}:{draft}")
            return JudgeVerdict(metric="supported_facts", criteria=[CriterionScore(name="supported", score=0.9)])

    monkeypatch.setattr(eval_run, "BrownGenerator", FakeBrown)
    monkeypatch.setattr(eval_run, "build_judges", lambda names, _model: [FakeSupportedFacts()] if names else [])

    # 1) Generate post_b with --judges none: succeeds and preserves the saved judge_model.
    assert (
        main(
            [
                "run",
                "--name",
                "existing-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-local-openai.yaml",
                "--posts",
                post_b.slug,
                "--judges",
                "none",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert generated == [post_b.slug]
    assert json.loads((run_dir / "manifest.json").read_text(encoding="utf-8")) == existing_manifest

    # 2) Follow up with --judges supported_facts across both posts: reuses both cached drafts.
    assert (
        main(
            [
                "run",
                "--name",
                "existing-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-local-openai.yaml",
                "--posts",
                post_a.slug,
                post_b.slug,
                "--judges",
                "supported_facts",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert generated == [post_b.slug]
    assert set(scored) == {f"{post_a.slug}:existing draft a", f"{post_b.slug}:generated draft for {post_b.slug}"}

    # 3) Switching generator (even with --judges none) or judge_model is still rejected.
    with pytest.raises(ValueError, match="underdoc-local-openai.yaml"):
        main(
            [
                "run",
                "--name",
                "existing-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-gemini.yaml",
                "--posts",
                post_b.slug,
                "--judges",
                "none",
                "--out",
                str(tmp_path),
            ]
        )
    with pytest.raises(ValueError, match=DEFAULT_JUDGE_MODEL):
        main(
            [
                "run",
                "--name",
                "existing-run",
                "--generator",
                "brown",
                "--brown-config",
                "configs/underdoc-local-openai.yaml",
                "--posts",
                post_b.slug,
                "--judges",
                "supported_facts",
                "--judge-model",
                "opencode_go:deepseek-v4-pro",
                "--out",
                str(tmp_path),
            ]
        )


@pytest.mark.skipif(find_spec("brown") is None, reason="needs packages/brown: uv sync --all-packages")
def test_brown_generator_passes_opik_tracer_with_real_local_model_and_flushes(monkeypatch):
    monkeypatch.setenv("CONFIG_FILE", str(BROWN_DIR / "configs/underdoc-local-openai.yaml"))

    import langgraph.pregel
    from brown.config import get_settings
    from brown.config_app import get_app_config
    from brown.observability import tracing

    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.setenv("OPIK_API_KEY", "fake-opik-key")
    monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "google/gemma-4-31b-it")
    get_settings.cache_clear()
    get_app_config.cache_clear()

    tracers: list[dict] = []
    seen_callbacks: list[list] = []

    class FakeTracer:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.flushed = False
            tracers.append({"tracer": self, **kwargs})

        def flush(self) -> None:
            self.flushed = True

    async def fake_ainvoke(self, inputs, config):
        seen_callbacks.append(list(config.get("callbacks") or []))
        (Path(inputs["dir_path"]) / "article.md").write_text("# Traced draft\n", encoding="utf-8")

    monkeypatch.setattr(tracing, "_create_opik_tracer", lambda **kwargs: FakeTracer(**kwargs))
    monkeypatch.setattr(langgraph.pregel.Pregel, "ainvoke", fake_ainvoke)

    generator = BrownGenerator("configs/underdoc-local-openai.yaml", run_name="gemma-jan1")
    try:
        draft = generator(sample(slug="my-test-post"))
    finally:
        get_settings.cache_clear()
        get_app_config.cache_clear()

    assert draft == "# Traced draft\n"
    assert len(tracers) == 1
    record = tracers[0]
    assert seen_callbacks == [[record["tracer"]]]
    assert record["project_name"] == "underdoc-experiments"
    assert record["tracer"].flushed is True
    assert set(record["tags"]) >= {
        "evals",
        "post:my-test-post",
        "config:underdoc-local-openai",
        "model:google/gemma-4-31b-it",
        "run:gemma-jan1",
    }
    assert "model:local_openai:default" not in record["tags"]
    assert record["metadata"]["source"] == "evals"
    assert record["metadata"]["post"] == "my-test-post"
    assert record["metadata"]["config"] == "underdoc-local-openai"
    assert record["metadata"]["writer_model"] == "google/gemma-4-31b-it"
    assert record["metadata"]["eval_run"] == "gemma-jan1"


@pytest.mark.skipif(find_spec("brown") is None, reason="needs packages/brown: uv sync --all-packages")
@pytest.mark.parametrize("mode", ["no_creds", "init_error", "flush_error"])
def test_brown_generator_still_generates_draft_without_opik_or_on_opik_error(monkeypatch, mode):
    monkeypatch.setenv("CONFIG_FILE", str(BROWN_DIR / "configs/underdoc-local-openai.yaml"))

    import langgraph.pregel
    from brown.config import Settings, get_settings
    from brown.config_app import get_app_config
    from brown.observability import tracing

    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    seen_callbacks: list[list] = []

    async def fake_ainvoke(self, inputs, config):
        seen_callbacks.append(list(config.get("callbacks") or []))
        (Path(inputs["dir_path"]) / "article.md").write_text(f"# Draft ({mode})\n", encoding="utf-8")

    monkeypatch.setattr(langgraph.pregel.Pregel, "ainvoke", fake_ainvoke)

    if mode == "no_creds":
        monkeypatch.delenv("OPIK_API_KEY", raising=False)
        monkeypatch.delenv("OPIK_URL_OVERRIDE", raising=False)
        monkeypatch.delenv("OPIK_ENABLED", raising=False)
        clean_settings = Settings(_env_file=None, CONFIG_FILE=BROWN_DIR / "configs/underdoc-local-openai.yaml")
        monkeypatch.setattr(tracing, "get_settings", lambda: clean_settings)
    elif mode == "init_error":
        monkeypatch.setenv("OPIK_API_KEY", "fake-opik-key")
        monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")

        def boom(**_kwargs):
            raise RuntimeError("opik init failed")

        monkeypatch.setattr(tracing, "_create_opik_tracer", boom)
    else:
        monkeypatch.setenv("OPIK_API_KEY", "fake-opik-key")
        monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")

        class BrokenFlushTracer:
            def flush(self) -> None:
                raise RuntimeError("opik flush failed")

        monkeypatch.setattr(tracing, "_create_opik_tracer", lambda **_kwargs: BrokenFlushTracer())

    get_settings.cache_clear()
    get_app_config.cache_clear()

    generator = BrownGenerator("configs/underdoc-local-openai.yaml")
    try:
        draft = generator(sample(slug="resilient-post"))
    finally:
        get_settings.cache_clear()
        get_app_config.cache_clear()

    assert draft == f"# Draft ({mode})\n"
    if mode in ("no_creds", "init_error"):
        assert seen_callbacks == [[]]
    else:
        assert len(seen_callbacks[0]) == 1
