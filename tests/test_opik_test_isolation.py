"""Verify local test runs disable Opik before `opik` is imported across root, Brown, and Nova."""

import os
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _env_with_opik_enabled_and_no_disable() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "OPIK_TRACK_DISABLE"}
    env["OPIK_ENABLED"] = "true"
    env["OPIK_API_KEY"] = "fake-test-key"
    env["OPIK_WORKSPACE"] = "fake-workspace"
    env["OPIK_PROJECT_NAME"] = "underdoc"
    return env


def test_root_conftest_disables_opik_before_import(opik_imported_before_disable):
    assert opik_imported_before_disable is False
    assert os.environ.get("OPIK_TRACK_DISABLE") == "true"
    if find_spec("opik") is not None:
        import opik.config

        assert opik.config.OpikConfig().track_disable is True


def test_init_sh_exports_opik_track_disable_before_pytest():
    text = (REPO_ROOT / "init.sh").read_text(encoding="utf-8")
    disable_pos = text.find("export OPIK_TRACK_DISABLE=true")
    pytest_pos = text.find("pytest")
    assert disable_pos != -1
    assert disable_pos < pytest_pos


@pytest.mark.skipif(find_spec("opik") is None, reason="needs opik installed via uv sync --all-packages")
@pytest.mark.parametrize(
    ("cwd", "nodeid"),
    [
        (REPO_ROOT, "tests/test_opik_test_isolation.py::test_root_conftest_disables_opik_before_import"),
        (
            REPO_ROOT / "packages" / "brown",
            "tests/brown/observability/test_opik_isolation.py::test_conftest_disables_opik_before_importing_opik",
        ),
        (REPO_ROOT / "packages" / "nova", "tests/test_opik_utils.py::test_conftest_disables_opik_before_importing_opik"),
    ],
)
def test_direct_pytest_disables_opik_before_import_in_all_packages(cwd: Path, nodeid: str):
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", nodeid],
        cwd=cwd,
        env=_env_with_opik_enabled_and_no_disable(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, f"pytest failed in {cwd}:\n{done.stdout}\n{done.stderr}"
