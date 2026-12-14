import json

import httpx
import pytest

from app.api.client import ApiClient
from app.api.errors import ApiError, SessionExpired
from app.security import token_store
from app.security.token_store import TokenStore
from app.ui.change_password import failure_message, validate

PATH = "/api/v1/auth/change-password"
NEW_PAIR = {"accessToken": "a2", "refreshToken": "r2"}


def signed_in(handler, store=None):
    store = store or TokenStore(persist=False)
    store.save("a1", "r1")
    client = ApiClient("https://gateway.test", store, httpx.MockTransport(handler))
    return client, store


def test_sends_documented_body_and_replaces_both_tokens():
    def handler(request):
        assert (request.method, request.url.path) == ("POST", PATH)
        assert request.headers["authorization"] == "Bearer a1"
        assert json.loads(request.content) == {
            "currentPassword": "oldpass123",
            "newPassword": "newpass456",
        }
        return httpx.Response(200, json=NEW_PAIR)

    client, store = signed_in(handler)
    client.change_password("oldpass123", "newpass456")
    assert (store.access_token, store.refresh_token) == ("a2", "r2")


def test_wrong_current_password_keeps_the_session():
    client, store = signed_in(
        lambda r: httpx.Response(403, json={"error": "Current password is incorrect"})
    )
    with pytest.raises(ApiError) as exc:
        client.change_password("bad", "newpass456")
    assert failure_message(exc.value) == "Current password is incorrect"
    assert store.refresh_token == "r1"


def test_401_refreshes_once_then_retries():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json={"accessToken": "fresh"})
        if request.headers["authorization"] == "Bearer a1":
            return httpx.Response(401, json={"error": "Unauthorized"})
        return httpx.Response(200, json=NEW_PAIR)

    client, _ = signed_in(handler)
    client.change_password("oldpass123", "newpass456")
    assert calls == [PATH, "/api/v1/auth/refresh", PATH]


def test_failed_refresh_means_sign_in_again():
    client, _ = signed_in(lambda r: httpx.Response(401, json={"error": "Unauthorized"}))
    with pytest.raises(SessionExpired):
        client.change_password("oldpass123", "newpass456")


def test_429_reports_retry_after():
    client, _ = signed_in(
        lambda r: httpx.Response(429, headers={"Retry-After": "60"}, json={"error": "Too many"})
    )
    with pytest.raises(ApiError) as exc:
        client.change_password("oldpass123", "newpass456")
    assert exc.value.retry_after == 60
    assert "60 seconds" in failure_message(exc.value)


def test_504_is_reported_as_unknown_outcome():
    assert "may or may not" in failure_message(ApiError("timed out", 504))


@pytest.mark.parametrize("remember", [True, False])
def test_new_refresh_token_follows_keep_me_signed_in(monkeypatch, remember):
    vault = {}
    monkeypatch.setattr(token_store.keyring, "set_password", lambda s, k, v: vault.update({k: v}))
    store = TokenStore()
    store.save("a1", "r1", remember)
    store.replace("a2", "r2")
    assert vault == ({"refresh_token": "r2"} if remember else {})


def test_form_rules():
    assert validate("oldpass123", "newpass456", "newpass456") is None
    assert "all three" in validate("", "newpass456", "newpass456")
    assert "at least 8" in validate("oldpass123", "short", "short")
    assert "different" in validate("oldpass123", "oldpass123", "oldpass123")
    assert "match" in validate("oldpass123", "newpass456", "newpass457")
