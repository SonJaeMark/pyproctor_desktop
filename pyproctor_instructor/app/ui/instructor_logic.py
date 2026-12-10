"""Instructor rules with no Tkinter code, so they can be tested without a window."""
import csv
import io
import json
import uuid
from datetime import UTC, datetime

from app.api.errors import ApiError

QUESTION_TYPES = ("MULTIPLE_CHOICE", "TRUE_FALSE", "IDENTIFICATION")
TIME_FORMAT = "%Y-%m-%d %H:%M"


def pick(row: dict, *keys, default=""):
    for key in keys:
        if row.get(key) is not None:
            return row[key]
    return default


def student_label(row: dict) -> str:
    """Student number from the email (424001234@domain -> 424001234); never the usr_ code."""
    email = str(pick(row, "student_email", "studentEmail", "email") or "").strip()
    if "@" in email:
        return email.split("@", 1)[0]
    stored = str(pick(row, "studentId", "student_id") or "")
    return "" if stored.startswith("usr_") else stored


def as_rows(data, key: str = "results") -> list:
    if isinstance(data, dict):
        data = data.get("results", data.get(key))
    if not isinstance(data, list):
        raise ApiError("The server sent data in a format this app doesn't understand.")
    return data


def _whole(text: str, label: str, low: int, high: int) -> int:
    try:
        number = int(text.strip())
    except ValueError:
        raise ValueError(f"{label} must be a whole number.") from None
    if not low <= number <= high:
        raise ValueError(f"{label} must be from {low} to {high}.")
    return number


def _number_list(text: str, label: str) -> list:
    """'1, 2,3' -> [1, 2, 3]; blank -> []."""
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if not all(p.isdecimal() for p in parts):
        raise ValueError(f"{label} must be numbers separated by commas.")
    return [int(p) for p in parts]


def _time(text: str, label: str) -> datetime:
    """Read a time typed in this PC's local time zone and convert it to UTC."""
    try:
        local = datetime.strptime(text.strip(), TIME_FORMAT)
    except ValueError:
        raise ValueError(f"{label} must look like 2026-12-10 09:00.") from None
    return local.astimezone(UTC)


def build_exam_payload(values: dict, instructor_id: str) -> dict:
    v = {k: text.strip() for k, text in values.items()}
    for key, label in (("title", "Title"), ("instruction", "Instructions")):
        if not v.get(key):
            raise ValueError(f"{label} is required.")
    duration = _whole(v["duration"], "Duration", 1, 600)
    items = _whole(v["item"], "Number of items", 1, 500)
    start, end = _time(v["startTime"], "Start time"), _time(v["endTime"], "End time")
    if (end - start).total_seconds() < duration * 60:
        raise ValueError("The time between start and end must be at least the duration.")
    blocks = _number_list(v["block"], "Blocks")
    years = _number_list(v["yearLevel"], "Year levels")
    students = _number_list(v["specificStudentId"], "Student IDs")
    if not (blocks or years or students):
        raise ValueError("Assign the exam: enter blocks, year levels or student IDs.")
    return {
        "title": v["title"],
        "description": v.get("description", ""),
        "instruction": v["instruction"],
        "term": _whole(v["term"], "Term", 1, 4),
        "year": _whole(v["year"], "Year", 2020, 2100),
        "duration": duration,
        "passingScore": _whole(v["passingScore"], "Passing score", 1, 100),
        "item": items,
        "startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "instructorId": instructor_id,
        "status": "PENDING",  # the admin approves it later
        "block": blocks,
        "yearLevel": years,
        "specificStudentId": students,
    }


def build_question(kind: str, text: str, choices: list, correct: str, order: int) -> dict:
    """Validate one question and build the documented request body."""
    text, correct = str(text).strip(), str(correct).strip()
    if not text:
        raise ValueError("Question text is required.")
    if kind not in QUESTION_TYPES:
        raise ValueError(f"Unknown question type: {kind}")
    if not correct:
        raise ValueError("The correct answer is required.")
    if kind == "IDENTIFICATION":
        # ASSUMPTION: the PDF has no identification example. Confirm with the backend.
        options = [correct]
    else:
        if kind == "TRUE_FALSE":
            options, correct = ["True", "False"], correct.capitalize()
        else:
            options = [str(c).strip() for c in choices if str(c).strip()]
            if len(options) < 2:
                raise ValueError("Multiple choice needs at least 2 choices.")
            if len({o.casefold() for o in options}) != len(options):
                raise ValueError("Choices must be different from each other.")
        if correct not in options:
            raise ValueError("The correct answer must match one of the choices exactly.")
    return {
        "questionText": text,
        "questionType": kind,
        "orderNumber": order,
        "choices": [
            {"choiceId": f"chc_{uuid.uuid4().hex[:8]}", "choiceText": o,
             "isCorrect": o == correct}
            for o in options
        ],
    }


def ai_prompt(topic: str, count: int) -> str:
    return (
        f"Write {count} exam questions about: {topic}\n"
        "Reply with ONLY a JSON array, with no other text. Each item looks like:\n"
        '{"type": "MULTIPLE_CHOICE", "question": "...", '
        '"choices": ["...", "...", "...", "..."], "answer": "..."}\n'
        'type is MULTIPLE_CHOICE, TRUE_FALSE or IDENTIFICATION. Use "choices": [] '
        'except for MULTIPLE_CHOICE. For TRUE_FALSE the answer is "True" or "False". '
        "For MULTIPLE_CHOICE the answer must be copied exactly from choices."
    )


def parse_ai_questions(text: str) -> list:
    """Turn an AI reply into validated drafts. Rejects everything if one item is bad."""
    start, end = text.find("["), text.rfind("]")
    try:
        items = json.loads(text[start : end + 1]) if 0 <= start < end else None
    except ValueError:
        items = None
    if not isinstance(items, list) or not items:
        raise ValueError("Paste the AI's JSON list of questions.")
    drafts = []
    for number, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Question {number} is not in the right format.")
        choices = item.get("choices") or []
        if not isinstance(choices, list):
            raise ValueError(f"Question {number}: choices must be a list.")
        draft = {
            "kind": str(item.get("type", "")).upper(),
            "text": str(item.get("question", "")),
            "choices": [str(c) for c in choices],
            "correct": str(item.get("answer", "")),
        }
        try:
            build_question(order=number, **draft)
        except ValueError as exc:
            raise ValueError(f"Question {number}: {exc}") from None
        drafts.append(draft)
    return drafts


def format_seconds(value) -> str:
    try:
        total = max(0, int(value))
    except (TypeError, ValueError):
        return "—"
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}"


def merge_scores(sessions: list, results: list) -> list:
    """The live endpoint has no score, so match it from results by attempt ID."""
    scores = {
        pick(r, "attempt_id", "attemptId"): pick(r, "score", default=None) for r in results
    }
    merged = []
    for session in sessions:
        score = pick(session, "score", default=None)
        if score is None:
            score = scores.get(pick(session, "attemptId", "attempt_id"))
        merged.append({**session, "score": "—" if score is None else score})
    return merged


def safe_csv(text: str) -> str:
    """Stop spreadsheet apps from running a cell (such as a name) as a formula."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in csv.reader(io.StringIO(text)):
        cells = []
        for cell in row:
            if cell.startswith(("=", "+", "-", "@", "\t", "\r")):
                try:
                    float(cell)
                except ValueError:
                    cell = "'" + cell
            cells.append(cell)
        writer.writerow(cells)
    return out.getvalue()
