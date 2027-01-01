"""Tests for the generic local OpenAI-compatible provider in get_model."""

from pathlib import Path
from unittest.mock import patch

import pytest
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from brown.config import Settings
from brown.config_app import AppConfig
from brown.models.config import ModelConfig, SupportedModels
from brown.models.get_model import FunctionCallingChatOpenAI, get_model

CONFIGS_DIR = Path(__file__).parents[3] / "configs"


def make_settings(**overrides) -> Settings:
    with patch.dict("os.environ", {"CONFIG_FILE": "configs/debug.yaml"}, clear=True):
        return Settings(_env_file=None, **overrides)


def build_model(settings: Settings, config: ModelConfig | None = None) -> ChatOpenAI:
    with patch("brown.models.get_model.get_settings", return_value=settings):
        return get_model(SupportedModels.LOCAL_OPENAI_DEFAULT, config)


def test_local_openai_model_builds_offline() -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_API_KEY="injected-local-key",
        LOCAL_LLM_MODEL="qwen2.5-7b-instruct",
        LOCAL_LLM_TIMEOUT=123.5,
    )
    llm = build_model(settings)

    assert type(llm) is ChatOpenAI
    assert not isinstance(llm, FunctionCallingChatOpenAI)
    assert llm.model_name == "qwen2.5-7b-instruct"
    assert llm.openai_api_base == "http://localhost:8000/v1"
    assert llm.openai_api_key.get_secret_value() == "injected-local-key"
    assert llm.use_responses_api is False
    assert llm.request_timeout == 123.5


def test_local_openai_default_timeout_is_600_seconds() -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_MODEL="served-model",
    )
    llm = build_model(settings)
    assert llm.request_timeout == 600.0


def test_local_openai_timeout_none_omits_request_timeout() -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_MODEL="served-model",
        LOCAL_LLM_TIMEOUT=None,
    )
    llm = build_model(settings)
    assert llm.request_timeout is None


@pytest.mark.parametrize("api_key", [None, "", "   ", SecretStr("")])
def test_local_openai_api_key_falls_back_to_empty(api_key) -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_MODEL="served-model",
        LOCAL_LLM_API_KEY=api_key,
    )
    llm = build_model(settings)
    assert llm.openai_api_key.get_secret_value() == "EMPTY"


def test_local_openai_strips_gemini_keys_and_remaps_max_tokens() -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_MODEL="served-model",
    )
    config = ModelConfig(
        temperature=0.2,
        max_output_tokens=256,
        max_retries=2,
        thinking_level="high",
        response_modalities=["text"],
    )
    llm = build_model(settings, config)

    assert llm.max_tokens == 256
    assert llm.temperature == 0.2
    assert llm.max_retries == 2
    for gemini_key in ("thinking_level", "thinking_budget", "response_modalities"):
        assert not hasattr(llm, gemini_key)


@pytest.mark.parametrize(
    ("env_var", "missing_value", "other_env"),
    [
        ("LOCAL_LLM_BASE_URL", None, {"LOCAL_LLM_MODEL": "served-model"}),
        ("LOCAL_LLM_BASE_URL", "", {"LOCAL_LLM_MODEL": "served-model"}),
        ("LOCAL_LLM_BASE_URL", "   ", {"LOCAL_LLM_MODEL": "served-model"}),
        ("LOCAL_LLM_MODEL", None, {"LOCAL_LLM_BASE_URL": "http://localhost:8000/v1"}),
        ("LOCAL_LLM_MODEL", "", {"LOCAL_LLM_BASE_URL": "http://localhost:8000/v1"}),
        ("LOCAL_LLM_MODEL", "   ", {"LOCAL_LLM_BASE_URL": "http://localhost:8000/v1"}),
    ],
)
def test_local_openai_missing_env_var_raises(env_var, missing_value, other_env) -> None:
    settings = make_settings(**{env_var: missing_value, **other_env})
    with pytest.raises(ValueError, match=env_var):
        build_model(settings)


def test_local_openai_env_var_whitespace_is_stripped() -> None:
    settings = make_settings(
        LOCAL_LLM_BASE_URL="  http://localhost:8000/v1  ",
        LOCAL_LLM_MODEL="  served-model  ",
    )
    llm = build_model(settings)
    assert llm.openai_api_base == "http://localhost:8000/v1"
    assert llm.model_name == "served-model"


def test_local_llm_settings_are_optional_by_default() -> None:
    settings = make_settings()
    assert settings.LOCAL_LLM_BASE_URL is None
    assert settings.LOCAL_LLM_API_KEY is None
    assert settings.LOCAL_LLM_MODEL is None
    assert settings.LOCAL_LLM_TIMEOUT == 600.0


def test_local_openai_config_parses() -> None:
    app_config = AppConfig.from_yaml(CONFIGS_DIR / "underdoc-local-openai.yaml")

    assert app_config.slop_gate.enabled is True
    assert app_config.num_reviews == 3
    assert app_config.max_reviews_per_iteration == 3
    assert set(app_config.nodes) == {
        "generate_media_items",
        "write_article",
        "review_article",
        "edit_article",
        "review_selected_text",
        "edit_selected_text",
    }
    assert all(node.model_id == SupportedModels.LOCAL_OPENAI_DEFAULT for node in app_config.nodes.values())
    mermaid = app_config.nodes["generate_media_items"].tools["mermaid_diagram_generator"]
    assert mermaid.model_id == SupportedModels.LOCAL_OPENAI_DEFAULT
    assert app_config.context.profiles_uri == Path("inputs/profiles/underdoc")
    assert app_config.context.examples_uri == Path("inputs/examples/underdoc")
    assert app_config.context.character_profile == "ricardo_heredia.md"


def test_local_openai_config_bounds_output_tokens_and_retries_and_forwards_to_chat_openai() -> None:
    app_config = AppConfig.from_yaml(CONFIGS_DIR / "underdoc-local-openai.yaml")
    settings = make_settings(
        LOCAL_LLM_BASE_URL="http://localhost:8000/v1",
        LOCAL_LLM_MODEL="served-model",
    )

    expected_node_limits = {
        "generate_media_items": 1500,
        "write_article": 4096,
        "review_article": 1500,
        "edit_article": 4096,
        "review_selected_text": 1500,
        "edit_selected_text": 4096,
    }
    assert set(app_config.nodes) == set(expected_node_limits)

    for node_name, expected_tokens in expected_node_limits.items():
        node = app_config.nodes[node_name]
        assert node.config.max_output_tokens == expected_tokens
        assert node.config.max_retries == 2
        llm = build_model(settings, node.config)
        assert llm.max_tokens == expected_tokens
        assert llm.max_retries == 2

    mermaid_tool = app_config.nodes["generate_media_items"].tools["mermaid_diagram_generator"]
    assert mermaid_tool.config.max_output_tokens == 1024
    assert mermaid_tool.config.max_retries == 2
    mermaid_llm = build_model(settings, mermaid_tool.config)
    assert mermaid_llm.max_tokens == 1024
    assert mermaid_llm.max_retries == 2
