import httpx
import pytest

from app.exam_forms import exam_payload, question_payload

from .test_client import make_client

FORM = {
    "title": "Midterm", "description": "", "instruction": "", "term": "1", "year": "2026",
    "duration": "60", "passingScore": "75", "item": "10", "startTime": "2026-12-15 09:00",
    "endTime": "2026-12-15 11:00", "block": "1, 2", "yearLevel": "3", "specificStudentId": "",
}


def test_exam_payload_converts_types():
    payload = exam_payload(FORM, "usr_1")
    assert payload["duration"] == 60
    assert payload["block"] == [1, 2]
    assert payload["specificStudentId"] == []
    assert payload["instructorId"] == "usr_1"
    assert payload["startTime"].endswith("Z")


@pytest.mark.parametrize(
    "change", [{"title": " "}, {"duration": "x"}, {"endTime": "2026-12-15 08:00"}]
)
def test_exam_payload_rejects_bad_input(change):
    with pytest.raises(ValueError):
        exam_payload({**FORM, **change}, "usr_1")


def test_question_marks_only_tapped_choice_and_skips_blanks():
    payload = question_payload("Stateless?", ["FTP", "", "HTTP", ""], 2, 1)
    assert [(c["choiceText"], c["isCorrect"]) for c in payload["choices"]] == [
        ("FTP", False),
        ("HTTP", True),
    ]


@pytest.mark.parametrize("correct", [None, 1])
def test_question_needs_a_filled_correct_choice(correct):
    with pytest.raises(ValueError):
        question_payload("Q", ["a", "", "b"], correct, 1)


def test_exam_calls_use_singular_paths():
    paths = []

    def handler(request):
        paths.append((request.method, request.url.path))
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a", "refreshToken": "r"})
        return httpx.Response(201, json={"role": "INSTRUCTOR"})

    client = make_client(handler)
    client.login("i@x.com", "pw")
    client.create_exam({})
    client.add_question("exm_1", {})
    assert paths[-2:] == [("POST", "/api/v1/exam"), ("POST", "/api/v1/exam/exm_1/questions")]
