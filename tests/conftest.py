import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


@pytest.fixture(autouse=True)
def no_real_chrome_cookies(monkeypatch):
    """Tests never read the developer's Chrome profile (and never trigger a Keychain prompt)."""
    monkeypatch.setattr("src.utils.substack_session.read_chrome_session", lambda publication_url: None)
