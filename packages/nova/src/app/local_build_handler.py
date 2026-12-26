"""Read what a local git repository says about its own build, with a source on every excerpt."""

import logging
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import List, NamedTuple, Tuple

from .github_handler import strip_base64_images

logger = logging.getLogger(__name__)

BUILD_LOG_DIR = "docs/build-log/"
MAX_CHARS = 65_000
MAX_COMMITS = 100
MAX_TREE_PATHS = 500


class Excerpt(NamedTuple):
    """Text copied from the repository and the place it was copied from."""

    text: str
    origin: str
    location: str
    sha: str

    def render(self) -> str:
        """Return the excerpt followed by its source line."""
        return f"{self.text}\n\n[source: {self.origin}{self.location} @ {self.sha}]\n\n"


class LocalBuild(NamedTuple):
    """A repository's build material, ready to be saved as a research source."""

    name: str
    markdown: str
    excerpts: int
    left_out: dict[str, int]


def read_local_build(repo_path: Path) -> LocalBuild:
    """
    Read the README, the build log and the git log of a repository at its current commit.

    Everything comes from git objects, never from the working folder, so untracked files
    (such as .env) and uncommitted edits cannot leak and every source can be looked up again.
    The text is copied, not summarised, so no model can add a claim the repository does not make.

    Args:
        repo_path: Root folder of the repository

    Returns:
        The build as markdown, with the number of excerpts left out per origin when it is too long

    Raises:
        ValueError: If the folder is not the root of a git repository with commits
    """
    try:
        # A folder inside a repository is refused: git would answer for the repository above it.
        if Path(_git(repo_path, "rev-parse", "--show-toplevel").strip()).resolve() != repo_path.resolve():
            raise ValueError("the folder is not the root of its repository")
        sha = _git(repo_path, "rev-parse", "--short", "--verify", "HEAD").strip()
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        raise ValueError(f"'{repo_path.name}' is not a git repository with commits") from e

    paths = [path for path in _git(repo_path, "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0") if path]
    documents = [path for path in paths if re.fullmatch(r"readme(\.\w+)?", path, re.IGNORECASE)]
    documents += [path for path in paths if path.startswith(BUILD_LOG_DIR) and path.endswith(".md")]

    name = _repo_name(repo_path)
    title = f"# Local build: {name}\n\n"
    document_excerpts = [excerpt for path in documents for excerpt in _split_document(_git(repo_path, "show", f"{sha}:{path}"), path, sha)]
    tree_excerpts = [] if documents else [_tree_excerpt(paths, sha)]

    # The git log is short and the build log can be long, so the git log gets its room first.
    budget = MAX_CHARS - len(title)
    left_out: Counter[str] = Counter()
    commit_excerpts = _commit_excerpts(repo_path, sha)
    commits, budget = _render_section("## Git log", commit_excerpts, budget, left_out)
    docs, budget = _render_section("## README and build log", document_excerpts, budget, left_out)
    tree, _ = _render_section("## File tree", tree_excerpts, budget, left_out)
    if left_out:
        logger.warning(f"Local build '{name}' is over {MAX_CHARS} characters, excerpts left out: {dict(left_out)}")

    kept = len(document_excerpts) + len(commit_excerpts) + len(tree_excerpts) - sum(left_out.values())
    return LocalBuild(name=name, markdown=(title + docs + commits + tree).strip(), excerpts=kept, left_out=dict(left_out))


def _git(repo_path: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo_path), *args], check=True, capture_output=True)
    return result.stdout.decode("utf-8", errors="replace")


def _repo_name(repo_path: Path) -> str:
    """Name the repository after its remote, because a worktree folder can be called anything."""
    try:
        # Only the last part of the URL is kept: the rest can hold a token.
        remote = _git(repo_path, "remote", "get-url", "origin").strip().rstrip("/")
    except subprocess.CalledProcessError:
        return repo_path.resolve().name
    return re.split(r"[/:]", remote)[-1].removesuffix(".git") or repo_path.resolve().name


def _split_document(content: str, path: str, sha: str) -> List[Excerpt]:
    """Split a document on blank lines, keeping headings with their text and code blocks whole."""
    lines = [line.rstrip("\r") for line in content.split("\n")]
    excerpts: List[Excerpt] = []
    start: int | None = None
    fence = ""

    for index, line in enumerate([*lines, ""]):
        marker = re.match(r"\s*(`{3,}|~{3,})", line)
        if marker and not fence:
            fence = marker[1]
        elif marker and marker[1].startswith(fence):
            fence = ""

        if line.strip():
            start = index if start is None else start
            continue
        at_end = index == len(lines)
        if start is None or (not at_end and (fence or lines[index - 1].startswith("#"))):
            continue
        text = "\n".join(lines[start:index]).rstrip()
        end = start + text.count("\n") + 1
        excerpts.append(Excerpt(strip_base64_images(text), path, f":{start + 1}-{end}", sha))
        start = None

    return excerpts


def _commit_excerpts(repo_path: Path, sha: str) -> List[Excerpt]:
    # The author stays, so imported commits are not credited to someone else. Emails and bodies do not.
    log = _git(repo_path, "log", f"--max-count={MAX_COMMITS}", "--no-merges", "--date=short", "--format=%h%x00%ad%x00%an%x00%s", sha)
    commits = [line.split("\0", 3) for line in log.split("\n") if line]
    return [Excerpt(f"- {date}, {author}: {subject}", "git log", "", commit) for commit, date, author, subject in commits]


def _tree_excerpt(paths: List[str], sha: str) -> Excerpt:
    shown = [f"- {path}" for path in paths[:MAX_TREE_PATHS]]
    if len(paths) > MAX_TREE_PATHS:
        shown.append(f"- and {len(paths) - MAX_TREE_PATHS} more files")
    return Excerpt("\n".join(shown), "file tree", "", sha)


def _render_section(heading: str, excerpts: List[Excerpt], budget: int, left_out: Counter[str]) -> Tuple[str, int]:
    """Render the excerpts that fit in the budget and count the ones that do not."""
    section = f"{heading}\n\n"
    if not excerpts or len(section) > budget:
        left_out.update(excerpt.origin for excerpt in excerpts)
        return "", budget
    for excerpt in excerpts:
        rendered = excerpt.render()
        if len(section) + len(rendered) > budget:
            left_out[excerpt.origin] += 1
        else:
            section += rendered
    return section, budget - len(section)
