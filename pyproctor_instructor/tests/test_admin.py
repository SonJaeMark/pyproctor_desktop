import httpx
import pytest

from app.admin_forms import register_payload
from app.api import admin_api as api

from .test_client import make_client

FORM = {
    "role": "Student",
    "firstName": "Jane",
    "lastName": "Doe",
    "password": "Pass123!",
    "yearLevel": "3",
    "program": "BSIT",
}


def test_student_payload():
    payload = register_payload(FORM)
    assert payload["role"] == "STUDENT"
    assert payload["yearLevel"] == 3


@pytest.mark.parametrize(
    "change", [{"firstName": " "}, {"password": ""}, {"yearLevel": "x"}, {"role": "Instructor"}]
)
def test_bad_account_is_rejected(change):
    with pytest.raises(ValueError):
        register_payload({**FORM, **change})


def test_admin_paths():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path))
        return httpx.Response(200, json={"accessToken": "a", "refreshToken": "r"})

    client = make_client(handler)
    client.login("a@x.com", "pw")
    seen.clear()
    api.register_user(client, {})
    api.set_user_active(client, "usr_1", False)
    api.decide_exam(client, "exm_1", "APPROVED")
    assert seen == [
        ("POST", "/api/v1/auth/register"),
        ("PATCH", "/api/v1/auth/users/usr_1"),
        ("PATCH", "/api/v1/exam/exm_1/approval"),
    ]
