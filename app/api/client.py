"""Thin client for the PyProctor API gateway. Never talks to the microservices directly."""

import threading

import httpx

from app.config import REQUEST_TIMEOUT
from app.security.token_store import TokenStore

from .errors import ApiError, SessionExpired


def _as_list(data) -> list:
    """Accept either [...] or {"results": [...]} / {"users": [...]} from the server."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("results") or data.get("users") or data.get("exams") or []
    return []


class ApiClient:
    def __init__(
        self,
        base_url: str,
        token_store: TokenStore | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = REQUEST_TIMEOUT,
    ):
        self._store = token_store or TokenStore()
        self._refresh_lock = threading.Lock()
        self._http = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            verify=True,  # never disable TLS verification
            follow_redirects=False,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    # ------------------------------------------------------------ auth
    def login(self, email: str, password: str, remember: bool = False) -> dict:
        data = self._call(
            "POST", "/api/v1/auth/login", auth=False, json={"email": email, "password": password}
        )
        self._store.save(data["accessToken"], data.get("refreshToken"), remember)
        return self.me()

    def resume(self) -> dict | None:
        """Silent sign-in using a refresh token saved in the OS vault."""
        if not self._store.refresh_token or not self._try_refresh():
            return None
        return self.me()

    def me(self) -> dict:
        return self._call("GET", "/api/v1/auth/me")

    def logout(self) -> None:
        refresh = self._store.refresh_token
        try:
            self._call("POST", "/api/v1/auth/logout", json={"refreshToken": refresh or ""})
        except ApiError:
            pass  # always clear local state, even if the server call failed
        finally:
            self._store.clear()

    # ------------------------------------------------------------ exams
    def list_exams(self) -> list:
        return self._call("GET", "/api/v1/exam")

    def list_results(self, exam_id: str):
        return self._call("GET", f"/api/v1/results/exams/{exam_id}/")

    def list_questions(self, exam_id: str):
        return self._call("GET", f"/api/v1/exam/{exam_id}/questions")

    def create_exam(self, payload: dict) -> dict:
        return self._call("POST", "/api/v1/exam", json=payload)

    def add_question(self, exam_id: str, payload: dict) -> dict:
        return self._call("POST", f"/api/v1/exam/{exam_id}/questions", json=payload)

        # ------------------------------------------------------------ admin

    def register_user(self, payload: dict) -> dict:
        """Documented: POST /api/v1/auth/register with an ADMIN bearer token."""
        return self._call("POST", "/api/v1/auth/register", json=payload)

    # NOTE: the two endpoints below are NOT in the PDF yet. Confirm with the Auth owner.
    def list_users(self) -> list:
        return _as_list(self._call("GET", "/api/v1/auth/users"))

    def set_user_active(self, user_id: str, active: bool) -> dict:
        return self._call("PATCH", f"/api/v1/auth/users/{user_id}", json={"isActive": active})

    # NOTE: not in the PDF yet. Confirm with the Exam owner.
    def list_exams_for_review(self) -> list:
        return _as_list(self._call("GET", "/api/v1/exams"))

    def set_exam_status(self, exam_id: str, status: str) -> dict:
        # status: PENDING | APPROVED | REJECTED | REVISED
        return self._call("PATCH", f"/api/v1/exams/{exam_id}/status", json={"status": status})

    # ------------------------------------------------------------ internals
    def _call(self, method: str, path: str, auth: bool = True, **kwargs):
        resp = self._send(method, path, auth, **kwargs)
        if resp.status_code == 401 and auth and self._try_refresh():
            resp = self._send(method, path, auth, **kwargs)
        return self._parse(resp, auth)

    def _send(self, method: str, path: str, auth: bool, **kwargs) -> httpx.Response:
        headers = {}
        if auth:
            token = self._store.access_token
            if not token:
                raise SessionExpired("You are not signed in.")
            headers["Authorization"] = f"Bearer {token}"
        try:
            return self._http.request(method, path, headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiError(
                "The server took too long to respond. It may be waking up; try again.", 504
            ) from exc
        except httpx.HTTPError as exc:
            raise ApiError("Cannot reach the server. Check your connection.", 502) from exc

    def _try_refresh(self) -> bool:
        refresh = self._store.refresh_token
        if not refresh:
            return False
        with self._refresh_lock:
            resp = self._send("POST", "/api/v1/auth/refresh", False, json={"refreshToken": refresh})
        if resp.status_code != 200:
            self._store.clear()
            return False
        try:
            self._store.set_access(resp.json()["accessToken"])
        except (ValueError, KeyError):
            self._store.clear()
            return False
        return True

    @staticmethod
    def _parse(resp: httpx.Response, auth: bool):
        if resp.status_code == 204:
            return None
        try:
            body = resp.json()
        except ValueError:
            body = None
        if resp.is_success:
            return body
        message = body.get("error") if isinstance(body, dict) else None
        if resp.status_code == 401 and auth:
            raise SessionExpired
        raise ApiError(message or f"Request failed (HTTP {resp.status_code}).", resp.status_code)
