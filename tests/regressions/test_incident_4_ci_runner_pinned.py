"""Incident 4 (docs/incidents.md): every CI job failed when ubuntu-latest moved to Ubuntu 26.04.

actions/setup-python has no Python 3.14.0 build for 26.04. Bad code: `.github/workflows/ci.yml` at 9e5577d
(`runs-on: ubuntu-latest`). Fixed in #6 (48116f3), which pinned ubuntu-24.04.
"""

import re
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
# A pinned GitHub-hosted image names its version: ubuntu-24.04, macos-15, windows-2025.
PINNED = re.compile(r"^(ubuntu-\d+\.\d+|macos-\d+(-\w+)?|windows-\d{4})$")


def runners(job: dict) -> list[str]:
    runs_on = job.get("runs-on")
    if isinstance(runs_on, dict):
        runs_on = runs_on.get("labels", runs_on.get("group"))
    return [str(label) for label in (runs_on if isinstance(runs_on, list) else [runs_on])]


def test_incident_4_every_ci_job_runs_on_a_pinned_runner():
    files = sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])
    assert files, f"no workflow files under {WORKFLOWS}"

    unpinned = [
        f"{path.name}:{name} runs-on {label}"
        for path in files
        for name, job in (yaml.safe_load(path.read_text()).get("jobs") or {}).items()
        if "uses" not in job  # a reusable-workflow call has no runner of its own
        for label in runners(job)
        if not PINNED.match(label)
    ]

    assert not unpinned, "pin these runners to a versioned image: " + "; ".join(unpinned)
