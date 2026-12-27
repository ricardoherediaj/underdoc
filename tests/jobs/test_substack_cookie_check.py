"""s0-007: the Substack cookie check job, against a fake Substack server."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
from pydantic import SecretStr

from src.config.settings import settings
from src.jobs.substack_cookie_check import main

COOKIE = "secret-cookie-value"


@pytest.fixture
def substack(monkeypatch):
    """Configure credentials and answer the job's request with the given response; returns the requests made."""
    monkeypatch.setattr(settings, "substack_publication_url", "https://example.substack.com")
    monkeypatch.setattr(settings, "substack_user_id", "1")
    monkeypatch.setattr(settings, "substack_session_token", SecretStr(COOKIE))
    monkeypatch.setattr(settings, "substack_chrome_cookie", False)
    requests = []

    def answer(response):
        def get(url, **kwargs):
            requests.append((url, kwargs))
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(httpx, "get", get)
        return requests

    return answer


def test_a_valid_cookie_passes_with_one_read_only_call(substack, capsys):
    requests = substack(httpx.Response(200, json={"posts": [{"id": 1, "draft_title": "private title"}], "hasMore": True}))
    assert main() == 0
    out = capsys.readouterr().out
    assert out.startswith("OK substack cookie check")
    assert "private title" not in out
    [(url, kwargs)] = requests
    assert url == "https://example.substack.com/api/v1/drafts"
    assert COOKIE in kwargs["headers"]["Cookie"]


@pytest.mark.parametrize(
    "response", [httpx.Response(401), httpx.Response(403), httpx.Response(302, headers={"location": "https://substack.com/sign-in"})]
)
def test_a_rejected_cookie_fails_and_names_the_cookie_or_the_ip(substack, capsys, response):
    substack(response)
    assert main() == 1
    err = capsys.readouterr().err
    assert err.startswith("FAIL substack cookie check")
    assert "cookie was rejected or this IP is blocked" in err
    assert COOKIE not in err


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(502),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"error": "x"}),
        httpx.Response(200, json=[]),
        httpx.ConnectError("down"),
    ],
)
def test_other_failures_exit_non_zero_without_blaming_the_cookie(substack, capsys, response):
    substack(response)
    assert main() == 1
    err = capsys.readouterr().err
    assert err.startswith("FAIL substack cookie check")
    assert "cookie was rejected" not in err
    assert COOKIE not in err


def test_missing_credentials_fail_loudly(substack, monkeypatch, capsys):
    requests = substack(httpx.Response(200, json={"posts": []}))
    monkeypatch.setattr(settings, "substack_session_token", None)
    assert main() == 1
    assert "SUBSTACK_SESSION_TOKEN" in capsys.readouterr().err
    assert requests == []


@pytest.fixture
def local_server():
    """A real server that, like Substack, answers 400 unless the request filters by draft.

    It has to be real: httpx only checks header values once it is connected.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if "filter=draft" in self.path else 400)
            self.end_headers()
            self.wfile.write(b'{"posts": []}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize(("token", "code"), [(f"{COOKIE}\n", 0), (f"{COOKIE}\nX: 1", 1)])
def test_a_badly_stored_cookie_never_reaches_the_output(local_server, monkeypatch, capsys, token, code):
    """The real httpx client quotes an illegal header value, cookie included, in its error."""
    monkeypatch.setattr(settings, "substack_publication_url", local_server)
    monkeypatch.setattr(settings, "substack_user_id", "1")
    monkeypatch.setattr(settings, "substack_session_token", SecretStr(token))
    monkeypatch.setattr(settings, "substack_chrome_cookie", False)
    assert main() == code
    captured = capsys.readouterr()
    assert COOKIE not in captured.out + captured.err
