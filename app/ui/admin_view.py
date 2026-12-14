import tkinter as tk
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired
from app.student_names import download_names

from .async_utils import run_async
from .change_password import ChangePasswordWindow
from .scores import DIRECTORY_FILE


class AdminView(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")
        ttk.Button(
            header, text="Change password", command=lambda: ChangePasswordWindow(self, app)
        ).pack(side="right", padx=8)

        body = ttk.Frame(self)
        body.pack(expand=True)
        ttk.Label(body, text="ADMIN", font=("Segoe UI", 24, "bold")).pack(pady=(0, 16))
        self.button = ttk.Button(
            body, text="Download student names", style="Accent.TButton", command=self.download
        )
        self.button.pack()
        self.status = tk.StringVar(value="Lets the score window show student names on this PC.")
        ttk.Label(body, textvariable=self.status, wraplength=600, justify="center").pack(pady=12)

    def download(self):
        self.button.state(["disabled"])
        self.status.set("Downloading… this can take a few minutes if there are many students.")
        run_async(self, lambda: download_names(self.app.client), self._done, self._failed)

    def _done(self, count: int):
        self.button.state(["!disabled"])
        self.status.set(f"Saved {count} students to {DIRECTORY_FILE}.")

    def _failed(self, exc):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        self.button.state(["!disabled"])
        if isinstance(exc, ApiError):
            self.status.set(f"{exc.message} Press the button to try again.")
        else:
            self.status.set(f"Could not save {DIRECTORY_FILE}.")
