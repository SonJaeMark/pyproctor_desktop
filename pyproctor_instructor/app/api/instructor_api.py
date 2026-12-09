"""Instructor API calls. Kept separate from client.py to avoid merge conflicts.

Paths come from the team PDF and go through the API gateway. The gateway rewrites
/api/v1/exams to the Exam Service's /api/v1/exam.
"""
from urllib.parse import quote

from app.api.client import ApiClient
from app.api.errors import ApiError


def _id(value) -> str:
    return quote(str(value), safe="")


def live_sessions(client: ApiClient, exam_id: str):
    return client._call("GET", f"/api/v1/exams/{_id(exam_id)}/sessions/live")


def pause_session(client: ApiClient, attempt_id: str):
    return client._call("POST", f"/api/v1/exams/sessions/{_id(attempt_id)}/pause")


def exam_results(client: ApiClient, exam_id: str, status: str = "", block: str = ""):
    params = {k: v for k, v in (("status", status), ("block", block)) if v}
    return client._call("GET", f"/api/v1/results/exams/{_id(exam_id)}/", params=params)


def export_csv(client: ApiClient, exam_id: str) -> str:
    """The response is CSV text, not JSON, so it can't go through client._call."""
    path = f"/api/v1/results/exams/{_id(exam_id)}/export/"
    params = {"format": "csv"}
    resp = client._send("GET", path, True, params=params)
    if resp.status_code == 401 and client._try_refresh():
        resp = client._send("GET", path, True, params=params)
    if not resp.is_success:
        client._parse(resp, True)  # raises ApiError or SessionExpired
    if "csv" not in resp.headers.get("content-type", "").lower():
        raise ApiError("The server did not send a CSV file.", resp.status_code)
    return resp.content.decode("utf-8-sig", errors="replace")
