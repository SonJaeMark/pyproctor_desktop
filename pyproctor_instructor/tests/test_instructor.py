import httpx
import pytest

from app.api import instructor_api as api
from app.api.errors import ApiError
from app.ui import instructor_logic as logic
from tests.test_client import make_client

FORM = {
    "title": "Midterm", "description": "", "instruction": "Answer all.", "term": "1",
    "year": "2026", "duration": "60", "passingScore": "75", "item": "10",
    "startTime": "2026-12-10 09:00", "endTime": "2026-12-10 11:00",
    "block": "1, 2", "yearLevel": "3", "specificStudentId": "",
}


def test_exam_payload():
    payload = logic.build_exam_payload(FORM, "usr_1")
    assert payload["block"] == [1, 2]
    assert payload["status"] == "PENDING"
    assert payload["instructorId"] == "usr_1"
    assert payload["startTime"].endswith("Z")


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"duration": "abc"},
        {"endTime": "2026-12-10 09:30"},
        {"block": "", "yearLevel": ""},
    ],
)
def test_bad_exam_is_rejected(change):
    with pytest.raises(ValueError):
        logic.build_exam_payload({**FORM, **change}, "usr_1")


def test_ai_import_checks_answers():
    good = '```json\n[{"type":"TRUE_FALSE","question":"HTTP is stateless.","answer":"True"}]\n```'
    assert len(logic.parse_ai_questions(good)) == 1
    bad = '[{"type":"MULTIPLE_CHOICE","question":"Q","choices":["a","b"],"answer":"c"}]'
    with pytest.raises(ValueError):
        logic.parse_ai_questions(bad)


def test_live_scores_and_csv_safety():
    rows = logic.merge_scores([{"attemptId": "a"}, {"attemptId": "b"}],
                              [{"attempt_id": "a", "score": 0}])
    assert [r["score"] for r in rows] == [0, "—"]
    assert logic.format_seconds(2940) == "0:49:00"
    assert logic.safe_csv("name,score\n=1+1,-5\n") == "name,score\n'=1+1,-5\n"


def test_api_paths_and_csv_download():
    seen = []

    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "INSTRUCTOR"})
        seen.append((request.method, request.url.raw_path.decode()))
        if "export" in request.url.path:
            return httpx.Response(200, text="a,b\n", headers={"content-type": "text/csv"})
        return httpx.Response(200, json=[])

    client = make_client(handler)
    client.login("i@x.com", "pw")
    seen.clear()
    api.live_sessions(client, "e1")
    api.pause_session(client, "a1")
    api.exam_results(client, "e1", "PASSED", "1")
    assert api.export_csv(client, "e1") == "a,b\n"
    assert seen == [
        ("GET", "/api/v1/exams/e1/sessions/live"),
        ("POST", "/api/v1/exams/sessions/a1/pause"),
        ("GET", "/api/v1/results/exams/e1/?status=PASSED&block=1"),
        ("GET", "/api/v1/results/exams/e1/export/?format=csv"),
    ]


def test_csv_error_is_reported():
    def handler(request):
        if request.url.path.startswith("/api/v1/auth"):
            return httpx.Response(200, json={"accessToken": "a1", "refreshToken": "r1"})
        return httpx.Response(404, json={"error": "No results"})

    client = make_client(handler)
    client.login("i@x.com", "pw")
    with pytest.raises(ApiError, match="No results"):
        api.export_csv(client, "e1")
