import os
import sys
from urllib.parse import urlparse

APP_NAME = "PyProctor"
KEYRING_SERVICE = "PyProctorDesktop"
DEFAULT_GATEWAY_URL = "https://pyproctor-anti-cheat.onrender.com"
# Render free-tier services can take 30s+ to wake up.
REQUEST_TIMEOUT = 30.0
# Only these roles may use the desktop app (students use the web portal).
ALLOWED_ROLES = {"INSTRUCTOR", "ADMIN"}


def gateway_url() -> str:
    """Gateway base URL. The packaged .exe always uses the built-in URL; the env
    override exists for development only. Plain http is allowed for localhost only."""
    if getattr(sys, "frozen", False):
        return DEFAULT_GATEWAY_URL
    url = os.environ.get("PYPROCTOR_GATEWAY_URL", DEFAULT_GATEWAY_URL).strip().rstrip("/")
    parts = urlparse(url)
    is_local = parts.hostname in {"localhost", "127.0.0.1"}
    if parts.scheme != "https" and not (parts.scheme == "http" and is_local):
        raise RuntimeError("PYPROCTOR_GATEWAY_URL must use https (http is allowed for localhost only)")
    return url
