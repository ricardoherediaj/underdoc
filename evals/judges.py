"""Pluggable LLM judges.

A judge is any object with a `name`, an `applies(sample)` check and a call that scores one draft and
returns a validated `JudgeVerdict`. The real judges wrap Brown's metrics (VoiceAdherence, FollowsGT,
UserIntent), which ask the judge model for binary 0/1 criteria per H2 section and aggregate them per
criterion. Tests plug in a fake judge with the same shape.
"""

import asyncio
import contextlib
import hashlib
import os
from typing import Any, Protocol

from pydantic import BaseModel, Field

from evals.dataset import REPO_ROOT, Sample

BROWN_DIR = REPO_ROOT / "packages" / "brown"
BROWN_METRICS = ("voice_adherence", "follows_gt", "user_intent")
METRICS_DIR = BROWN_DIR / "src" / "brown" / "evals" / "metrics"
DEFAULT_BROWN_CONFIG = "configs/underdoc-gemini.yaml"
# Not the writer of the default config: a model favors its own text.
DEFAULT_JUDGE_MODEL = "opencode_go:gpt-6-luna"


class CriterionScore(BaseModel):
    name: str
    score: float = Field(ge=0, le=1)
    reason: str = ""


class JudgeVerdict(BaseModel):
    metric: str
    criteria: list[CriterionScore] = Field(min_length=1)


def fingerprint(*parts: str) -> str:
    """A short id for what a judge asks. When it changes, the judge's cached scores no longer count."""
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:12]


class Judge(Protocol):
    name: str
    fingerprint: str

    def applies(self, sample: Sample) -> bool: ...

    def __call__(self, sample: Sample, draft: str) -> JudgeVerdict: ...


def use_brown_config(config_file: str | os.PathLike[str] | None = None) -> None:
    """Point Brown at a config before `import brown`, which loads it at import time.

    Brown's default `CONFIG_FILE` is relative to `packages/brown`, so from the repo root it must be made absolute.
    """
    config = config_file or os.environ.get("CONFIG_FILE") or DEFAULT_BROWN_CONFIG
    path = BROWN_DIR / config if not os.path.isabs(config) else config
    os.environ["CONFIG_FILE"] = str(path)
    os.environ.setdefault("UNDERDOC_HARNESS_PATH", str(REPO_ROOT / "voice"))  # the slop gate reads its rules there


def writer_models(config_file: str | None = None) -> set[str]:
    """Models that write or edit the draft in a Brown config."""
    import yaml

    nodes = yaml.safe_load((BROWN_DIR / (config_file or DEFAULT_BROWN_CONFIG)).read_text(encoding="utf-8"))["nodes"]
    return {nodes[name]["model_id"] for name in ("write_article", "edit_article") if name in nodes}


class BrownMetricJudge:
    """Adapter from one of Brown's Opik metrics to the `Judge` protocol."""

    def __init__(self, metric: str, judge_model: str = DEFAULT_JUDGE_MODEL) -> None:
        if metric not in BROWN_METRICS:
            raise ValueError(f"Unknown Brown metric `{metric}`; expected one of {BROWN_METRICS}")
        self.name = metric
        self.judge_model = judge_model
        # The prompt, its schema and its examples: read as files, so Brown is not imported for this.
        files = sorted(path for path in (METRICS_DIR / metric).rglob("*") if path.suffix in (".py", ".md"))
        self.fingerprint = fingerprint(*(path.read_text(encoding="utf-8") for path in files))
        self._metric: Any = None

    def applies(self, sample: Sample) -> bool:
        # Research anchoring is meaningless against a placeholder dossier.
        return self.name != "user_intent" or sample.has_research

    def load(self) -> Any:
        if self._metric is not None:
            return self._metric
        use_brown_config()
        with contextlib.chdir(BROWN_DIR):  # config paths are relative to packages/brown
            from brown.evals.metrics import build_evaluation_metrics
            from brown.models.config import ModelConfig
            from brown.models.get_model import SupportedModels

            model = SupportedModels(self.judge_model)
            config = (
                ModelConfig(temperature=0.0, thinking_level="high", include_thoughts=False, max_retries=3)
                if self.judge_model.startswith("google_genai:")
                else ModelConfig(temperature=0.0, max_retries=3)
            )
            [self._metric] = build_evaluation_metrics([self.name], model, config)
        return self._metric

    def __call__(self, sample: Sample, draft: str) -> JudgeVerdict:
        results = asyncio.run(
            self.load().ascore(
                output=draft,
                input=sample.guideline,
                context={"research": sample.research},
                expected_output=sample.ground_truth,
                reference=sample.ground_truth,
            )
        )
        results = results if isinstance(results, list) else [results]
        return JudgeVerdict(
            metric=self.name,
            criteria=[CriterionScore(name=r.name.removeprefix(f"{self.name}_"), score=r.value, reason=r.reason or "") for r in results],
        )
