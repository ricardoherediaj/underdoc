"""Load the 26-post offline eval dataset.

Labels (bucket, split, noise subset) live in `evals/dataset.json`. The published post is the ground
truth and is read from `voice/corpus/`, the one canonical copy of the corpus. The brief and the
research dossier each sample starts from are read from Brown's Underdoc dataset, where S1 wrote them.

Those briefs are short on purpose and hold none of the author's facts. In real use Ricardo is interviewed first, so a post
with a file in `evals/notes/` gets those notes appended to its brief. They were taken from the published post and
reworded, so the writer gets the facts without the phrasing.
"""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

REPO_ROOT = Path(__file__).resolve().parents[1]
LABELS_FILE = Path(__file__).with_name("dataset.json")
CORPUS_DIR = REPO_ROOT / "voice" / "corpus"
NOTES_DIR = Path(__file__).with_name("notes")
BRIEFS_DIR = REPO_ROOT / "packages" / "brown" / "inputs" / "evals" / "underdoc_dataset" / "data"

Bucket = Literal["builds", "explainers", "bridge", "field-notes"]
Split = Literal["few_shot", "validation", "test"]

_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)


class SampleLabel(BaseModel):
    slug: str
    bucket: Bucket
    split: Split
    noise_subset: bool = False
    # True when research.md is a real dossier; UserIntent's research anchoring only applies then.
    has_research: bool = False
    # Used as Brown style examples at generation time, so scoring them would leak.
    reserved: bool = False
    # Kept for one final confirmation. Tuning on these posts would make that confirmation worthless.
    sealed: bool = False


class Sample(SampleLabel):
    guideline: str
    research: str
    ground_truth: str
    # True when the brief carries the author's own facts. Without them a fact check has nothing to check against.
    has_notes: bool = False


def load_labels(labels_file: Path = LABELS_FILE) -> list[SampleLabel]:
    return [SampleLabel.model_validate(item) for item in json.loads(labels_file.read_text(encoding="utf-8"))]


def load_dataset(
    split: Split | None = None,
    noise_subset: bool = False,
    include_reserved: bool = False,
    include_sealed: bool = False,
    labels_file: Path = LABELS_FILE,
    corpus_dir: Path = CORPUS_DIR,
    briefs_dir: Path = BRIEFS_DIR,
    notes_dir: Path = NOTES_DIR,
) -> list[Sample]:
    """Return the samples matching the filters, in label-file order.

    Raises:
        FileNotFoundError: if a labeled post has no corpus file or no brief.
    """
    samples = []
    for label in load_labels(labels_file):
        if split and label.split != split:
            continue
        if noise_subset and not label.noise_subset:
            continue
        if label.reserved and not include_reserved:
            continue
        if label.sealed and not include_sealed:
            continue
        brief_dir = briefs_dir / label.slug
        guideline = (brief_dir / "article_guideline.md").read_text(encoding="utf-8")
        notes = notes_dir / f"{label.slug}.md"
        if notes.exists():
            guideline = f"{guideline.rstrip()}\n\n## Author notes\n\n{notes.read_text(encoding='utf-8')}"
        samples.append(
            Sample(
                **label.model_dump(),
                guideline=guideline,
                has_notes=notes.exists(),
                research=(brief_dir / "research.md").read_text(encoding="utf-8"),
                ground_truth=_FRONTMATTER.sub("", (corpus_dir / f"{label.slug}.md").read_text(encoding="utf-8"), count=1),
            )
        )
    return samples
