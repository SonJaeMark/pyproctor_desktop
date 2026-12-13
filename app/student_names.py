"""Download every student's name into the local student directory (ADMIN only).

GET /api/v1/auth/users is the only documented way to read another user's name,
and it is limited to admins. Instructors' score windows read the saved file.
"""
import csv
import os
import time

from app.api.errors import ApiError
from app.ui.scores import DIRECTORY_FILE, DIRECTORY_HEADER, load_directory

PAGE_SIZE = 100  # the documented maximum
RATE_LIMIT_WAIT = 61  # auth routes allow 15 requests per 60 seconds
RATE_LIMIT_RETRIES = 3


def _page(client, number: int, sleep) -> dict:
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            return client.list_students(number, PAGE_SIZE)
        except ApiError as exc:
            if exc.status_code != 429 or attempt == RATE_LIMIT_RETRIES:
                raise
            sleep(RATE_LIMIT_WAIT)


def fetch_students(client, sleep=time.sleep) -> dict:
    """{user_code: {studentNumber, name, email}} for all students."""
    students = {}
    number = 1
    while True:
        data = _page(client, number, sleep)
        results = data.get("results") if isinstance(data, dict) else None
        if not isinstance(results, list):
            raise ApiError("The server sent a response this app does not understand.")
        for user in results:
            code = user.get("userId")
            if code:
                students[code] = {
                    "studentNumber": user.get("studentId"),
                    "name": user.get("fullName"),
                    "email": user.get("email"),
                }
        if not results or number * PAGE_SIZE >= data.get("count", 0):
            return students
        number += 1


def save_directory(students: dict, path=DIRECTORY_FILE) -> None:
    """Write the file, keeping rows for users the server did not return."""
    merged = {**load_directory(path), **students}
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(DIRECTORY_HEADER)
        for code, info in merged.items():
            writer.writerow(
                [code, info.get("studentNumber"), info.get("name"), info.get("email")]
            )
    os.replace(temporary, path)


def download_names(client, path=DIRECTORY_FILE) -> int:
    students = fetch_students(client)
    save_directory(students, path)
    return len(students)
