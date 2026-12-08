"""Window showing the students' scores for one exam (Exam Service v2 results)."""
import json
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired

from . import theme
from .async_utils import run_async


def pick(data: dict, *keys, default=""):
    """First value found under any of the keys (the services mix camelCase and snake_case)."""
    for key in keys:
        if data.get(key) is not None:
            return data[key]
    return default


def split_results(data) -> tuple[dict, list]:
    if isinstance(data, list):
        return {}, data
    if isinstance(data, dict):
        for key in ("results", "data", "items", "submissions", "attempts"):
            if isinstance(data.get(key), list):
                return data.get("analytics") or {}, data[key]
        if not any(isinstance(value, list) for value in data.values()):
            return {}, []
    raise ValueError("The server sent a response this app does not understand.")


def minutes(seconds) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return ""
    return f"{total // 60}:{total % 60:02d}"


def summary_text(analytics: dict, count: int) -> str:
    parts = [f"Submissions: {pick(analytics, 'total_submissions', 'totalSubmissions', default=count)}"]
    for label, keys in (
        ("Passed", ("passed_count", "passedCount")),
        ("Failed", ("failed_count", "failedCount")),
        ("Needs review", ("pending_review_count", "pendingReviewCount")),
        ("Average", ("average_score", "averageScore")),
        ("Highest", ("highest_score", "highestScore")),
        ("Lowest", ("lowest_score", "lowestScore")),
    ):
        value = pick(analytics, *keys, default=None)
        if value is not None:
            parts.append(f"{label}: {value}")
    average_time = minutes(pick(analytics, "average_time_seconds", "averageTimeSeconds", default=None))
    if average_time:
        parts.append(f"Average time: {average_time}")
    return "   ·   ".join(parts)


def student_email(result: dict) -> str:
    """Email from the reply if present, else built from a student number (auth doc rule)."""
    email = pick(result, "studentEmail", "student_email", "email")
    if email:
        return email
    student_id = str(pick(result, "studentId", "student_id"))
    return f"{student_id}@ntc.edu.ph" if student_id.isdigit() else ""


def result_row(result: dict) -> tuple:
    percentage = pick(result, "percentage", default=None)
    score = pick(result, "score", default=None)
    total = pick(result, "totalPoints", "total_points", default=None)
    if score is None:
        shown = ""  # not graded yet
    else:
        shown = f"{score}/{total}" if total is not None else str(score)
    return (
        pick(result, "studentName", "student_name")
        or pick(result, "studentId", "student_id"),
        student_email(result),
        shown,
        f"{float(percentage):.1f}%" if percentage is not None else "",
        pick(result, "result", "status") or pick(result, "gradingStatus", "grading_status"),
        minutes(pick(result, "timeUsedSeconds", "time_used_seconds", "timeAccumulatedSeconds",
                     "time_accumulated_seconds", default=None)),
        when(pick(result, "submittedAt", "submitted_at", default=None)),
    )


COLUMNS = {
    "student": ("Student", 150), "email": ("Email", 210), "score": ("Score", 100), "percent": ("%", 80),
    "status": ("Result", 130), "time": ("Time (min)", 90), "submitted": ("Submitted", 160),
}


class ScoresWindow(tk.Toplevel):
    def __init__(self, master, app, exam_id: str, title: str):
        super().__init__(master, background=theme.BG)
        self.app = app
        self.exam_id = exam_id
        self.title(f"Scores - {title}")
        self.geometry("900x520")

        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        self.status = tk.StringVar()
        ttk.Label(top, textvariable=self.status, wraplength=740).pack(side="left")
        ttk.Button(top, text="Refresh", command=self.load).pack(side="right")

        self.table = ttk.Treeview(self, columns=list(COLUMNS), show="headings")
        for key, (label, width) in COLUMNS.items():
            self.table.heading(key, text=label)
            self.table.column(key, width=width)
        self.table.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.load()

    def load(self):
        self.status.set("Loading scores… the server may take a moment to wake up.")
        run_async(
            self, lambda: self.app.client.list_results(self.exam_id), self._loaded, self._failed
        )

    def _loaded(self, data):
        try:
            analytics, results = split_results(data)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.table.delete(*self.table.get_children())
        for result in results:
            self.table.insert("", "end", values=result_row(result))
        if results:
            self.status.set(summary_text(analytics, len(results)))
        else:
            reply = json.dumps(data)[:300]
            self.status.set(
                f"No scores found for exam {self.exam_id}. The server replied: {reply}"
            )

    def _failed(self, exc):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        self.status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")



def when(value) -> str:
    """Server time (UTC) shown in this PC's local time."""
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return value or ""
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")
