import tkinter as tk
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired

from .async_utils import run_async

COLUMNS = (
    ("title", "Title", 320),
    ("duration", "Minutes", 80),
    ("start", "Starts", 170),
    ("end", "Ends", 170),
    ("id", "Exam ID", 110),
)


class DashboardFrame(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app
        self.status = tk.StringVar()

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 12))
        ttk.Label(
            header,
            text=f"{user.get('fullName', '')}  ·  {user.get('role', '')}",
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")
        ttk.Button(header, text="Refresh", command=self.load).pack(side="right", padx=8)

        self.tree = ttk.Treeview(self, columns=[c[0] for c in COLUMNS], show="headings")
        for key, title, width in COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)
        ttk.Label(self, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        self.load()

    def load(self):
        self.status.set("Loading exams…")
        run_async(self, self.app.client.list_exams, self._show, self._failed)

    def _show(self, exams):
        self.tree.delete(*self.tree.get_children())
        for e in exams:
            self.tree.insert(
                "",
                "end",
                values=(
                    e.get("title", ""),
                    e.get("duration", ""),
                    e.get("startTime") or "—",
                    e.get("endTime") or "—",
                    e.get("examId", ""),
                ),
            )
        self.status.set(f"{len(exams)} exam(s)")

    def _failed(self, exc):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
        else:
            self.status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")
