import json

import httpx
import pytest

pytest.importorskip("tkinter")

from app.exam_forms import exam_payload  # noqa: E402
from app.ui.scores import (  # noqa: E402
    fetch_emails,
    load_directory,
    merge_student,
    remember_missing,
    result_row,
)

from .test_client import make_client  # noqa: E402

ROWS = [
    {"attemptId": "att_1", "studentId": "usr_a"},
    {"attemptId": "att_2", "studentId": "usr_b"},
]


def signed_in(details):
    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a", "refreshToken": "r"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "INSTRUCTOR"})
        attempt_id = request.url.path.removeprefix("/api/v1/exam/sessions/")
        status, body = details[attempt_id]
        return httpx.Response(status, content=json.dumps(body))

    client = make_client(handler)
    client.login("i@x.com", "pw")
    return client


def test_every_student_gets_number_and_email():
    client = signed_in({
        "att_1": (200, {"studentEmail": "424001234@ntc.edu.ph"}),
        "att_2": (200, {"studentEmail": "424001235@ntc.edu.ph"}),
    })
    emails, problem = fetch_emails(client, ROWS)
    assert problem == ""
    row = result_row(merge_student(ROWS[1], None, emails["att_2"]))
    assert row[:3] == ("424001235", "", "424001235@ntc.edu.ph")


def test_one_unavailable_attempt_does_not_hide_the_others():
    client = signed_in({
        "att_1": (404, {"error": "Attempt not found"}),
        "att_2": (200, {"studentEmail": "424001235@ntc.edu.ph"}),
    })
    assert fetch_emails(client, ROWS) == ({"att_2": "424001235@ntc.edu.ph"}, "")


def test_server_problem_is_reported():
    client = signed_in({"att_1": (504, {"error": "timed out"})})
    assert fetch_emails(client, ROWS) == ({}, "timed out")


def test_missing_students_are_prefilled_and_names_are_kept(tmp_path):
    path = tmp_path / "students.csv"
    remember_missing({"usr_b": "424001235@ntc.edu.ph"}, path)
    assert path.read_text().splitlines()[1] == "usr_b,424001235,,424001235@ntc.edu.ph"
    path.write_text(path.read_text().replace(",,", ",Ana Cruz,"))
    row = result_row(merge_student(ROWS[1], load_directory(path)["usr_b"]))
    assert row[:3] == ("424001235", "Ana Cruz", "424001235@ntc.edu.ph")


def test_new_exam_is_active_with_string_student_ids():
    form = dict.fromkeys(("description", "instruction", "block", "yearLevel"), "")
    form |= {
        "title": "Quiz", "term": "1", "year": "2026", "duration": "60", "passingScore": "75",
        "item": "1", "startTime": "2026-12-15 09:00 AM", "endTime": "2026-12-15 11:00 AM",
        "specificStudentId": "424001234, 424001235",
    }
    payload = exam_payload(form, "usr_1")
    assert payload["status"] == "ACTIVE"
    assert payload["specificStudentId"] == ["424001234", "424001235"]
