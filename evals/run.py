"""Offline evals: generate a draft per sample, score it with pluggable judges, report metrics with noise.

Usage:

    uv run python -m evals.run run --name smoke --generator ground-truth --split validation
    uv run python -m evals.run compare --new outputs/evals/new --baseline outputs/evals/baseline --noise outputs/evals/noise

Drafts and verdicts are cached under `<out>/<name>/`, so a rerun after a provider failure resumes
instead of starting over. Delete the folder to rerun from scratch.
"""

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel

from evals.dataset import Sample, load_dataset
from evals.facts import SupportedFactsJudge
from evals.generators import BrownGenerator, Generator, ground_truth_generator
from evals.judges import BROWN_METRICS, DEFAULT_BROWN_CONFIG, DEFAULT_JUDGE_MODEL, BrownMetricJudge, Judge, JudgeVerdict, writer_models
from evals.likeness import DEFAULT_JUDGE as WRITING_JUDGE_MODEL
from evals.likeness import LikenessJudge, claude_judge

DEFAULT_OUT = Path("outputs/evals")
RESULT_FILE = "result.json"
MANIFEST_FILE = "manifest.json"
WRITING_JUDGES = {"supported_facts": SupportedFactsJudge, "likeness": LikenessJudge}
ALL_JUDGES = (*BROWN_METRICS, *WRITING_JUDGES)
NO_JUDGES = "none"
# Shown in a comparison, but never as a win: two failed their calibration (build-log 0004) and closeness to the published post is not quality.
REPORTED_ONLY = {"voice_adherence", "likeness", "follows_gt"}
# A gain has to pass this many standard deviations of the difference. Chance alone does that about 2% of the time.
# The old bar, one deviation of a single run, let chance through about 24% of the time when one run met one run.
NOISE_FACTOR = 2


class SampleResult(BaseModel):
    slug: str
    bucket: str
    repeat: int
    verdicts: list[JudgeVerdict]
    skipped: list[str] = []


class RunResult(BaseModel):
    name: str
    generator: str
    judge_model: str
    repeats: int
    # Judge name to fingerprint. Empty in runs saved before 28 December 2026.
    judges: dict[str, str] = {}
    results: list[SampleResult]


class Stat(BaseModel):
    mean: float
    # Standard deviation of the per-repeat means; None with a single repeat.
    noise: float | None
    samples: int


class Comparison(BaseModel):
    key: str
    baseline: float
    new: float
    delta: float
    noise: float | None
    # The delta a gain has to pass, from the noise and the repeats of both runs.
    needed: float | None
    # True only when the delta passes it; None when no noise was measured.
    beats_noise: bool | None


def build_judges(names: list[str], judge_model: str = DEFAULT_JUDGE_MODEL) -> list[Judge]:
    """Brown's metrics use `judge_model`; the two writing judges always use the calibrated Claude judge."""
    return [
        WRITING_JUDGES[name](claude_judge(WRITING_JUDGE_MODEL)) if name in WRITING_JUDGES else BrownMetricJudge(name, judge_model)
        for name in names
    ]


def run_eval(
    name: str,
    samples: list[Sample],
    generator: Generator,
    judges: list[Judge],
    repeats: int = 1,
    out_dir: Path | None = None,
    generator_name: str = "custom",
    judge_model: str = "custom",
) -> RunResult:
    """Score every sample `repeats` times. With `out_dir`, cached drafts and verdicts are reused and new ones saved."""
    if out_dir:
        _check_manifest(out_dir, generator_name, judge_model if judges else None)
    results = []
    for repeat in range(1, repeats + 1):
        for sample in samples:
            draft = _cached(out_dir and out_dir / f"r{repeat}" / sample.slug / "draft.md", lambda s=sample: generator(s))
            verdicts, skipped = [], []
            for judge in judges:
                if not judge.applies(sample):
                    skipped.append(judge.name)
                    continue
                raw = _cached(
                    out_dir and out_dir / f"r{repeat}" / sample.slug / f"{judge.name}.{judge.fingerprint}.json",
                    lambda j=judge, s=sample, d=draft: j(s, d).model_dump_json(indent=2),
                )
                verdicts.append(JudgeVerdict.model_validate_json(raw))
            results.append(SampleResult(slug=sample.slug, bucket=sample.bucket, repeat=repeat, verdicts=verdicts, skipped=skipped))
    run = RunResult(
        name=name,
        generator=generator_name,
        judge_model=judge_model,
        repeats=repeats,
        judges={judge.name: judge.fingerprint for judge in judges},
        results=results,
    )
    if out_dir:
        (out_dir / RESULT_FILE).write_text(run.model_dump_json(indent=2), encoding="utf-8")
    return run


def _check_manifest(out_dir: Path, generator: str, judge_model: str | None) -> None:
    """Refuse to resume a run with other models: its cached drafts and verdicts would be reported under the new names."""
    path = out_dir / MANIFEST_FILE
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved_judge = saved.get("judge_model")
        if saved.get("generator") != generator or (saved_judge is not None and judge_model is not None and saved_judge != judge_model):
            wanted = {"generator": generator, "judge_model": judge_model}
            raise ValueError(f"{out_dir} was created with {saved}, not {wanted}: use another --name or delete the folder")
        if saved_judge is None and judge_model is not None:
            saved["judge_model"] = judge_model
            path.write_text(json.dumps(saved, indent=2), encoding="utf-8")
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"generator": generator, "judge_model": judge_model}, indent=2), encoding="utf-8")


def _cached(path: Path | None, produce) -> str:
    if path and path.exists():
        return path.read_text(encoding="utf-8")
    content = produce()
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return content


def summarize(run: RunResult) -> dict[str, Stat]:
    """Per `metric.criterion`: mean over samples within each repeat, then mean and spread across repeats."""
    per_repeat: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for result in run.results:
        for verdict in result.verdicts:
            for criterion in verdict.criteria:
                per_repeat[f"{verdict.metric}.{criterion.name}"][result.repeat].append(criterion.score)
    stats = {}
    for key, by_repeat in sorted(per_repeat.items()):
        means = [statistics.fmean(scores) for scores in by_repeat.values()]
        stats[key] = Stat(
            mean=statistics.fmean(means),
            noise=statistics.stdev(means) if len(means) > 1 else None,
            samples=max(len(scores) for scores in by_repeat.values()),
        )
    return stats


def compare(new: RunResult, baseline: RunResult, noise: RunResult | None = None) -> list[Comparison]:
    """A change improves a metric only if it beats the baseline by more than chance would.

    Both runs are noisy, so the bar is `NOISE_FACTOR` standard deviations of the difference between their means:
    noise x sqrt(1/new repeats + 1/baseline repeats). More repeats let a smaller gain count.

    Noise comes from the dedicated noise run (5 posts x 5 runs) when given, else from the new run's own repeats.
    """
    new_posts, base_posts = ({result.slug for result in run.results} for run in (new, baseline))
    if new_posts != base_posts:
        raise ValueError(f"the runs score different posts, so their means cannot be compared: {sorted(new_posts ^ base_posts)}")
    if new.judge_model != baseline.judge_model:
        raise ValueError(f"the runs use different judges: {new.judge_model} and {baseline.judge_model}")
    if changed := [name for name in new.judges.keys() & baseline.judges.keys() if new.judges[name] != baseline.judges[name]]:
        raise ValueError(f"the prompt of {sorted(changed)} changed between the runs: score the baseline again, its drafts are cached")
    new_stats, base_stats = summarize(new), summarize(baseline)
    noise_stats = summarize(noise) if noise else new_stats
    spread = NOISE_FACTOR * math.sqrt(1 / new.repeats + 1 / baseline.repeats)
    comparisons = []
    for key in sorted(new_stats.keys() & base_stats.keys()):
        delta = new_stats[key].mean - base_stats[key].mean
        key_noise = noise_stats[key].noise if key in noise_stats else None
        needed = None if key_noise is None else key_noise * spread
        comparisons.append(
            Comparison(
                key=key,
                baseline=base_stats[key].mean,
                new=new_stats[key].mean,
                delta=delta,
                noise=key_noise,
                needed=needed,
                beats_noise=None if needed is None else delta > needed,
            )
        )
    return comparisons


def load_run(path: Path) -> RunResult:
    path = path / RESULT_FILE if path.is_dir() else path
    return RunResult.model_validate_json(path.read_text(encoding="utf-8"))


def format_summary(stats: dict[str, Stat]) -> str:
    lines = ["| Metric | Mean | Noise (sd) | Samples |", "| --- | --- | --- | --- |"]
    lines += [f"| {k} | {s.mean:.3f} | {'n/a' if s.noise is None else f'{s.noise:.3f}'} | {s.samples} |" for k, s in stats.items()]
    return "\n".join(lines)


def format_comparison(rows: list[Comparison]) -> str:
    lines = ["| Metric | Baseline | New | Delta | Noise | Needed | Beats noise |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        noise, needed = ("n/a" if value is None else f"{value:.3f}" for value in (r.noise, r.needed))
        verdict = "n/a" if r.beats_noise is None else ("yes" if r.beats_noise else "no")
        if r.key.split(".")[0] in REPORTED_ONLY:
            verdict = "reported only"
        lines.append(f"| {r.key} | {r.baseline:.3f} | {r.new:.3f} | {r.delta:+.3f} | {noise} | {needed} | {verdict} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.run", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Generate and judge the selected samples.")
    run_p.add_argument("--name", required=True, help="Run name; output goes to <out>/<name>/.")
    run_p.add_argument("--split", choices=["few_shot", "validation", "test"], default="test")
    run_p.add_argument("--noise-subset", action="store_true", help="Only the 5 noise-subset posts.")
    run_p.add_argument("--posts", nargs="+", metavar="SLUG", help="Only these posts. Several processes can fill one run this way.")
    run_p.add_argument("--include-reserved", action="store_true", help="Also score the 2 posts Brown uses as style examples.")
    run_p.add_argument("--include-sealed", action="store_true", help="Also score the 10 sealed posts. Only for the final confirmation.")
    run_p.add_argument("--repeats", type=int, default=1)
    run_p.add_argument("--generator", choices=["brown", "ground-truth"], default="brown")
    run_p.add_argument("--brown-config", default=DEFAULT_BROWN_CONFIG, help="Brown CONFIG_FILE, relative to packages/brown.")
    run_p.add_argument(
        "--judges",
        nargs="+",
        choices=(*ALL_JUDGES, NO_JUDGES),
        default=list(ALL_JUDGES),
        help="Judges to run, or `none` to generate drafts without running any judge.",
    )
    run_p.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    run_p.add_argument("--out", type=Path, default=DEFAULT_OUT)

    cmp_p = sub.add_parser("compare", help="Compare a run against a baseline using the measured noise.")
    cmp_p.add_argument("--new", type=Path, required=True)
    cmp_p.add_argument("--baseline", type=Path, required=True)
    cmp_p.add_argument("--noise", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.command == "compare":
        rows = compare(load_run(args.new), load_run(args.baseline), load_run(args.noise) if args.noise else None)
        print(format_comparison(rows))
        return 0

    if NO_JUDGES in args.judges:
        if len(args.judges) > 1:
            parser.error("--judges none cannot be combined with other judges")
        judge_names: list[str] = []
    else:
        judge_names = args.judges

    if judge_names and args.generator == "brown" and args.judge_model in writer_models(args.brown_config):
        parser.error(f"{args.judge_model} writes the drafts in {args.brown_config}: choose another --judge-model")
    samples = load_dataset(
        split=args.split, noise_subset=args.noise_subset, include_reserved=args.include_reserved, include_sealed=args.include_sealed
    )
    if args.posts:
        if unknown := set(args.posts) - {sample.slug for sample in samples}:
            parser.error(f"not in the selected samples: {sorted(unknown)}")
        samples = [sample for sample in samples if sample.slug in args.posts]
    generator = BrownGenerator(args.brown_config, run_name=args.name) if args.generator == "brown" else ground_truth_generator
    run = run_eval(
        args.name,
        samples,
        generator,
        build_judges(judge_names, args.judge_model),
        repeats=args.repeats,
        out_dir=args.out / args.name,
        generator_name=f"brown:{args.brown_config}" if args.generator == "brown" else args.generator,
        judge_model=f"{args.judge_model} + {WRITING_JUDGE_MODEL}" if judge_names else NO_JUDGES,
    )
    print(f"{len(samples)} samples x {args.repeats} repeats -> {args.out / args.name / RESULT_FILE}")
    if judge_names:
        print(format_summary(summarize(run)))
    else:
        print("Drafts generated without judges.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
