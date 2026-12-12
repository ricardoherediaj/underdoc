"""Tests for model selection: Gemini stays the default, OpenCode Go is optional."""

import os
import unittest
from unittest.mock import patch

from src.config.settings import Settings
from src.models.query_models import GeneratedQueries
from src.utils.llm_utils import (
    OPENCODE_GO_BASE_URL,
    OPENCODE_GO_PREFIX,
    OPENCODE_GO_USER_AGENT,
    FunctionCallingChatOpenAI,
    get_chat_model,
)


def make_settings(**env_overrides) -> Settings:
    """Build Settings from explicit values only, ignoring .env and the process environment."""
    with patch.dict(os.environ, {}, clear=True):
        return Settings(_env_file=None, **env_overrides)


class OpenCodeGoModelTests(unittest.TestCase):
    def test_opencode_go_route_builds_chat_model_against_gateway(self) -> None:
        settings = make_settings(OPENCODE_API_KEY="test-key")
        with (
            patch("src.utils.llm_utils.settings", settings),
            patch("src.utils.llm_utils.is_opik_enabled", return_value=False),
            patch("src.utils.llm_utils.init_chat_model") as init_mock,
        ):
            model = get_chat_model(f"{OPENCODE_GO_PREFIX}deepseek-v4-pro")

        init_mock.assert_not_called()
        self.assertIsInstance(model, FunctionCallingChatOpenAI)
        self.assertEqual(model.model_name, "deepseek-v4-pro")
        self.assertEqual(model.openai_api_base, OPENCODE_GO_BASE_URL)
        self.assertEqual(model.openai_api_key.get_secret_value(), "test-key")
        self.assertEqual(model.default_headers["User-Agent"], OPENCODE_GO_USER_AGENT)
        self.assertTrue(model.default_headers["x-opencode-session"].startswith("underdoc-nova-"))

    def test_opencode_go_missing_key_raises(self) -> None:
        settings = make_settings()
        with patch("src.utils.llm_utils.settings", settings):
            with self.assertRaisesRegex(RuntimeError, "OPENCODE_API_KEY"):
                get_chat_model(f"{OPENCODE_GO_PREFIX}deepseek-v4-pro")

    def test_model_selection_comes_from_environment(self) -> None:
        with patch.dict(os.environ, {"QUERY_GENERATION_MODEL": f"{OPENCODE_GO_PREFIX}deepseek-v4-pro"}, clear=True):
            settings = Settings(_env_file=None, OPENCODE_API_KEY="test-key")

        with (
            patch("src.utils.llm_utils.settings", settings),
            patch("src.utils.llm_utils.is_opik_enabled", return_value=False),
        ):
            model = get_chat_model(settings.query_generation_model)

        self.assertIsInstance(model, FunctionCallingChatOpenAI)
        self.assertEqual(model.model_name, "deepseek-v4-pro")

    def test_opencode_go_structured_output_defaults_to_function_calling(self) -> None:
        settings = make_settings(OPENCODE_API_KEY="test-key")
        with (
            patch("src.utils.llm_utils.settings", settings),
            patch("src.utils.llm_utils.ChatOpenAI.with_structured_output") as structured,
        ):
            get_chat_model(f"{OPENCODE_GO_PREFIX}deepseek-v4-pro", GeneratedQueries)

        structured.assert_called_once_with(GeneratedQueries, method="function_calling")

    def test_opencode_key_is_masked_in_settings_repr(self) -> None:
        settings = make_settings(OPENCODE_API_KEY="super-secret-value")
        self.assertNotIn("super-secret-value", repr(settings))


class GeminiStillSelectableTests(unittest.TestCase):
    def test_gemini_route_still_uses_the_registry(self) -> None:
        settings = make_settings(GOOGLE_API_KEY="test-key")
        with patch("src.utils.llm_utils.settings", settings), patch("src.utils.llm_utils.init_chat_model") as init_mock:
            get_chat_model("gemini-3.7-flash")

        model_identifier, kwargs = init_mock.call_args
        self.assertEqual(model_identifier[0], "google_genai:gemini-3.7-flash")
        self.assertEqual(kwargs["api_key"], "test-key")
        self.assertNotIn("vertexai", kwargs)

    def test_perplexity_route_still_uses_the_registry(self) -> None:
        settings = make_settings(PPLX_API_KEY="pplx-key")
        with patch("src.utils.llm_utils.settings", settings), patch("src.utils.llm_utils.init_chat_model") as init_mock:
            get_chat_model("perplexity")

        model_identifier, kwargs = init_mock.call_args
        self.assertEqual(model_identifier[0], "perplexity:sonar-pro")
        self.assertEqual(kwargs["api_key"], "pplx-key")


if __name__ == "__main__":
    unittest.main()
