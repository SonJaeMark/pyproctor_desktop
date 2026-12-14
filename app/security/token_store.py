"""Token handling.

- Access token: kept in memory only.
- Refresh token: kept in memory; saved to the OS credential vault (Windows Credential
  Manager) only if the user ticks "Keep me signed in".
- If no vault is available (e.g. inside the Linux dev container) persistence is skipped.
"""
import threading

import keyring
from keyring.errors import KeyringError

from app.config import KEYRING_SERVICE

_KEY = "refresh_token"


class TokenStore:
    def __init__(self, persist: bool = True):
        self._persist = persist
        self._lock = threading.Lock()
        self._access: str | None = None
        self._refresh: str | None = None
        self._loaded = False
        self._remember = False  # True when the refresh token belongs in the vault

    @property
    def access_token(self) -> str | None:
        return self._access

    @property
    def refresh_token(self) -> str | None:
        with self._lock:
            if self._refresh is None and self._persist and not self._loaded:
                self._loaded = True
                try:
                    self._refresh = keyring.get_password(KEYRING_SERVICE, _KEY)
                    self._remember = self._refresh is not None
                except KeyringError:
                    self._refresh = None
            return self._refresh

    def save(self, access: str, refresh: str | None, remember: bool = False) -> None:
        with self._lock:
            self._access, self._refresh, self._loaded = access, refresh, True
            self._remember = remember
            if remember and self._persist and refresh:
                try:
                    keyring.set_password(KEYRING_SERVICE, _KEY, refresh)
                except KeyringError:
                    pass

    def replace(self, access: str, refresh: str) -> None:
        """Swap in a new token pair, keeping the "Keep me signed in" choice."""
        self.save(access, refresh, self._remember)

    def set_access(self, access: str) -> None:
        self._access = access

    def clear(self) -> None:
        with self._lock:
            self._access = self._refresh = None
            self._loaded = True
            if self._persist:
                try:
                    keyring.delete_password(KEYRING_SERVICE, _KEY)
                except KeyringError:
                    pass
