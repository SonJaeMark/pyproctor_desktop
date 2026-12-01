import tkinter as tk
from tkinter import ttk

from app.api.client import ApiClient
from app.config import ALLOWED_ROLES, APP_NAME

from .async_utils import run_async
from .dashboard import DashboardFrame
from .login import LoginFrame


class App(tk.Tk):
    def __init__(self, client: ApiClient):
        super().__init__()
        self.client = client
        self.title(APP_NAME)
        self.geometry("960x600")
        self.minsize(760, 440)
        self._frame: ttk.Frame | None = None
        self.show_login(resume=True)

    def _swap(self, frame: ttk.Frame):
        if self._frame is not None:
            self._frame.destroy()
        self._frame = frame
        frame.pack(fill="both", expand=True)

    def show_login(self, message: str = "", resume: bool = False):
        self._swap(LoginFrame(self, self, message))
        if resume:
            run_async(self, self.client.resume, self._resumed, lambda _e: None)

    def _resumed(self, user):
        if user:
            self.on_login_success(user)

    def on_login_success(self, user: dict):
        if user.get("role") not in ALLOWED_ROLES:
            # The server enforces permissions; this just keeps students out of the wrong app.
            run_async(self, self.client.logout, lambda _r: None)
            self.show_login("This app is for instructors and admins. Students: use the web portal.")
            return
        self._swap(DashboardFrame(self, self, user))

    def sign_out(self):
        done = lambda _r: self.show_login("Signed out.")  # noqa: E731
        run_async(self, self.client.logout, done, done)
