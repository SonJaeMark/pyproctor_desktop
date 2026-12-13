"""Turn form input into Exam Service payloads (no Tkinter, so it is easy to test)."""

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo  # ADDED

DATE_FORMAT = "%Y-%m-%d %I:%M %p"  # CHANGED: 12-hour time with AM/PM
LOCAL_TZ = ZoneInfo("Asia/Manila")  # ADDED: the time typed in the form is Manila time


def _required(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{label} is required.")
    return value


def _number(value: str, label: str, low: int, high: int | None = None) -> int:
    try:
        number = int(value.strip())
    except ValueError:
        raise ValueError(f"{label} must be a whole number.") from None
    if number < low or (high is not None and number > high):
        limit = f"from {low} to {high}" if high is not None else f"{low} or more"
        raise ValueError(f"{label} must be {limit}.")
    return number


def _numbers(value: str, label: str) -> list[int]:
    return [_number(part, label, 1) for part in value.split(",") if part.strip()]


def _time(value: str, label: str) -> datetime:
    try:
        local = datetime.strptime(value.strip(), DATE_FORMAT)
    except ValueError:
        raise ValueError(
            f"{label} must look like 2026-12-15 09:00 AM."
        ) from None  # CHANGED: added AM
    # CHANGED: attach Manila timezone first, then convert to UTC
    # (before: local.astimezone(UTC), which used the PC/container timezone)
    return local.replace(tzinfo=LOCAL_TZ).astimezone(UTC)


def exam_payload(form: dict[str, str], instructor_id: str) -> dict:
    start = _time(form["startTime"], "Start time")
    end = _time(form["endTime"], "End time")
    if end <= start:
        raise ValueError("End time must be after the start time.")
    return {
        "title": _required(form["title"], "Title"),
        "description": form["description"].strip(),
        "instruction": form["instruction"].strip(),
        "term": _number(form["term"], "Term", 1),
        "year": _number(form["year"], "Year", 2000),
        "duration": _number(form["duration"], "Duration", 1),
        "passingScore": _number(form["passingScore"], "Passing score", 0, 100),
        "item": _number(form["item"], "Number of items", 1),
        "startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "instructorId": instructor_id,
        "status": "ACTIVE",  # visible to assigned students; the API cannot change it later
        "block": _numbers(form["block"], "Blocks"),
        "yearLevel": _numbers(form["yearLevel"], "Year levels"),
        "specificStudentId": [str(n) for n in _numbers(form["specificStudentId"], "Student IDs")],
    }


def question_payload(
    text: str,
    choices: list[str],
    correct: int | None,
    order: int,
    question_type: str = "MULTIPLE_CHOICE",
) -> dict:
    """`correct` is the index of the tapped choice. Blank choice rows are ignored."""
    text = _required(text, "Question")
    filled = [(i, c.strip()) for i, c in enumerate(choices) if c.strip()]
    if question_type == "IDENTIFICATION":
        if not filled:
            raise ValueError("Type the correct answer.")
    elif len(filled) < 2:
        raise ValueError("Enter at least two choices.")
    if correct not in [i for i, _ in filled]:
        raise ValueError("Click the circle beside the correct answer.")
    if question_type == "IDENTIFICATION":
        # The server rejects choices here; the answer goes in its own field.
        return {
            "questionText": text,
            "questionType": question_type,
            "orderNumber": order,
            "correctAnswer": filled[0][1],
        }
    return {
        "questionText": text,
        "questionType": question_type,
        "orderNumber": order,
        "choices": [
            {"choiceId": f"chc_{uuid.uuid4().hex[:8]}", "choiceText": c, "isCorrect": i == correct}
            for i, c in filled
        ],
    }
