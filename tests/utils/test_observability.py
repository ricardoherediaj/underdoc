"""Opik tracing for the server (s3-006): off without keys, spans around the prompt and tools with them."""

import asyncio
import sys
from types import SimpleNamespace

from src.config.settings import Settings, settings
from src.utils import observability


class RecordingSpan:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        self.log.append("enter")
        return self

    def __exit__(self, *exc):
        self.log.append("exit")
        return False


def test_configure_opik_is_off_without_keys(monkeypatch):
    monkeypatch.setattr(observability, "_configured", True)
    config = Settings(OPIK_API_KEY=None, OPIK_WORKSPACE=None)
    assert observability.configure_opik(config) is False
    assert observability._configured is False


def test_configure_opik_sends_the_project_name(monkeypatch):
    calls = {}
    fake = SimpleNamespace(configure=lambda **kwargs: calls.update(kwargs))
    monkeypatch.setitem(sys.modules, "opik", fake)
    monkeypatch.setattr(observability, "_configured", False)
    config = Settings(OPIK_API_KEY="test-key", OPIK_WORKSPACE="test-workspace", OPIK_PROJECT_NAME="underdoc")
    assert observability.configure_opik(config) is True
    assert calls["workspace"] == "test-workspace"
    assert calls["project_name"] == "underdoc"
    assert observability._configured is True


def test_traced_is_a_no_op_when_off(monkeypatch):
    monkeypatch.setattr(observability, "_configured", False)

    @observability.traced("demo", span_type="tool")
    def add(n: int) -> int:
        return n + 1

    assert add(1) == 2


def test_traced_opens_a_span_per_call(monkeypatch):
    spans = []
    fake = SimpleNamespace(start_as_current_span=lambda **kwargs: (spans.append(kwargs), RecordingSpan([]))[1])
    monkeypatch.setitem(sys.modules, "opik", fake)
    monkeypatch.setattr(observability, "_configured", True)

    @observability.traced("approve_angle_and_structure", span_type="tool")
    def approve():
        return "approved"

    @observability.traced("post_angle_and_structure", span_type="general")
    async def prompt() -> str:
        return "context"

    assert approve() == "approved"
    assert asyncio.run(prompt()) == "context"
    assert [span["name"] for span in spans] == ["underdoc.approve_angle_and_structure", "underdoc.post_angle_and_structure"]
    assert [span["type"] for span in spans] == ["tool", "general"]
    assert all(span["project_name"] == settings.opik_project_name for span in spans)
    assert all("s3-006" in span["tags"] for span in spans)
