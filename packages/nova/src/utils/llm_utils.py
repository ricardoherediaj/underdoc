"""LLM utilities for creating and managing chat models."""

import logging
import uuid
from typing import Optional, Type

from langchain.chat_models import init_chat_model
from langchain.chat_models.base import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from ..config.settings import settings
from .opik_utils import TrackedLangChainModel, is_opik_enabled, track_langchain_model

logger = logging.getLogger(__name__)

# OpenCode Go is an OpenAI-compatible gateway shared with Brown, so one
# OPENCODE_API_KEY covers research and writing.
OPENCODE_GO_PREFIX = "opencode_go:"
OPENCODE_GO_BASE_URL = "https://opencode.ai/zen/go/v1"
# Go's terms ask clients to identify with their own user agent (never impersonate OpenCode).
OPENCODE_GO_USER_AGENT = "underdoc-nova/0.1"
# Go requires a stable `x-opencode-session` header for routing and prompt caching; one per process.
OPENCODE_GO_SESSION_ID = f"underdoc-nova-{uuid.uuid4()}"


class FunctionCallingChatOpenAI(ChatOpenAI):
    """ChatOpenAI whose `with_structured_output` defaults to tool calling.

    Some OpenCode Go models (e.g. DeepSeek) reject `response_format` json_schema but
    support tool calling, so structured output goes through tools by default.
    """

    def with_structured_output(self, schema=None, *, method=None, **kwargs):
        return super().with_structured_output(schema, method=method or "function_calling", **kwargs)


def _get_opencode_go_model(model_id: str, schema: Optional[Type[BaseModel]] = None) -> BaseChatModel:
    """Build a chat model for an ``opencode_go:<model>`` id against the OpenCode Go gateway."""
    if not settings.opencode_api_key:
        msg = "OPENCODE_API_KEY environment variable not set (required for 'opencode_go:' models)."
        logger.error(msg)
        raise RuntimeError(msg)

    model = FunctionCallingChatOpenAI(
        model=model_id.removeprefix(OPENCODE_GO_PREFIX),
        base_url=OPENCODE_GO_BASE_URL,
        api_key=settings.opencode_api_key.get_secret_value(),
        default_headers={
            "User-Agent": OPENCODE_GO_USER_AGENT,
            "x-opencode-session": OPENCODE_GO_SESSION_ID,
        },
    )
    if schema is not None:
        model = model.with_structured_output(schema)
    return model



def get_chat_model(model_id: str, schema: Optional[Type[BaseModel]] = None) -> BaseChatModel | TrackedLangChainModel:
    """
    Initializes and returns a chat model from the centralized configuration.

    Model ids that start with ``opencode_go:`` are served by the OpenCode Go
    gateway; every other id is looked up in ``settings.llm_configs`` (Gemini,
    OpenAI, Perplexity).

    Args:
        model_id: The model identifier to use from llm_configs

    Returns:
        An instance of a LangChain chat model.
    """
    if model_id.startswith(OPENCODE_GO_PREFIX):
        model = _get_opencode_go_model(model_id, schema)
        return track_langchain_model(model, model_id) if is_opik_enabled() else model

    selected_model_config = settings.llm_configs[model_id]
    model_identifier = selected_model_config["identifier"]
    model_params = selected_model_config.get("params", {})
    api_key_env_var = selected_model_config.get("api_key_env_var")

    init_kwargs = model_params.copy()

    # Gemini 3.x uses thinking_level; Gemini 2.5 uses thinking_budget. They are mutually exclusive.
    if init_kwargs.get("thinking_budget") is not None and init_kwargs.get("thinking_level") is not None:
        raise ValueError(f"Model '{model_id}' sets both `thinking_budget` and `thinking_level`; they are mutually exclusive.")

    if api_key_env_var == "GOOGLE_API_KEY":
        # Gemini supports both the Gemini Developer API (API key) and Vertex AI
        # (Application Default Credentials); the settings decide which one is active.
        init_kwargs.update(settings.google_client_kwargs)
    elif api_key_env_var:
        # Get the appropriate API key based on the environment variable name
        api_key = None
        if api_key_env_var == "OPENAI_API_KEY" and settings.openai_api_key:
            api_key = settings.openai_api_key.get_secret_value()
        elif api_key_env_var == "PPLX_API_KEY" and settings.perplexity_api_key:
            api_key = settings.perplexity_api_key.get_secret_value()

        if not api_key:
            msg = f"{api_key_env_var} environment variable not set."
            logger.error(msg)
            raise RuntimeError(msg)
        init_kwargs["api_key"] = api_key

    model = init_chat_model(model_identifier, **init_kwargs)

    if schema is not None:
        model = model.with_structured_output(schema)

    # Apply Opik tracking if configured
    if is_opik_enabled():
        return track_langchain_model(model, model_id)

    return model
