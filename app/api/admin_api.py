"""Admin API calls (through the gateway), kept out of client.py to avoid merge conflicts."""

from urllib.parse import quote

from app.api.client import ApiClient

PAGE_SIZE = 20


def _id(value) -> str:
    return quote(str(value), safe="")


# Documented and available now.
def register_user(client: ApiClient, payload: dict) -> dict:
    return client._call("POST", "/api/v1/auth/register", json=payload)


# PROPOSED: not in the API documentation. The backend team must add these.
def list_users(
    client: ApiClient,
    page: int = 1,
    search: str = "",
    role: str = "",
    is_active: bool | None = None,
):
    params = {"page": page, "pageSize": PAGE_SIZE}
    if search:
        params["search"] = search
    if role:
        params["role"] = role
    if is_active is not None:
        params["isActive"] = str(is_active).lower()
    return client._call("GET", "/api/v1/auth/users", params=params)


def set_user_active(client: ApiClient, user_id: str, active: bool):
    return client._call(
        "PATCH", f"/api/v1/auth/users/{_id(user_id)}/status", json={"isActive": active}
    )


def decide_exam(client: ApiClient, exam_id: str, decision: str, remarks: str = ""):
    return client._call(
        "PATCH",
        f"/api/v1/exam/{_id(exam_id)}/approval",
        json={"decision": decision, "remarks": remarks},
    )
