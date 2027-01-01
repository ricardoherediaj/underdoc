import os
from pathlib import Path
from typing import Any

from loguru import logger

from brown.config import Settings, get_settings
from brown.config_app import AppConfig, get_app_config
from brown.models.get_model import LOCAL_OPENAI_PREFIX

_TRUTHY = frozenset({"1", "true", "t", "yes", "y", "on"})
_FALSY = frozenset({"0", "false", "f", "no", "n", "off"})


def is_tracking_disabled() -> bool:
    """Return True when Opik tracking is explicitly disabled via OPIK_TRACK_DISABLE."""
    return os.environ.get("OPIK_TRACK_DISABLE", "").strip().lower() in _TRUTHY


def is_configured(settings: Settings | None = None) -> bool:
    """Return True when Opik is enabled and has credentials (API key or self-hosted URL) plus a project name."""
    if is_tracking_disabled():
        return False
    env_enabled = os.environ.get("OPIK_ENABLED", "").strip().lower()
    if env_enabled in _FALSY:
        return False

    current = settings or get_settings()
    if env_enabled not in _TRUTHY and "OPIK_ENABLED" in current.model_fields_set and not current.OPIK_ENABLED:
        return False

    api_key = os.environ.get("OPIK_API_KEY") or (current.OPIK_API_KEY.get_secret_value() if current.OPIK_API_KEY else "")
    url_override = os.environ.get("OPIK_URL_OVERRIDE", "")
    project_name = os.environ.get("OPIK_PROJECT_NAME") or current.OPIK_PROJECT_NAME
    return bool((api_key.strip() or url_override.strip()) and (project_name or "").strip())


def resolve_model_name(model_id: str, settings: Settings | None = None) -> str:
    """Resolve `local_openai:*` placeholders to the real served LOCAL_LLM_MODEL."""
    if model_id.startswith(LOCAL_OPENAI_PREFIX):
        current = settings or get_settings()
        local_model = (os.environ.get("LOCAL_LLM_MODEL") or current.LOCAL_LLM_MODEL or "").strip()
        if local_model:
            return local_model
    return model_id


def resolve_writer_model(app_config: AppConfig | None = None, settings: Settings | None = None) -> str:
    """Return the resolved model ID that writes the article in `app_config`."""
    cfg = app_config or get_app_config()
    node = cfg.nodes.get("write_article")
    if node is None:
        return "unknown"
    raw = node.model_id.value if hasattr(node.model_id, "value") else str(node.model_id)
    return resolve_model_name(raw, settings)


def _resolve_config_models(data: Any, settings: Settings) -> Any:
    if isinstance(data, dict):
        return {
            key: (
                resolve_model_name(value, settings)
                if key == "model_id" and isinstance(value, str)
                else _resolve_config_models(value, settings)
            )
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [_resolve_config_models(item, settings) for item in data]
    return data


def _create_opik_tracer(*, tags: list[str] | None, thread_id: str, metadata: dict[str, Any], project_name: str) -> Any:
    from opik.integrations.langchain import OpikTracer

    return OpikTracer(
        tags=tags,
        thread_id=thread_id,
        metadata=metadata,
        project_name=project_name,
    )


def _relative_config_path(config_path: Path) -> str:
    try:
        return config_path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return config_path.name


def build_handler(
    thread_id: str,
    tags: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Any | None:
    """Build an Opik LangChain tracer when Opik is configured, else return None.

    Never raises: missing credentials or an Opik initialization failure logs a warning and returns None
    so article generation still succeeds.
    """
    settings = get_settings()
    if not is_configured(settings):
        return None

    project_name = (os.environ.get("OPIK_PROJECT_NAME") or settings.OPIK_PROJECT_NAME).strip()
    if settings.OPIK_API_KEY and not os.environ.get("OPIK_API_KEY"):
        os.environ["OPIK_API_KEY"] = settings.OPIK_API_KEY.get_secret_value()
    if settings.OPIK_WORKSPACE and not os.environ.get("OPIK_WORKSPACE"):
        os.environ["OPIK_WORKSPACE"] = settings.OPIK_WORKSPACE

    try:
        app_config = get_app_config()
        resolved_dump = _resolve_config_models(app_config.model_dump(mode="json"), settings)
        merged_metadata: dict[str, Any] = {
            "config_file": _relative_config_path(settings.CONFIG_FILE),
            "writer_model": resolve_writer_model(app_config, settings),
            **resolved_dump,
            **(metadata or {}),
        }
        return _create_opik_tracer(
            tags=tags,
            thread_id=thread_id,
            metadata=merged_metadata,
            project_name=project_name,
        )
    except Exception as exc:
        logger.warning("Opik tracer unavailable; continuing without tracing: {}", exc)
        return None


def flush_handler(handler: Any | None) -> None:
    """Flush pending traces from `handler` before the process exits, swallowing Opik errors."""
    if handler is None:
        return
    try:
        flush = getattr(handler, "flush", None)
        if callable(flush):
            flush()
    except Exception as exc:
        logger.warning("Failed to flush Opik tracer: {}", exc)
