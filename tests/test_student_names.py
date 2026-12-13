import httpx
import pytest

pytest.importorskip("tkinter")

from app.api.errors import ApiError
from app.student_names import fetch_students, save_directory
from app.ui.scores import load_directory, merge_student, result_row

from .test_client import make_client


def user(n):
    return {
        "userId": f"usr_{n}", "studentId": str(424001234 + n),
        "fullName": f"Student Peña {n}", "email": f"{424001234 + n}@ntc.edu.ph",
    }


def admin_client(users, first_status=200):
    calls = []

    def handler(request):
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(200, json={"accessToken": "a", "refreshToken": "r"})
        if request.url.path == "/api/v1/auth/me":
            return httpx.Response(200, json={"role": "ADMIN"})
        assert request.url.path == "/api/v1/auth/users"
        calls.append(1)
        if len(calls) == 1 and first_status != 200:
            return httpx.Response(first_status, json={"error": "no"})
        page = int(request.url.params["page"])
        size = int(request.url.params["pageSize"])
        return httpx.Response(
            200, json={"count": len(users), "results": users[(page - 1) * size : page * size]}
        )

    client = make_client(handler)
    client.login("a@x.com", "pw")
    return client


def test_downloads_all_pages_and_name_shows_in_scores(tmp_path):
    path = tmp_path / "students.csv"
    path.write_text("user_code,student_number,name,email\nusr_1,424001235,,\nusr_x,1,Kept,\n")
    save_directory(fetch_students(admin_client([user(n) for n in range(250)])), path)
    known = load_directory(path)
    assert len(known) == 251
    assert known["usr_x"]["name"] == "Kept"
    row = result_row(merge_student({"studentId": "usr_1"}, known["usr_1"]))
    assert row[:3] == ("424001235", "Student Peña 1", "424001235@ntc.edu.ph")


def test_waits_out_the_rate_limit():
    waits = []
    assert len(fetch_students(admin_client([user(1)], 429), waits.append)) == 1
    assert waits == [61]


def test_instructor_is_refused():
    with pytest.raises(ApiError) as exc:
        fetch_students(admin_client([], 403))
    assert exc.value.status_code == 403
