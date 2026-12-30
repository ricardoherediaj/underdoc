"""Check that hidden eval data does not leak into voice rules, profiles or judge prompts.

The test and validation briefs, research dossiers and author notes (plus any golden
fixtures under evals/ or packages/brown/inputs/evals/) must not be copied into
voice/skill/, packages/brown/inputs/profiles/underdoc/, or the judge prompt files.
Published posts are the voice corpus and are quoted in the voice rules on purpose, so
article_ground_truth.md is not treated as a hidden source.

Texts are compared as normalized word 8-grams, so case, punctuation, markdown and
line wrapping do not hide a copied passage.

Exit codes: 0 when clean, 1 when any shared 8-gram is found.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
NGRAM_SIZE = 8
EVAL_SPLITS = {"test", "validation"}

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_FIXTURE_SUFFIXES = {".md", ".txt", ".json", ".jsonl"}


@dataclass(frozen=True)
class EvalSource:
    name: str
    text: str


@dataclass(frozen=True)
class Leak:
    target: str
    source: str
    snippet: str
    words: int


def words(text: str) -> list[str]:
    """Lowercase word tokens; curly apostrophes normalized so contractions match."""
    return _WORD.findall(text.lower().replace("\u2019", "'").replace("\u2018", "'"))


def load_eval_sources(root: Path = REPO_ROOT) -> list[EvalSource]:
    """Return the hidden test/validation inputs and any golden fixtures."""
    sources: list[EvalSource] = []
    seen: set[Path] = set()

    labels_path = root / "evals" / "dataset.json"
    labels = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.is_file() else []
    for label in labels:
        if not isinstance(label, dict) or label.get("split") not in EVAL_SPLITS:
            continue
        slug = label.get("slug")
        if not isinstance(slug, str) or not slug:
            continue
        brief_dir = root / "packages" / "brown" / "inputs" / "evals" / "underdoc_dataset" / "data" / slug
        candidates = [
            (f"eval:{label['split']}:{slug}/article_guideline.md", brief_dir / "article_guideline.md"),
            (f"eval:{label['split']}:{slug}/research.md", brief_dir / "research.md"),
            (f"eval:{label['split']}:{slug}/notes.md", root / "evals" / "notes" / f"{slug}.md"),
        ]
        for name, path in candidates:
            if path.is_file():
                sources.append(EvalSource(name, path.read_text(encoding="utf-8")))
                seen.add(path.resolve())

    for base in (root / "evals", root / "packages" / "brown" / "inputs" / "evals"):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in _FIXTURE_SUFFIXES:
                continue
            rel = path.relative_to(root).as_posix().lower()
            if "golden" not in path.name.lower() and "/fixtures/" not in rel and "/testdata/" not in rel:
                continue
            if path.resolve() in seen:
                continue
            sources.append(EvalSource(f"fixture:{path.relative_to(root).as_posix()}", path.read_text(encoding="utf-8")))
            seen.add(path.resolve())
    return sources


def target_files(root: Path = REPO_ROOT) -> list[Path]:
    """Voice rules, Underdoc profiles and judge prompt files that must stay clean."""
    targets: list[Path] = []
    for directory in (
        root / "voice" / "skill",
        root / "packages" / "brown" / "inputs" / "profiles" / "underdoc",
    ):
        if directory.is_dir():
            targets.extend(sorted(path for path in directory.rglob("*") if path.is_file() and path.suffix.lower() in {".md", ".txt"}))
    judge_files = [root / "evals" / "facts.py", root / "evals" / "likeness.py"]
    metrics = root / "packages" / "brown" / "src" / "brown" / "evals" / "metrics"
    if metrics.is_dir():
        judge_files.extend(sorted(metrics.glob("*/prompts.py")))
    targets.extend(path for path in judge_files if path.is_file())
    return targets


def find_leaks(root: Path = REPO_ROOT, ngram_size: int = NGRAM_SIZE) -> list[Leak]:
    """Return every contiguous snippet in a target that shares an n-gram with a source."""
    sources = load_eval_sources(root)
    index: dict[tuple[str, ...], str] = {}
    for source in sources:
        tokens = words(source.text)
        for i in range(len(tokens) - ngram_size + 1):
            index.setdefault(tuple(tokens[i : i + ngram_size]), source.name)

    leaks: list[Leak] = []
    for path in target_files(root):
        try:
            name = path.relative_to(root).as_posix()
        except ValueError:
            name = str(path)
        tokens = words(path.read_text(encoding="utf-8", errors="replace"))
        run_source: str | None = None
        run_start = run_end = 0
        for i in range(len(tokens) - ngram_size + 1):
            source_name = index.get(tuple(tokens[i : i + ngram_size]))
            if source_name is not None and source_name == run_source and i <= run_end:
                run_end = i + ngram_size
                continue
            if run_source is not None:
                leaks.append(Leak(name, run_source, " ".join(tokens[run_start:run_end]), run_end - run_start))
                run_source = None
            if source_name is not None:
                run_source, run_start, run_end = source_name, i, i + ngram_size
        if run_source is not None:
            leaks.append(Leak(name, run_source, " ".join(tokens[run_start:run_end]), run_end - run_start))
    return leaks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that hidden eval data does not leak into voice rules, profiles or judge prompts.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Repository root (default: this repo).")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    sources = load_eval_sources(root)
    targets = target_files(root)
    leaks = find_leaks(root)
    if leaks:
        print(f"FAIL eval leakage: {len(leaks)} snippet(s) shared with eval data")
        for leak in leaks[:20]:
            print(f'  {leak.target} <- {leak.source}: "{leak.snippet}" ({leak.words} words)')
        if len(leaks) > 20:
            print(f"  ... and {len(leaks) - 20} more")
        return 1
    print(f"OK no eval leakage: {len(sources)} eval sources checked against {len(targets)} target files (min {NGRAM_SIZE}-word match)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
