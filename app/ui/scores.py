"""Window showing the students' scores for one exam (Results Service)."""
import csv
import json
import os
import tkinter as tk
from datetime import datetime
from pathlib import Path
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
        ("Needs review", ("pending_review_count", "pendingReviewCount", "needs_review_count")),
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


# A local list of students, used when the server can't say who a usr_ code is.
# One line per student:  user_code,student_number,name,email   (email is optional)
DIRECTORY_FILE = Path(
    os.environ.get("PYPROCTOR_STUDENTS_FILE")
    or Path(__file__).resolve().parents[2] / "student_directory.csv"
)
DIRECTORY_HEADER = ["user_code", "student_number", "name", "email"]


def load_directory(path=None) -> dict:
    """Read student_directory.csv into {user_code: {studentNumber, name, email}}."""
    try:
        with open(Path(path or DIRECTORY_FILE), newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}
    found = {}
    for row in rows:
        code = (row.get("user_code") or "").strip()
        number = (row.get("student_number") or "").strip()
        name = (row.get("name") or "").strip()
        email = (row.get("email") or "").strip()
        if code and (number or name or email):
            found[code] = {
                "studentNumber": number or None, "name": name or None, "email": email or None,
            }
    return found


def remember_missing(codes, path=None) -> None:
    """Add unknown codes to the file so only the blanks are left to fill in."""
    path = Path(path or DIRECTORY_FILE)
    try:
        exists = path.exists() and path.stat().st_size > 0
        known = set()
        needs_newline = False
        if exists:
            with open(path, newline="", encoding="utf-8-sig") as handle:
                known = {(r.get("user_code") or "").strip() for r in csv.DictReader(handle)}
            with open(path, "rb") as handle:
                handle.seek(-1, os.SEEK_END)
                needs_newline = handle.read(1) not in (b"\n", b"\r")
        new = [c for c in codes if c and c not in known]
        if not new:
            return
        with open(path, "a", newline="", encoding="utf-8") as handle:
            if needs_newline:
                handle.write("\n")
            writer = csv.writer(handle)
            if not exists:
                writer.writerow(DIRECTORY_HEADER)
            for code in new:
                writer.writerow([code, "", "", ""])
    except (OSError, csv.Error, UnicodeDecodeError):
        return  # the list is a convenience; never break the window over it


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


def student_email(result: dict) -> str:
    return str(
        pick(result, "student_email", "studentEmail", "email", "ntc_email", "ntcEmail",
             "user_email", "userEmail") or ""
    ).strip()


def score_text(result: dict) -> str:
    """2.0/3.0 when the total points are known, otherwise just the score."""
    score = pick(result, "score", default=None)
    total = pick(result, "total_points", "totalPoints", default=None)
    if score is None:
        return ""
    return f"{score}/{total}" if total is not None else str(score)


def result_row(result: dict) -> tuple:
    percentage = pick(result, "percentage", default=None)
    return (
        student_label(result),
        student_name(result),
        student_email(result),
        score_text(result),
        f"{float(percentage):.1f}%" if percentage is not None else "",
        pick(result, "result", "status", "grading_status", "gradingStatus"),
        minutes(pick(
            result, "time_used_seconds", "timeUsedSeconds", "time_accumulated_seconds",
            "timeAccumulatedSeconds", "time_seconds", "timeSeconds", default=None,
        )),
        when(pick(result, "submitted_at", "submittedAt", default=None)),
    )


COLUMNS = {
    "student": ("Student", 130), "name": ("Name", 170), "email": ("Email", 220),
    "score": ("Score", 80), "percent": ("%", 70), "status": ("Result", 90),
    "time": ("Time (min)", 90), "submitted": ("Submitted", 140),
}


class ScoresWindow(tk.Toplevel):
    def __init__(self, master, app, exam_id: str, title: str):
        super().__init__(master, background=theme.BG)
        self.app = app
        self.exam_id = exam_id
        self.title(f"Scores - {title}")
        self.geometry("1000x520")

        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        self.status = tk.StringVar()
        ttk.Label(top, textvariable=self.status, wraplength=800).pack(side="left")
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
        known = load_directory()  # the local student_directory.csv
        if known:
            self._apply_students(results, items, {"students": known})
        remaining = [c for c in codes if c not in known]
        if not remaining:
            return
        run_async(
            self,
            lambda: self.app.client.lookup_students(remaining),
            lambda data: self._server_students(results, items, remaining, data),
            lambda exc: self._lookup_failed(exc, remaining),
        )

    def _server_students(self, results, items, remaining, data):
        self._apply_students(results, items, data)
        students = data.get("students", {}) if isinstance(data, dict) else {}
        missing = [c for c in remaining if c not in students]
        if missing:
            remember_missing(missing)
            self.status.set(f"{self.status.get()}   ·   Fill in {DIRECTORY_FILE.name}.")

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

    def _lookup_failed(self, exc, remaining=()):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        remember_missing(list(remaining))
        self.status.set(
            f"{self.status.get()}   ·   Student names unavailable. Fill in {DIRECTORY_FILE.name}."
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
