"""Tests for Nova Opik test isolation and OPIK_TRACK_DISABLE gating."""

import os
from types import SimpleNamespace
from unittest.mock import patch

import opik.config
from pydantic import SecretStr

from src.utils import opik_utils


def test_conftest_disables_opik_before_importing_opik(opik_imported_before_disable) -> None:
    assert opik_imported_before_disable is False
    assert os.environ.get("OPIK_TRACK_DISABLE") == "true"
    assert opik.config.OpikConfig().track_disable is True


def test_opik_helpers_stay_disabled_under_track_disable() -> None:
    fake_settings = SimpleNamespace(
        opik_api_key=SecretStr("fake-key"),
        opik_workspace="fake-workspace",
        opik_project_name="underdoc",
    )
    sentinel_client = object()

    with (
        patch.dict(os.environ, {"OPIK_TRACK_DISABLE": "true"}),
        patch.object(opik_utils, "settings", fake_settings),
        patch.object(opik_utils.opik, "configure") as configure_mock,
    ):
        assert opik_utils.is_opik_enabled() is False
        assert opik_utils.configure_opik() is False
        configure_mock.assert_not_called()
        assert opik_utils.track_genai_client(sentinel_client) is sentinel_client
        assert opik_utils.track_openai_client(sentinel_client) is sentinel_client
