"""Draft generators: the system under evaluation, treated as a black box from brief to Markdown draft."""

import asyncio
import contextlib
import os
import tempfile
import uuid
from pathlib import Path
from typing import Protocol

from evals.dataset import Sample
from evals.judges import BROWN_DIR, DEFAULT_BROWN_CONFIG, use_brown_config


class Generator(Protocol):
    def __call__(self, sample: Sample) -> str: ...


def ground_truth_generator(sample: Sample) -> str:
    """Return the published post: the ceiling a judge should score near 1, and a judge sanity check."""
    return sample.ground_truth


def _config_labels(config_file: str | None) -> tuple[str, str]:
    """Return `(config_name, relative_config_path)` without leaking host-specific absolute paths."""
    raw = config_file or os.environ.get("CONFIG_FILE") or DEFAULT_BROWN_CONFIG
    path = Path(raw)
    if path.is_absolute():
        try:
            rel = path.resolve().relative_to(BROWN_DIR.resolve()).as_posix()
        except ValueError:
            rel = path.name
    else:
        rel = path.as_posix()
    return Path(rel).stem, rel


class BrownGenerator:
    """Run Brown's generate-article workflow on the sample's brief and research."""

    def __init__(self, config_file: str | None = None, run_name: str | None = None) -> None:
        self.config_file = config_file
        self.run_name = run_name
        use_brown_config(config_file)

    def __call__(self, sample: Sample) -> str:
        use_brown_config(self.config_file)
        config_name, config_file_rel = _config_labels(self.config_file)
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(BROWN_DIR):
            # Brown reads its config when it is imported, and the paths in it are relative to packages/brown.
            from brown.builders import build_short_term_memory
            from brown.config import get_settings
            from brown.config_app import get_app_config
            from brown.observability import tracing
            from brown.workflows import build_generate_article_workflow
            from langchain_core.runnables.config import RunnableConfig

            target_config = Path(os.environ["CONFIG_FILE"]).resolve()
            if get_settings().CONFIG_FILE.resolve() != target_config:
                get_settings.cache_clear()
                get_app_config.cache_clear()

            work_dir = Path(tmp)
            (work_dir / "article_guideline.md").write_text(sample.guideline, encoding="utf-8")
            (work_dir / "research.md").write_text(sample.research, encoding="utf-8")

            async def run() -> None:
                settings = get_settings()
                app_config = get_app_config()
                thread_id = str(uuid.uuid4())
                writer_model = tracing.resolve_writer_model(app_config, settings)
                tags = [
                    "evals",
                    "generate",
                    f"post:{sample.slug}",
                    f"config:{config_name}",
                    f"model:{writer_model}",
                ]
                metadata = {
                    "source": "evals",
                    "post": sample.slug,
                    "config": config_name,
                    "config_file": config_file_rel,
                    "writer_model": writer_model,
                }
                if self.run_name:
                    tags.append(f"run:{self.run_name}")
                    metadata["eval_run"] = self.run_name

                tracer = tracing.build_handler(thread_id, tags=tags, metadata=metadata)
                runnable_config = RunnableConfig(
                    configurable={"thread_id": thread_id},
                    callbacks=[tracer] if tracer is not None else [],
                )
                try:
                    async with build_short_term_memory(app_config) as checkpointer:
                        workflow = build_generate_article_workflow(checkpointer=checkpointer)
                        await workflow.ainvoke({"dir_path": work_dir}, runnable_config)
                finally:
                    tracing.flush_handler(tracer)

            asyncio.run(run())
            return (work_dir / "article.md").read_text(encoding="utf-8")
