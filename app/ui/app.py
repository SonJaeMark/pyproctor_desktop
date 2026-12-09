import tkinter as tk
from tkinter import ttk

from app.api.client import ApiClient
from app.config import APP_NAME

from .admin_view import AdminView
from .async_utils import run_async
from .instructor_view import InstructorView
from .login import LoginFrame
from .theme import apply_theme

VIEWS = {"ADMIN": AdminView, "INSTRUCTOR": InstructorView}


class App(tk.Tk):
    def __init__(self, client: ApiClient):
        super().__init__()
        self.client = client
        self.title(APP_NAME)
        self.geometry("960x600")
        self.minsize(760, 440)
        apply_theme(self)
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
        view = VIEWS.get(user.get("role"))
        if view is None:
            # Students (or unknown roles) don't belong in this app.
            run_async(self, self.client.logout, lambda _r: None)
            self.show_login("This app is for instructors and admins. Students: use the web portal.")
            return
        self._swap(view(self, self, user))

    def sign_out(self):
        done = lambda _r: self.show_login("Signed out.")  # noqa: E731
        run_async(self, self.client.logout, done, done)