"""DEMO ONLY: opens the Instructor screen with fake data. Nothing is sent to any server."""

import json

import httpx

from app.api.client import ApiClient
from app.security.token_store import TokenStore
from app.ui.app import App

USER = {
    "userId": "demo_instructor",
    "fullName": "Demo Instructor",
    "email": "instructor@example.com",
    "role": "INSTRUCTOR",
}
EXAMS = [{"examId": "demo_exam", "title": "Sample Midterm", "duration": 60}]
SESSIONS = [
    {
        "attemptId": "att_1",
        "studentId": "sample_student_1",
        "status": "IN_PROGRESS",
        "timeRemaining": 2940,
    },
    {
        "attemptId": "att_2",
        "studentId": "sample_student_2",
        "status": "SUBMITTED",
        "timeRemaining": 408,
    },
]
RESULT = {
    "attempt_id": "att_2",
    "student_id": "sample_student_2",
    "student_name": "Sample Student",
    "program": "BSIT",
    "score": 85.0,
    "percentage": 85.0,
    "status": "PASSED",
    "time_accumulated_seconds": 3192,
}


def fake_gateway(request: httpx.Request) -> httpx.Response:
    path, method = request.url.path, request.method
    if path.endswith("/auth/login"):
        return httpx.Response(200, json={"accessToken": "demo", "refreshToken": "demo"})
    if path.endswith("/auth/refresh"):
        return httpx.Response(200, json={"accessToken": "demo"})
    if path.endswith("/auth/me"):
        return httpx.Response(200, json=USER)
    if path.endswith("/auth/logout"):
        return httpx.Response(204)
    if path == "/api/v1/exams" and method == "GET":
        return httpx.Response(200, json=EXAMS)
    if path == "/api/v1/exams" and method == "POST":
        body = json.loads(request.content)
        exam = {"examId": f"demo_exam_{len(EXAMS)}", "title": body["title"], "status": "PENDING"}
        EXAMS.append(exam)
        return httpx.Response(201, json=exam)
    if path.endswith("/questions"):
        return httpx.Response(201, json={"questionId": "demo_question"})
    if path.endswith("/sessions/live"):
        return httpx.Response(200, json=SESSIONS)
    if path.endswith("/pause"):
        row = next(s for s in SESSIONS if s["attemptId"] == path.split("/")[-2])
        row["status"] = "PAUSED"
        return httpx.Response(200, json=row)
    if path.endswith("/export/"):
        text = "student_id,lastname,firstname,score,status\nsample_student_2,Student,Sample,85.0,PASSED\n"
        return httpx.Response(200, text=text, headers={"content-type": "text/csv"})
    if path.startswith("/api/v1/results/exams/"):
        stats = {
            "total_submissions": 1,
            "passed_count": 1,
            "failed_count": 0,
            "average_score": 85.0,
            "highest_score": 85.0,
            "lowest_score": 85.0,
        }
        wanted = request.url.params.get("status")
        rows = [RESULT] if wanted in (None, "PASSED") else []
        return httpx.Response(200, json={"analytics": stats, "results": rows})
    return httpx.Response(404, json={"error": "Not found"})


if __name__ == "__main__":
    client = ApiClient(
        "https://demo.invalid",
        token_store=TokenStore(persist=False),
        transport=httpx.MockTransport(fake_gateway),
    )
    client.login("instructor@example.com", "demo")
    app = App(client)
    app.title("PyProctor (DEMO - fake data)")
    app.on_login_success(client.me())
    app.mainloop()
