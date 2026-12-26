"""Tests for the local build reader: every excerpt must cite where it came from."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastmcp import Client, FastMCP

from src.app.local_build_handler import read_local_build
from src.config.settings import Settings
from src.db.models import GitHubIngest
from src.routers.tools import register_mcp_tools
from src.tools.process_local_build_tool import process_local_build_tool

ARTICLE_ID = "d2719c4d-9a31-4e39-bb41-1baf9b9e97d7"

README = """# Fixture

Fixture turns notes into posts.

## Run

```bash
make run

make test
```

- It has two commands.
- It needs Python.
"""

ADR = """# 0001: Use Postgres

SQLite locked under two writers, so I moved to Postgres.

The move took 3 hours.
"""

SOURCE_LINE = re.compile(r"^\[source: (?P<ref>.+) @ (?P<sha>[0-9a-f]{7,})\]$")
FILE_REF = re.compile(r"^(?P<path>.+):(?P<start>\d+)-(?P<end>\d+)$")


def git(repo: Path, *args: str) -> str:
    """Run git in a fixture repo, away from the developer's own git configuration."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    identity = ["-c", "user.name=Ada", "-c", "user.email=ada@example.com"]
    return subprocess.run(["git", "-C", str(repo), *identity, *args], env=env, check=True, capture_output=True, text=True).stdout


def make_repo(root: Path, files: dict[str, str], name: str = "fixture") -> Path:
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for path, content in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(content, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "feat: first version", "-m", "Body with ada@example.com")
    return repo


def split_excerpts(markdown: str) -> tuple[list[tuple[str, str]], str]:
    """Return the (text, source) pairs of a build and whatever text is left without a source."""
    excerpts, pending = [], []
    for line in markdown.splitlines():
        match = SOURCE_LINE.match(line)
        if match:
            excerpts.append(("\n".join(pending).strip(), match["ref"]))
            pending = []
        # The reader's own section titles make no claim about the build.
        elif not line.startswith("# Local build: ") and line not in ("## README and build log", "## Git log", "## File tree"):
            pending.append(line)
    return excerpts, "\n".join(pending).strip()


class RepoTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()


class ReadLocalBuildTests(RepoTestCase):
    def test_every_excerpt_cites_the_lines_it_came_from(self) -> None:
        repo = make_repo(self.root, {"README.md": README, "docs/build-log/0001-db.md": ADR, "docs/other.md": "Not a build log."})

        excerpts, unsourced = split_excerpts(read_local_build(repo).markdown)

        self.assertEqual(unsourced, "")
        cited_paths = set()
        for text, ref in excerpts:
            match = FILE_REF.match(ref)
            if not match:
                continue
            cited_paths.add(match["path"])
            lines = (repo / match["path"]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(text, "\n".join(lines[int(match["start"]) - 1 : int(match["end"])]))
        self.assertEqual(cited_paths, {"README.md", "docs/build-log/0001-db.md"})

    def test_no_line_of_the_documents_is_lost(self) -> None:
        repo = make_repo(self.root, {"README.md": README, "docs/build-log/0001-db.md": ADR})

        markdown = read_local_build(repo).markdown

        for line in (README + ADR).splitlines():
            self.assertIn(line, markdown.splitlines())

    def test_a_code_block_with_a_blank_line_stays_in_one_excerpt(self) -> None:
        repo = make_repo(self.root, {"README.md": README})

        excerpts, _ = split_excerpts(read_local_build(repo).markdown)

        self.assertIn(("## Run\n\n```bash\nmake run\n\nmake test\n```", "README.md:5-11"), excerpts)

    def test_commits_carry_their_hash_date_and_author_but_no_email(self) -> None:
        repo = make_repo(self.root, {"README.md": README})
        commit = git(repo, "log", "-1", "--format=%h %ad", "--date=short").strip()
        sha, date = commit.split()

        markdown = read_local_build(repo).markdown

        self.assertIn(f"- {date}, Ada: feat: first version\n\n[source: git log @ {sha}]", markdown)
        self.assertNotIn("ada@example.com", markdown)

    def test_only_committed_files_are_read(self) -> None:
        repo = make_repo(self.root, {"README.md": README, "docs/build-log/0001-db.md": ADR})
        (repo / "README.md").write_text("uncommitted edit", encoding="utf-8")
        (repo / "docs/build-log/private.md").write_text("untracked note", encoding="utf-8")
        (repo / ".env").write_text("API_KEY=hunter2", encoding="utf-8")

        markdown = read_local_build(repo).markdown

        for private in ("uncommitted edit", "untracked note", "hunter2"):
            self.assertNotIn(private, markdown)

    def test_the_tree_is_used_only_when_there_are_no_docs(self) -> None:
        without_docs = make_repo(self.root, {"src/main.py": "SECRET = 1", "Makefile": "run:"}, "bare")
        with_docs = make_repo(self.root, {"README.md": README, "src/main.py": "SECRET = 1"}, "documented")

        bare, unsourced = split_excerpts(read_local_build(without_docs).markdown)

        self.assertEqual(unsourced, "")
        self.assertIn(("- Makefile\n- src/main.py", "file tree"), bare)
        self.assertNotIn("src/main.py", read_local_build(with_docs).markdown)

    def test_a_long_build_drops_whole_excerpts_and_says_which(self) -> None:
        long_log = "\n\n".join(f"Paragraph {number} " + "x" * 80 for number in range(100))
        repo = make_repo(self.root, {"README.md": README, "docs/build-log/0001-long.md": long_log})

        with patch("src.app.local_build_handler.MAX_CHARS", 3_000):
            build = read_local_build(repo)

        self.assertLessEqual(len(build.markdown), 3_000)
        self.assertGreater(build.left_out["docs/build-log/0001-long.md"], 0)
        self.assertIn("feat: first version", build.markdown)
        self.assertEqual(split_excerpts(build.markdown)[1], "")

    def test_base64_images_are_removed(self) -> None:
        repo = make_repo(self.root, {"README.md": f"Logo ![x](data:image/png;base64,{'A' * 200}) here."})

        self.assertIn("Logo [... base64 image removed ...] here.", read_local_build(repo).markdown)

    def test_the_name_comes_from_the_remote_without_its_credentials(self) -> None:
        repo = make_repo(self.root, {"README.md": README}, "some-worktree")
        git(repo, "remote", "add", "origin", "https://user:token123@github.com/ada/notes.git")

        build = read_local_build(repo)

        self.assertEqual(build.name, "notes")
        self.assertNotIn("token123", build.markdown)
        self.assertNotIn(str(self.root), build.markdown)

    def test_a_folder_that_is_not_a_repo_or_has_no_commits_is_refused(self) -> None:
        plain, empty = self.root / "plain", self.root / "empty"
        plain.mkdir()
        empty.mkdir()
        git(empty, "init", "-q")

        for folder in (plain, empty, self.root / "missing"):
            with self.subTest(folder=folder.name), self.assertRaisesRegex(ValueError, "not a git repository with commits"):
                read_local_build(folder)


class ProcessLocalBuildToolTests(RepoTestCase, unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.session = MagicMock()
        self.session.get = AsyncMock(return_value=SimpleNamespace(user_id="ada"))
        self.session.execute = AsyncMock()
        self.session.commit = AsyncMock()
        self.session.rollback = AsyncMock()
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.session)
        context.__aexit__ = AsyncMock(return_value=False)
        factory = AsyncMock(return_value=MagicMock(return_value=context))
        self.enterContext(patch("src.tools.process_local_build_tool.get_async_session_factory", new=factory))
        self.allow(self.root)

    def allow(self, root: Path | None) -> None:
        self.enterContext(patch("src.tools.process_local_build_tool.settings.local_build_root", root))

    async def test_the_build_is_saved_where_the_research_file_reads_it(self) -> None:
        repo = make_repo(self.root, {"README.md": README})

        result = await process_local_build_tool(ARTICLE_ID, str(repo))

        saved = self.session.add.call_args.args[0]
        self.assertIsInstance(saved, GitHubIngest)
        self.assertEqual((saved.user_id, str(saved.article_guideline_id)), ("ada", ARTICLE_ID))
        self.assertEqual(saved.github_url, "local build: fixture")
        self.assertIn("[source: README.md:1-3 @ ", saved.gitingest_result)
        self.session.commit.assert_awaited_once()
        self.assertEqual((result["status"], result["excerpts_left_out"]), ("success", {}))

    async def test_a_second_run_replaces_the_first(self) -> None:
        repo = make_repo(self.root, {"README.md": README})

        await process_local_build_tool(ARTICLE_ID, str(repo))

        statement = str(self.session.execute.await_args.args[0])
        self.assertTrue(statement.startswith("DELETE FROM github_ingests"), statement)
        self.assertIn("article_guideline_id", statement)
        self.assertIn("github_url", statement)

    async def test_it_is_off_until_a_root_folder_is_set(self) -> None:
        repo = make_repo(self.root, {"README.md": README})
        self.allow(None)

        with self.assertRaisesRegex(ValueError, "LOCAL_BUILD_ROOT"):
            await process_local_build_tool(ARTICLE_ID, str(repo))
        self.session.add.assert_not_called()

    def test_an_empty_root_setting_keeps_it_off(self) -> None:
        with patch.dict(os.environ, {"LOCAL_BUILD_ROOT": ""}):
            self.assertIsNone(Settings(_env_file=None).local_build_root)

    async def test_repos_outside_the_root_folder_are_refused(self) -> None:
        outside = make_repo(self.root, {"README.md": README}, "outside")
        allowed = self.root / "allowed"
        allowed.mkdir()
        (allowed / "link").symlink_to(outside)
        self.allow(allowed)

        for path in (outside, allowed / ".." / "outside", allowed / "link"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "outside LOCAL_BUILD_ROOT"):
                await process_local_build_tool(ARTICLE_ID, str(path))
        self.session.add.assert_not_called()

    async def test_a_folder_inside_a_repo_above_the_root_is_refused(self) -> None:
        repo = make_repo(self.root, {"README.md": README, "inner/file.txt": "x"})
        self.allow(repo / "inner")

        with self.assertRaisesRegex(ValueError, "not a git repository with commits"):
            await process_local_build_tool(ARTICLE_ID, str(repo / "inner"))

    async def test_unknown_articles_are_refused(self) -> None:
        repo = make_repo(self.root, {"README.md": README})
        self.session.get.return_value = None

        with self.assertRaisesRegex(ValueError, "not found in database"):
            await process_local_build_tool(ARTICLE_ID, str(repo))

    async def test_the_server_offers_the_tool(self) -> None:
        server = FastMCP("test")
        register_mcp_tools(server)

        async with Client(server) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}

        self.assertEqual(set(tools["process_local_build"].input_schema["required"]), {"article_guideline_id", "repo_path"})


if __name__ == "__main__":
    unittest.main()
