"""Tests for Brown Opik tracing: gating, real local model metadata, flush, and graceful fallback."""

import os
from pathlib import Path

from brown.config import Settings, get_settings
from brown.config_app import get_app_config
from brown.observability import tracing


class _FakeTracer:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.flushed = False

    def flush(self) -> None:
        self.flushed = True


def test_is_configured_respects_track_disable_and_opik_enabled_false(monkeypatch):
    monkeypatch.setenv("OPIK_API_KEY", "fake-key")
    monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")

    monkeypatch.setenv("OPIK_TRACK_DISABLE", "true")
    assert tracing.is_configured() is False
    assert tracing.build_handler("thread-disabled") is None

    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.setenv("OPIK_ENABLED", "false")
    assert tracing.is_configured() is False
    assert tracing.build_handler("thread-off") is None


def test_is_configured_respects_opik_enabled_false_from_dotenv(monkeypatch, tmp_path):
    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.delenv("OPIK_ENABLED", raising=False)
    monkeypatch.delenv("OPIK_API_KEY", raising=False)
    monkeypatch.delenv("OPIK_URL_OVERRIDE", raising=False)
    monkeypatch.delenv("OPIK_PROJECT_NAME", raising=False)

    dotenv = tmp_path / ".env"
    dotenv.write_text("OPIK_ENABLED=false\nOPIK_API_KEY=dotenv-secret\nOPIK_PROJECT_NAME=underdoc\n", encoding="utf-8")
    dotenv_settings = Settings(_env_file=dotenv, CONFIG_FILE=Path("tests/fixtures/configs/mocked.yaml"))
    monkeypatch.setattr(tracing, "get_settings", lambda: dotenv_settings)
    monkeypatch.setattr(
        tracing,
        "_create_opik_tracer",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("tracer should not be created when .env sets OPIK_ENABLED=false")),
    )

    assert tracing.is_configured(dotenv_settings) is False
    assert tracing.build_handler("thread-dotenv-off") is None
    assert "OPIK_API_KEY" not in os.environ


def test_build_handler_passes_tags_metadata_project_and_resolves_local_model(monkeypatch):
    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.delenv("OPIK_ENABLED", raising=False)
    monkeypatch.setenv("OPIK_API_KEY", "fake-key")
    monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")
    monkeypatch.setenv("CONFIG_FILE", "configs/underdoc-local-openai.yaml")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "google/gemma-4-31b-it")
    get_settings.cache_clear()
    get_app_config.cache_clear()

    created: list[_FakeTracer] = []

    def fake_create(**kwargs):
        tracer = _FakeTracer(**kwargs)
        created.append(tracer)
        return tracer

    monkeypatch.setattr(tracing, "_create_opik_tracer", fake_create)

    handler = tracing.build_handler(
        "thread-123",
        tags=["evals", "post:my-slug"],
        metadata={"source": "evals", "post": "my-slug"},
    )

    assert handler is created[0]
    assert handler.kwargs["thread_id"] == "thread-123"
    assert handler.kwargs["project_name"] == "underdoc-experiments"
    assert handler.kwargs["tags"] == ["evals", "post:my-slug"]
    assert handler.kwargs["metadata"]["source"] == "evals"
    assert handler.kwargs["metadata"]["post"] == "my-slug"
    assert handler.kwargs["metadata"]["writer_model"] == "google/gemma-4-31b-it"
    assert handler.kwargs["metadata"]["nodes"]["write_article"]["model_id"] == "google/gemma-4-31b-it"
    assert handler.kwargs["metadata"]["config_file"] == "configs/underdoc-local-openai.yaml"


def test_build_handler_returns_none_without_credentials(monkeypatch):
    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.delenv("OPIK_API_KEY", raising=False)
    monkeypatch.delenv("OPIK_URL_OVERRIDE", raising=False)
    monkeypatch.delenv("OPIK_ENABLED", raising=False)

    clean_settings = Settings(_env_file=None, CONFIG_FILE=Path("tests/fixtures/configs/mocked.yaml"))
    monkeypatch.setattr(tracing, "get_settings", lambda: clean_settings)
    monkeypatch.setattr(
        tracing,
        "_create_opik_tracer",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("tracer should not be created")),
    )

    assert tracing.build_handler("thread-no-creds") is None


def test_build_handler_returns_none_when_opik_init_fails(monkeypatch):
    monkeypatch.delenv("OPIK_TRACK_DISABLE", raising=False)
    monkeypatch.delenv("OPIK_ENABLED", raising=False)
    monkeypatch.setenv("OPIK_API_KEY", "fake-key")
    monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc-experiments")

    def boom(**_kwargs):
        raise RuntimeError("opik unavailable")

    monkeypatch.setattr(tracing, "_create_opik_tracer", boom)

    assert tracing.build_handler("thread-fail") is None


def test_flush_handler_calls_flush_and_swallows_errors():
    tracer = _FakeTracer()
    tracing.flush_handler(tracer)
    assert tracer.flushed is True

    tracing.flush_handler(None)

    class _BrokenTracer:
        def flush(self) -> None:
            raise RuntimeError("network error")

    tracing.flush_handler(_BrokenTracer())
