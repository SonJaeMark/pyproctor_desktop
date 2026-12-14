"""Window for changing the signed-in user's password (every role)."""
import tkinter as tk
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired

from . import theme
from .async_utils import run_async

MIN_LENGTH = 8


def validate(current: str, new: str, confirm: str) -> str | None:
    """Return a message for the first problem, or None if the form can be sent."""
    if not current or not new or not confirm:
        return "Fill in all three fields."
    if len(new) < MIN_LENGTH:
        return f"The new password must be at least {MIN_LENGTH} characters."
    if new == current:
        return "The new password must be different from the current one."
    if new != confirm:
        return "The new passwords do not match."
    return None


def failure_message(exc: Exception) -> str:
    if not isinstance(exc, ApiError):
        return "Unexpected error."
    if exc.status_code in (502, 504):
        # No answer from the Auth service: the change may or may not have been saved.
        return (
            "No reply from the server, so your password may or may not have changed. "
            "Sign out and try the new password; if it fails, use the old one."
        )
    if exc.status_code == 429 and exc.retry_after:
        return f"Too many attempts. Try again in {exc.retry_after} seconds."
    return exc.message  # 400, 403 (wrong current password), 413, 503


class ChangePasswordWindow(tk.Toplevel):
    def __init__(self, master, app):
        super().__init__(master, background=theme.BG)
        self.app = app
        self.busy = False
        self.title("Change password")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())

        box = ttk.Frame(self, padding=24)
        box.pack(fill="both", expand=True)
        self.current = tk.StringVar()
        self.new = tk.StringVar()
        self.confirm = tk.StringVar()
        self.entries = [
            self._field(box, "Current password", self.current),
            self._field(box, f"New password (at least {MIN_LENGTH} characters)", self.new),
            self._field(box, "Confirm new password", self.confirm),
        ]

        self.show = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            box, text="Show passwords", variable=self.show, command=self._toggle_show
        ).pack(anchor="w", pady=(0, 12))

        buttons = ttk.Frame(box)
        buttons.pack(fill="x")
        self.save_button = ttk.Button(
            buttons, text="Change password", style="Accent.TButton", command=self.submit
        )
        self.save_button.pack(side="right")
        self.close_button = ttk.Button(buttons, text="Cancel", command=self.close)
        self.close_button.pack(side="right", padx=8)

        self.status = tk.StringVar()
        self.status_label = ttk.Label(
            box, textvariable=self.status, style="Error.TLabel", wraplength=300
        )
        self.status_label.pack(anchor="w", pady=(12, 0))

        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Return>", lambda _e: self.submit())
        self.bind("<Escape>", lambda _e: self.close())
        self.entries[0].focus()
        self.wait_visibility()
        self.grab_set()  # modal: no signing out while a change is in flight

    def _field(self, box, label: str, variable: tk.StringVar) -> ttk.Entry:
        ttk.Label(box, text=label).pack(anchor="w")
        entry = ttk.Entry(box, textvariable=variable, show="•", width=40)
        entry.pack(pady=(0, 8))
        return entry

    def _toggle_show(self):
        for entry in self.entries:
            entry.configure(show="" if self.show.get() else "•")

    def _say(self, text: str, error: bool = True):
        self.status_label.configure(style="Error.TLabel" if error else "TLabel")
        self.status.set(text)

    def close(self):
        if not self.busy:  # stay open until the server has answered
            self.destroy()

    def submit(self):
        if self.busy or self.save_button.instate(["disabled"]):
            return
        current, new = self.current.get(), self.new.get()
        problem = validate(current, new, self.confirm.get())
        if problem:
            self._say(problem)
            return
        self.busy = True
        self.save_button.state(["disabled"])
        self.close_button.state(["disabled"])
        self._say("Changing password… the server may take a while to wake up.", error=False)
        run_async(
            self,
            lambda: self.app.client.change_password(current, new),
            self._done,
            self._failed,
        )

    def _done(self, _result):
        self.busy = False
        for variable in (self.current, self.new, self.confirm):
            variable.set("")
        self.close_button.state(["!disabled"])
        self.close_button.configure(text="Close")
        self._say("Password changed. Other devices must sign in again.", error=False)

    def _failed(self, exc):
        self.busy = False
        if isinstance(exc, SessionExpired):
            app = self.app
            self.destroy()
            app.show_login(exc.message)
            return
        self.close_button.state(["!disabled"])
        self._say(failure_message(exc))
        wait = getattr(exc, "retry_after", None)
        if wait:
            self.after(wait * 1000, lambda: self.save_button.state(["!disabled"]))
        else:
            self.save_button.state(["!disabled"])
