import pytest

pytest.importorskip("tkinter")

from app.ui.scores import result_row, student_email, student_number  # noqa: E402


def test_number_and_email_from_email():
    row = {"studentId": "usr_b3b4de71", "email": "424001234@ntc.edu.ph"}
    assert student_number(row) == "424001234"
    assert student_email(row) == "424001234@ntc.edu.ph"


def test_number_from_student_number_field():
    row = {"studentId": "usr_b3b4de71", "studentNumber": "424001234"}
    assert student_number(row) == "424001234"
    assert student_email(row) == "424001234@ntc.edu.ph"


def test_falls_back_to_user_code_when_server_sends_nothing_else():
    row = {"studentId": "usr_b3b4de71"}
    assert student_number(row) == "usr_b3b4de71"
    assert student_email(row) == ""


def test_row_matches_screenshot_layout():
    row = result_row({
        "studentId": "usr_b3b4de71", "studentNumber": "424001234",
        "score": 2.0, "totalPoints": 3.0, "percentage": 66.7,
        "result": "FAILED", "timeUsedSeconds": 23,
        "submittedAt": "2026-12-08T13:00:00Z",
    })
    assert row[:6] == ("424001234", "424001234@ntc.edu.ph", "2.0/3.0", "66.7%", "FAILED", "0:23")
