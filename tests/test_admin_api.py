#!/usr/bin/env python3
import json

import httpx

from app.api import admin_api
from tests.test_client import make_client


def _client(handler):
    def authenticated_handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "admin-token"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "ADMIN"})
        return handler(request)

    client = make_client(authenticated_handler)
    client.login("admin@ntc.edu.ph", "password")
    return client


def test_list_users_sends_filters_and_returns_paginated_response():
    seen = {}
    response_body = {"count": 42, "page": 2, "pageSize": 20, "results": []}

    def handler(request):
        seen["authorization"] = request.headers["authorization"]
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=response_body)

    result = admin_api.list_users(_client(handler), 2, "4240", "STUDENT", False)

    assert result == response_body
    assert seen == {
        "authorization": "Bearer admin-token",
        "params": {
            "page": "2",
            "pageSize": "20",
            "search": "4240",
            "role": "STUDENT",
            "isActive": "false",
        },
    }


def test_set_user_active_uses_status_endpoint_and_boolean_body():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["authorization"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"userId": "usr_1", "isActive": False})

    result = admin_api.set_user_active(_client(handler), "usr_1", False)

    assert result == {"userId": "usr_1", "isActive": False}
    assert seen == {
        "method": "PATCH",
        "path": "/api/v1/auth/users/usr_1/status",
        "authorization": "Bearer admin-token",
        "body": {"isActive": False},
    }
