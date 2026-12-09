"""Window showing the students' scores for one exam (Results Service)."""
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


def student_label(result: dict) -> str:
    """Student number from the school email (424001234@domain -> 424001234).

    Falls back to the stored id when the server sent no email.
    """
    number = str(pick(result, "student_number", "studentNumber") or "").strip()
    if number:
        return number
    email = str(
        pick(result, "student_email", "studentEmail", "email", "ntc_email", "ntcEmail",
             "user_email", "userEmail") or ""
    ).strip()
    if "@" in email:
        return email.split("@", 1)[0]
    stored = str(pick(result, "student_id", "studentId") or "")
    return "" if stored.startswith("usr_") else stored  # never show the internal usr_ code


def student_name(result: dict) -> str:
    name = pick(result, "student_name", "studentName", "full_name", "fullName", "name")
    if name:
        return str(name)
    parts = (pick(result, "firstname", "firstName"), pick(result, "middlename", "middleName"),
             pick(result, "lastname", "lastName"))
    return " ".join(str(p) for p in parts if p)


def user_code(result: dict) -> str:
    return str(pick(result, "student_id", "studentId") or "")


def needs_lookup(result: dict) -> bool:
    """True when the row only has the internal usr_ code and no student number/email."""
    has_number = pick(result, "student_number", "studentNumber", "student_email", "studentEmail")
    return user_code(result).startswith("usr_") and not has_number


def merge_student(result: dict, info: dict | None) -> dict:
    """Add the student number, email and name that the auth service looked up."""
    if not info:
        return result
    return {
        **result,
        "studentNumber": info.get("studentNumber"),
        "studentEmail": info.get("email"),
        "studentName": info.get("name"),
    }


def result_row(result: dict) -> tuple:
    percentage = pick(result, "percentage", default=None)
    return (
        student_label(result),
        student_name(result),
        pick(result, "score"),
        f"{float(percentage):.1f}%" if percentage is not None else "",
        pick(result, "result", "status", "grading_status", "gradingStatus"),
        minutes(pick(
            result, "time_used_seconds", "timeUsedSeconds", "time_accumulated_seconds",
            "timeAccumulatedSeconds", "time_seconds", "timeSeconds", default=None,
        )),
        when(pick(result, "submitted_at", "submittedAt", default=None)),
    )


COLUMNS = {
    "student": ("Student", 120), "name": ("Name", 220),
    "score": ("Score", 70), "percent": ("%", 70), "status": ("Result", 100),
    "time": ("Time (min)", 90), "submitted": ("Submitted", 150),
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
        items = [self.table.insert("", "end", values=result_row(r)) for r in results]
        if results:
            self.status.set(summary_text(analytics, len(results)))
            self._lookup_students(results, items)
        else:
            reply = json.dumps(data)[:300]
            self.status.set(
                f"No scores found for exam {self.exam_id}. The server replied: {reply}"
            )

    def _lookup_students(self, results, items):
        """Fill in student number + name for rows that only carry a usr_ code."""
        codes = sorted({user_code(r) for r in results if needs_lookup(r)})
        if not codes:
            return
        run_async(
            self,
            lambda: self.app.client.lookup_students(codes),
            lambda data: self._apply_students(results, items, data),
            self._lookup_failed,
        )

    def _apply_students(self, results, items, data):
        students = data.get("students", {}) if isinstance(data, dict) else {}
        for result, item in zip(results, items):
            info = students.get(user_code(result))
            if not info:
                continue
            try:
                self.table.item(item, values=result_row(merge_student(result, info)))
            except tk.TclError:
                return  # the table was refreshed while the lookup was running

    def _lookup_failed(self, exc):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        self.status.set(f"{self.status.get()}   ·   Student names unavailable.")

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
