"""Startup validation of the slop gate.

An enabled slop gate that cannot run (no harness path, or a path without `checks/check.py`) must
fail when the graph is built, before any node runs, instead of after the writer already ran.
"""

from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from brown.config_app import SlopGateConfig
from brown.entities.exceptions import InvalidConfigurationException
from brown.workflows import generate_article


@pytest.fixture(autouse=True)
def no_harness_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the developer's UNDERDOC_HARNESS_PATH out of these tests."""
    monkeypatch.delenv("UNDERDOC_HARNESS_PATH", raising=False)


def _inject_config(monkeypatch: pytest.MonkeyPatch, *, enabled: bool, harness_path: str | None) -> None:
    config = SimpleNamespace(slop_gate=SlopGateConfig(enabled=enabled, harness_path=harness_path))
    monkeypatch.setattr(generate_article, "app_config", config)


@pytest.mark.parametrize("harness_path", [None, ""])
def test_gate_enabled_without_a_harness_path_fails_when_the_graph_is_built(
    monkeypatch: pytest.MonkeyPatch, harness_path: str | None
) -> None:
    _inject_config(monkeypatch, enabled=True, harness_path=harness_path)

    with pytest.raises(InvalidConfigurationException, match="harness path"):
        generate_article.build_generate_article_workflow(checkpointer=InMemorySaver())


def test_gate_enabled_without_check_py_fails_when_the_graph_is_built(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    _inject_config(monkeypatch, enabled=True, harness_path=str(tmp_path))

    with pytest.raises(InvalidConfigurationException, match="checks/check.py"):
        generate_article.build_generate_article_workflow(checkpointer=InMemorySaver())


def test_gate_disabled_builds_the_graph_normally(monkeypatch: pytest.MonkeyPatch) -> None:
    _inject_config(monkeypatch, enabled=False, harness_path=None)

    workflow = generate_article.build_generate_article_workflow(checkpointer=InMemorySaver())

    assert workflow is not None
