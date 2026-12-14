"""Thin client for the PyProctor API gateway. Never talks to the microservices directly."""
import threading

import httpx

from app.config import REQUEST_TIMEOUT
from app.security.token_store import TokenStore

from .errors import ApiError, SessionExpired


class ApiClient:
    def __init__(
        self,
        base_url: str,
        token_store: TokenStore | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = REQUEST_TIMEOUT,
    ):
        self._store = token_store or TokenStore()
        self._refresh_lock = threading.RLock()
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

    def change_password(self, current_password: str, new_password: str) -> None:
        """Any role. The server revokes every old refresh token and returns a new pair."""
        # Hold the refresh lock so no other thread refreshes with a token being revoked.
        with self._refresh_lock:
            data = self._call(
                "POST",
                "/api/v1/auth/change-password",
                json={"currentPassword": current_password, "newPassword": new_password},
            )
            self._store.replace(data["accessToken"], data["refreshToken"])

    def list_students(self, page: int, page_size: int) -> dict:
        """ADMIN only."""
        return self._call(
            "GET",
            "/api/v1/auth/users",
            params={"role": "STUDENT", "page": page, "pageSize": page_size},
        )

    # ------------------------------------------------------------ exams
    def list_exams(self) -> list:
        return self._call("GET", "/api/v1/exam")

    def list_results(self, exam_id: str):
        return self._call("GET", f"/api/v2/exam/{exam_id}/results")

    def get_attempt(self, attempt_id: str) -> dict:
        """Saved answers for one attempt; also carries studentEmail."""
        return self._call("GET", f"/api/v1/exam/sessions/{attempt_id}")

    def list_questions(self, exam_id: str):
        return self._call("GET", f"/api/v1/exam/{exam_id}/questions")

    def create_exam(self, payload: dict) -> dict:
        return self._call("POST", "/api/v1/exam", json=payload)

    def add_question(self, exam_id: str, payload: dict) -> dict:
        return self._call("POST", f"/api/v1/exam/{exam_id}/questions", json=payload)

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
        with self._refresh_lock:
            # Read inside the lock: a password change may have just replaced it.
            refresh = self._store.refresh_token
            if not refresh:
                return False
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
        retry_after = resp.headers.get("Retry-After", "")
        raise ApiError(
            message or f"Request failed (HTTP {resp.status_code}).",
            resp.status_code,
            int(retry_after) if retry_after.isdigit() else None,
        )
