"""Tests verifying Brown disables Opik before importing `opik` during local pytest runs."""

import os

import opik.config

from brown.observability import opik_utils


def test_conftest_disables_opik_before_importing_opik(opik_imported_before_disable):
    assert opik_imported_before_disable is False
    assert os.environ.get("OPIK_TRACK_DISABLE") == "true"
    assert opik.config.OpikConfig().track_disable is True


def test_configure_skips_opik_when_track_disabled(monkeypatch):
    monkeypatch.setenv("OPIK_TRACK_DISABLE", "true")
    monkeypatch.setenv("OPIK_API_KEY", "fake-key")
    monkeypatch.setenv("OPIK_PROJECT_NAME", "underdoc")
    called = False

    def fail_configure(**_kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(opik_utils.opik, "configure", fail_configure)
    opik_utils.configure()
    assert called is False
