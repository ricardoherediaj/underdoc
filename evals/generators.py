"""Draft generators: the system under evaluation, treated as a black box from brief to Markdown draft."""

import asyncio
import contextlib
import tempfile
import uuid
from pathlib import Path
from typing import Protocol

from evals.dataset import Sample
from evals.judges import BROWN_DIR, use_brown_config


class Generator(Protocol):
    def __call__(self, sample: Sample) -> str: ...


def ground_truth_generator(sample: Sample) -> str:
    """Return the published post: the ceiling a judge should score near 1, and a judge sanity check."""
    return sample.ground_truth


class BrownGenerator:
    """Run Brown's generate-article workflow on the sample's brief and research."""

    def __init__(self, config_file: str | None = None) -> None:
        use_brown_config(config_file)

    def __call__(self, sample: Sample) -> str:
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(BROWN_DIR):
            # Brown reads its config when it is imported, and the paths in it are relative to packages/brown.
            from brown.builders import build_short_term_memory
            from brown.config_app import get_app_config
            from brown.workflows import build_generate_article_workflow
            from langchain_core.runnables.config import RunnableConfig

            work_dir = Path(tmp)
            (work_dir / "article_guideline.md").write_text(sample.guideline, encoding="utf-8")
            (work_dir / "research.md").write_text(sample.research, encoding="utf-8")

            async def run() -> None:
                async with build_short_term_memory(get_app_config()) as checkpointer:
                    workflow = build_generate_article_workflow(checkpointer=checkpointer)
                    await workflow.ainvoke({"dir_path": work_dir}, RunnableConfig(configurable={"thread_id": str(uuid.uuid4())}))

            asyncio.run(run())
            return (work_dir / "article.md").read_text(encoding="utf-8")
