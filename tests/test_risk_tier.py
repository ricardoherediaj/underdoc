import pytest
from risk_tier import classify, classify_path


@pytest.mark.parametrize(
    "paths",
    [
        ["README.md", "docs/assets/underdoc-architecture.png", "docs/assets/underdoc-architecture.svg"],
        ["progress.md", "feature_list.json"],
        ["docs/harness.md", "docs/assets/underdoc.css", "specs/underdoc-architecture.json"],
    ],
)
def test_docs_and_images_are_low(paths):
    assert classify(paths)[0] == "low"


@pytest.mark.parametrize(
    "paths",
    [
        ["README.md", "src/server.py"],
        ["docs/harness.md", "uv.lock"],
        ["README.md", "packages/brown/README.md"],
        ["voice/skill/rules.md"],
        ["Dockerfile"],
        [".mcp.json", "README.md"],
    ],
)
def test_any_high_path_makes_the_pr_high(paths):
    assert classify(paths)[0] == "high"


def test_tier_config_and_workflows_are_always_high():
    assert classify(["scripts/risk_tier.py"])[0] == "high"
    assert classify([".github/workflows/ci.yml", "README.md"])[0] == "high"
    assert classify([".github/pull_request_template.md"])[0] == "high"


def test_deploy_and_substack_docs_are_high():
    assert classify_path("docs/runbooks/cloud-run-deploy.md")[0] == "high"
    assert classify_path("docs/runbooks/substack-cookie.md")[0] == "high"
    assert classify_path("docs/deploy/notes.md")[0] == "high"


def test_unknown_paths_and_empty_prs_are_high():
    assert classify_path(".atl/skill-registry.cache.json") == ("high", "(no pattern: default high)")
    assert classify([]) == ("high", [])


def test_rows_name_the_matched_pattern():
    _, rows = classify(["README.md", "src/server.py"])
    assert rows == [("README.md", "low", "**/*.md"), ("src/server.py", "high", "src/**")]


@pytest.mark.parametrize(
    "path", ["AGENTS.md", "CLAUDE.md", "docs/AGENTS.md", ".agents/skills/pr-review/SKILL.md", ".claude/skills/pr-review"]
)
def test_agent_rule_files_are_high(path):
    assert classify_path(path)[0] == "high"
    assert classify([path, "README.md"])[0] == "high"
