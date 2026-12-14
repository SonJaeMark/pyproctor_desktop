import csv
import time

import jwt
from django.conf import settings
from django.test import TestCase

from .models import Attempt, Exam


def bearer(role, sub, **claims):
    now = int(time.time())
    payload = {
        "sub": sub, "uid": f"uid-{sub}", "role": role, "iat": now, "exp": now + 600,
        "iss": getattr(settings, "JWT_ISSUER", None) or "pyproctor-auth-service",
        **claims,
    }
    token = jwt.encode(
        payload, settings.JWT_SIGNING_SECRET,
        algorithm=getattr(settings, "JWT_ALGORITHM", "HS256"),
    )
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


class StudentNameTests(TestCase):
    def setUp(self):
        Exam.objects.create(
            exam_id="exm_1", title="Quiz", duration=60, status=Exam.Status.ACTIVE,
            instructor_id="usr_i", specific_student_ids=["424001234"],
        )
        self.student = bearer(
            "STUDENT", "usr_s", studentId="424001234",
            fullName="Juan Boni Dela Cruz", email="424001234@ntc.edu.ph",
        )
        self.instructor = bearer("INSTRUCTOR", "usr_i")

    def start(self):
        return self.client.post(
            "/api/v1/exam/exm_1/sessions/start", {}, "application/json",
            secure=True, **self.student
        )

    def test_name_from_token_reaches_results_and_csv(self):
        attempt_id = self.start().json()["attemptId"]
        self.client.post(
            f"/api/v1/exam/sessions/{attempt_id}/submit", {}, "application/json",
            secure=True, **self.student
        )
        results = self.client.get(
            "/api/v2/exam/exm_1/results", secure=True, **self.instructor
        ).json()["results"]
        self.assertEqual(results[0]["studentName"], "Juan Boni Dela Cruz")
        export = self.client.get(
            "/api/v2/exam/exm_1/results/export", secure=True, **self.instructor
        )
        row = next(csv.DictReader(export.content.decode().splitlines()))
        self.assertEqual(row["student_name"], "Juan Boni Dela Cruz")
        self.assertEqual(row["submitted_at"], results[0]["submittedAt"])

    def test_resume_fills_a_missing_name(self):
        self.start()
        Attempt.objects.update(student_name="")
        self.assertEqual(self.start().status_code, 200)
        self.assertEqual(Attempt.objects.get().student_name, "Juan Boni Dela Cruz")
