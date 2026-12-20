"""Opik tracing for the Underdoc MCP server (s3-006).

The server makes no LLM call of its own: the client LLM writes, the server loads the voice
context into the prompt, asks Ricardo for the approval and uploads the Substack draft. So the
traces here are spans around the prompt and the tools, in the same Opik project as Nova and
Brown, with the duration of each call readable in Opik.

Tracing is off unless OPIK_API_KEY and OPIK_WORKSPACE are set. Without them the decorator
returns the function unchanged, so tests and offline runs make no network call.
"""

from __future__ import annotations

import functools
import inspect
import logging
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from ..config.settings import Settings, settings

logger = logging.getLogger(__name__)

_configured = False


def configure_opik(config: Settings | None = None) -> bool:
    """Configure Opik for the server. Returns True when tracing is on."""
    global _configured
    config = config or settings
    if not (config.opik_api_key and config.opik_workspace):
        logger.info("Opik is off: OPIK_API_KEY and OPIK_WORKSPACE are not both set.")
        _configured = False
        return False
    os.environ["OPIK_PROJECT_NAME"] = config.opik_project_name
    try:
        import opik

        options = {
            "api_key": config.opik_api_key.get_secret_value(),
            "workspace": config.opik_workspace,
            "use_local": False,
            "force": True,
            "automatic_approvals": True,
            "project_name": config.opik_project_name,
        }
        opik.configure(**options)
    except Exception as error:  # noqa: BLE001 - a missing or broken Opik never stops the server
        logger.warning("Opik is not configured; the server runs untraced: %s", error)
        _configured = False
        return False
    _configured = True
    return True


def _span_name(name: str) -> str:
    return name if name.startswith("underdoc.") else f"underdoc.{name}"


def _run_tags(span_type: str) -> list[str]:
    tags = ["s3-006", span_type]
    run_tag = os.getenv("UNDERDOC_TRACE_RUN", "").strip()
    if run_tag:
        tags.append(run_tag)
    return tags


@contextmanager
def _span(name: str, span_type: str) -> Iterator[None]:
    import opik

    with opik.start_as_current_span(
        name=_span_name(name),
        type=span_type,
        project_name=settings.opik_project_name,
        tags=_run_tags(span_type),
        flush=True,
    ):
        yield


def traced(name: str, span_type: str = "tool") -> Callable:
    """Wrap a prompt or tool function in an Opik span when tracing is on."""

    def decorator(function: Callable) -> Callable:
        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def async_wrapper(*args, **kwargs):
                if not _configured:
                    return await function(*args, **kwargs)
                with _span(name, span_type):
                    return await function(*args, **kwargs)

            return async_wrapper

        @functools.wraps(function)
        def sync_wrapper(*args, **kwargs):
            if not _configured:
                return function(*args, **kwargs)
            with _span(name, span_type):
                return function(*args, **kwargs)

        return sync_wrapper

    return decorator
