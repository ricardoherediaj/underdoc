"""Incident 5 (docs/incidents.md): Brown's slop gate could not run and the pipeline went on anyway.

With the gate enabled but no runnable `checks/check.py`, the graph built and the writer ran; the failure
only showed later, if at all. Bad code: `brown/builders.py` and `brown/workflows/*.py` at bae9376 (no
validation when the graph is built). Fixed in #15 (4a57e93).
"""

from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from brown.config_app import SlopGateConfig
from brown.workflows import edit_article, generate_article


@pytest.mark.parametrize("module, build", [(generate_article, "build_generate_article_workflow"), (edit_article, "build_edit_article_workflow")])
def test_incident_5_a_gate_that_cannot_run_stops_the_graph_from_building(monkeypatch, tmp_path, module, build) -> None:
    monkeypatch.delenv("UNDERDOC_HARNESS_PATH", raising=False)
    # Enabled, pointing at a folder with no checks/check.py: the gate cannot run.
    monkeypatch.setattr(module, "app_config", SimpleNamespace(slop_gate=SlopGateConfig(enabled=True, harness_path=str(tmp_path))))

    with pytest.raises(Exception, match="check.py"):
        getattr(module, build)(checkpointer=InMemorySaver())
