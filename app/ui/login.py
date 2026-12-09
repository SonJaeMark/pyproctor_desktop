import tkinter as tk
from tkinter import ttk

from app.api.errors import ApiError

from .async_utils import run_async


class LoginFrame(ttk.Frame):
    def __init__(self, master, app, message: str = ""):
        super().__init__(master, padding=32)
        self.app = app
        self.email = tk.StringVar()
        self.password = tk.StringVar()
        self.remember = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value=message)

        box = ttk.Frame(self)
        box.place(relx=0.5, rely=0.4, anchor="center")
        ttk.Label(box, text="PyProctor", font=("Segoe UI", 20, "bold")).pack(pady=(0, 4))
        ttk.Label(box, text="Instructor & Admin sign in").pack(pady=(0, 16))
        ttk.Label(box, text="Email").pack(anchor="w")
        email_entry = ttk.Entry(box, textvariable=self.email, width=36)
        email_entry.pack(pady=(0, 8))
        ttk.Label(box, text="Password").pack(anchor="w")
        password_entry = ttk.Entry(box, textvariable=self.password, show="•", width=36)
        password_entry.pack(pady=(0, 8))
        ttk.Checkbutton(box, text="Keep me signed in on this PC", variable=self.remember).pack(
            anchor="w", pady=(0, 12)
        )
        self.button = ttk.Button(box, text="Sign in", style="Accent.TButton", command=self.submit)
        self.button.pack(fill="x")
        ttk.Label(box, textvariable=self.status, style="Error.TLabel", wraplength=280).pack(pady=10)

        password_entry.bind("<Return>", lambda _e: self.submit())
        email_entry.bind("<Return>", lambda _e: password_entry.focus())
        email_entry.focus()

    def submit(self):
        email, password = self.email.get().strip(), self.password.get()
        if not email or not password:
            self.status.set("Enter your email and password.")
            return
        self.button.state(["disabled"])
        self.status.set("Signing in…")
        self.password.set("")  # don't keep the password around
        run_async(
            self,
            lambda: self.app.client.login(email, password, self.remember.get()),
            self.app.on_login_success,
            self._failed,
        )

    def _failed(self, exc):
        self.button.state(["!disabled"])
        self.status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")
