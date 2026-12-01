from tkinter import ttk


class InstructorView(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")

        ttk.Label(self, text="INSTRUCTOR", font=("Segoe UI", 24, "bold")).pack(expand=True)