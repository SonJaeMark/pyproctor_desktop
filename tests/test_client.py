import json

import httpx
import pytest

from app.api.client import ApiClient
from app.api.errors import ApiError, SessionExpired
from app.security.token_store import TokenStore


def make_client(handler):
    return ApiClient(
        "https://gateway.test",
        token_store=TokenStore(persist=False),
        transport=httpx.MockTransport(handler),
    )


def test_login_returns_profile_and_sends_bearer():
    seen = {}

    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"role": "INSTRUCTOR", "fullName": "Ian"})

    user = make_client(handler).login("i@x.com", "pw")
    assert user["role"] == "INSTRUCTOR"
    assert seen["auth"] == "Bearer a1"


def test_wrong_password_is_api_error_not_session_expired():
    client = make_client(lambda r: httpx.Response(401, json={"error": "Invalid credentials"}))
    with pytest.raises(ApiError) as exc:
        client.login("i@x.com", "bad")
    assert not isinstance(exc.value, SessionExpired)
    assert exc.value.message == "Invalid credentials"


def test_expired_access_token_is_refreshed_once_and_retried():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "ADMIN"})
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(200, json={"accessToken": "a2"})
        if request.headers["authorization"] == "Bearer a1":
            return httpx.Response(401, json={"error": "Unauthorized"})
        return httpx.Response(200, json=[{"examId": "exm_1"}])

    client = make_client(handler)
    client.login("a@x.com", "pw")
    assert client.list_exams() == [{"examId": "exm_1"}]
    assert calls.count("/api/v1/auth/refresh") == 1


def test_failed_refresh_raises_session_expired():
    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "ADMIN"})
        return httpx.Response(401, json={"error": "Unauthorized"})

    client = make_client(handler)
    client.login("a@x.com", "pw")
    with pytest.raises(SessionExpired):
        client.list_exams()


def test_network_failure_becomes_api_error():
    def handler(request):
        raise httpx.ConnectError("boom")

    with pytest.raises(ApiError):
        make_client(handler).login("a@x.com", "pw")


def _admin_handler(extra):
    def handler(request):
        path = request.url.path
        if path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        if path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "ADMIN"})
        return extra(request)

    return handler


def test_register_user_posts_payload_with_admin_bearer():
    seen = {}

    def extra(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(201, json={"userId": "usr_1", "fullName": "Juan Dela Cruz"})

    client = make_client(_admin_handler(extra))
    client.login("admin@ntc.edu.ph", "pw")
    out = client.register_user({"role": "INSTRUCTOR", "email": "j@ntc.edu.ph"})
    assert out["userId"] == "usr_1"
    assert seen["auth"] == "Bearer a1"
    assert seen["body"]["role"] == "INSTRUCTOR"


def test_set_exam_status_and_list_wrapping():
    seen = {}

    def extra(request):
        if request.method == "PATCH":
            seen["path"] = request.url.path
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"examId": "exm_1", "status": "APPROVED"})
        return httpx.Response(200, json={"results": [{"examId": "exm_1"}]})

    client = make_client(_admin_handler(extra))
    client.login("admin@ntc.edu.ph", "pw")
    client.set_exam_status("exm_1", "APPROVED")
    assert seen["path"] == "/api/v1/exams/exm_1/status"
    assert seen["body"] == {"status": "APPROVED"}
    assert client.list_exams_for_review() == [{"examId": "exm_1"}]
