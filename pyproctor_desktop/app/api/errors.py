class ApiError(Exception):
    def __init__(self, message: str, status_code: int = 0, retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after  # seconds, from a 429


class SessionExpired(ApiError):
    """Access token rejected and could not be refreshed: the user must sign in again."""

    def __init__(self, message: str = "Your session has expired. Please sign in again."):
        super().__init__(message, 401)
