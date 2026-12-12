"""s3-004: where the Substack session cookie comes from, tested with fakes (no real Chrome)."""

import sys
from http.cookiejar import Cookie, CookieJar
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from src.config.settings import settings
from src.utils.substack_session import read_chrome_session, resolve_session

CHROME_TOKEN = "s%3Afrom-chrome"
ENV_TOKEN = "s%3Afrom-env"


def jar(*cookies):
    result = CookieJar()
    for domain, name, value in cookies:
        result.set_cookie(
            Cookie(0, name, value, None, False, domain, True, domain.startswith("."), "/", True, True, None, False, None, None, {})
        )
    return result


@pytest.fixture
def fake_browser_cookie3(monkeypatch):
    calls = []

    def install(chrome):
        def recorded(domain_name=""):
            calls.append(domain_name)
            return chrome(domain_name)

        monkeypatch.setitem(sys.modules, "browser_cookie3", SimpleNamespace(chrome=recorded))
        return calls

    return install


@pytest.fixture
def publication(monkeypatch):
    monkeypatch.setattr(settings, "substack_publication_url", "https://example.substack.com")
    monkeypatch.setattr(settings, "substack_chrome_cookie", True)
    monkeypatch.setattr(settings, "substack_session_token", SecretStr(ENV_TOKEN))


def test_chrome_reader_returns_the_publication_cookie(fake_browser_cookie3):
    calls = fake_browser_cookie3(lambda domain: jar((".substack.com", "other", "x"), (".substack.com", "substack.sid", CHROME_TOKEN)))

    assert read_chrome_session("https://example.substack.com") == CHROME_TOKEN
    assert calls == ["example.substack.com"]


def test_chrome_reader_tries_substack_com_for_a_custom_domain(fake_browser_cookie3):
    calls = fake_browser_cookie3(lambda domain: jar((".substack.com", "substack.sid", CHROME_TOKEN)) if domain == "substack.com" else jar())

    assert read_chrome_session("https://www.example.com") == CHROME_TOKEN
    assert calls == ["www.example.com", "substack.com"]


def test_chrome_reader_returns_none_when_chrome_fails(fake_browser_cookie3, caplog):
    def no_chrome(domain):
        raise RuntimeError(f"no Chrome profile {CHROME_TOKEN}")

    fake_browser_cookie3(no_chrome)

    assert read_chrome_session("https://example.substack.com") is None
    assert CHROME_TOKEN not in caplog.text


def test_chrome_reader_returns_none_without_the_cookie(fake_browser_cookie3):
    fake_browser_cookie3(lambda domain: jar((".substack.com", "other", "x")))

    assert read_chrome_session("https://example.substack.com") is None


def test_chrome_cookie_wins_over_the_env_token(publication):
    session = resolve_session(lambda url: CHROME_TOKEN)

    assert session.source == "chrome"
    assert session.token == CHROME_TOKEN
    assert CHROME_TOKEN not in repr(session)


def test_missing_chrome_cookie_falls_back_to_the_env_token(publication):
    session = resolve_session(lambda url: None)

    assert session.source == "env"
    assert session.token == ENV_TOKEN


def test_chrome_lookup_can_be_turned_off(publication, monkeypatch):
    monkeypatch.setattr(settings, "substack_chrome_cookie", False)

    def must_not_run(url):
        raise AssertionError("Chrome must not be read")

    assert resolve_session(must_not_run).source == "env"


def test_no_chrome_cookie_and_no_env_token_means_no_session(publication, monkeypatch):
    monkeypatch.setattr(settings, "substack_session_token", None)

    assert resolve_session(lambda url: None) is None
