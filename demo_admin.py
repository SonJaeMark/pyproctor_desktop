"""DEMO ONLY: the Admin screen with fake data. Nothing is sent to any server."""

import json

import httpx

from app.api.client import ApiClient
from app.security.token_store import TokenStore
from app.ui.app import App

USER = {"userId": "usr_admin", "fullName": "Demo Admin", "role": "ADMIN"}
USERS = [
    {
        "userId": "usr_1",
        "fullName": "Jane Doe",
        "email": "424001234@ntc.edu.ph",
        "role": "STUDENT",
        "isActive": True,
    }
]
EXAMS = [{"examId": "exm_1", "title": "Sample Midterm", "duration": 60, "status": "PENDING"}]


def fake(request: httpx.Request) -> httpx.Response:
    path, method = request.url.path, request.method
    body = json.loads(request.content) if request.content else {}
    if path.endswith("/login"):
        return httpx.Response(200, json={"accessToken": "demo"})
    if path.endswith("/me"):
        return httpx.Response(200, json=USER)
    if path.endswith("/register"):
        name = f"{body['firstName']} {body['lastName']}"
        return httpx.Response(201, json={"fullName": name, "email": "demo@ntc.edu.ph"})
    if path.endswith("/users"):
        return httpx.Response(200, json=USERS)
    if "/users/" in path and method == "PATCH":
        USERS[0]["isActive"] = body["isActive"]
        return httpx.Response(200, json=USERS[0])
    if path.endswith("/approval"):
        EXAMS[0]["status"] = body["decision"]
        return httpx.Response(200, json=EXAMS[0])
    if path.endswith("/questions"):
        return httpx.Response(
            200,
            json={
                "questions": [
                    {
                        "questionText": "HTTP is stateless.",
                        "choices": [
                            {"choiceText": "True", "isCorrect": True},
                            {"choiceText": "False"},
                        ],
                    }
                ]
            },
        )
    if path == "/api/v1/exam":
        return httpx.Response(200, json=EXAMS)
    return httpx.Response(204)


if __name__ == "__main__":
    client = ApiClient(
        "https://demo.invalid",
        token_store=TokenStore(persist=False),
        transport=httpx.MockTransport(fake),
    )
    user = client.login("admin@example.com", "demo")
    app = App(client)
    app.title("PyProctor (DEMO - fake data)")
    app.on_login_success(user)
    app.mainloop()
