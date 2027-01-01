"""Root pytest configuration: disable Opik tracking before any test or package imports `opik`."""

import os
import sys

_OPIK_IMPORTED_BEFORE_DISABLE = "opik" in sys.modules
os.environ["OPIK_TRACK_DISABLE"] = "true"

import pytest


@pytest.fixture
def opik_imported_before_disable() -> bool:
    """Whether `opik` was already imported before conftest set OPIK_TRACK_DISABLE."""
    return _OPIK_IMPORTED_BEFORE_DISABLE
