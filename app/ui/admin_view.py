#!/usr/bin/env python3
"""Admin screens, using the same cards and theme as the instructor side."""

import tkinter as tk
from tkinter import messagebox, ttk

from app.admin_forms import register_payload
from app.api import admin_api as api
from app.api.errors import ApiError, SessionExpired

from . import theme
from .async_utils import run_async
from .instructor_view import InstructorView
from .my_exams import as_list, format_questions
from .scores import when
from .user_management import UsersWindow


def error_text(exc) -> str:
    if not isinstance(exc, ApiError):
        return str(exc) if isinstance(exc, ValueError) else "Unexpected error."
    if exc.status_code in (404, 405):
        return f"Not available: the server has no support for this yet (HTTP {exc.status_code})."
    return exc.message


class AdminView(ttk.Frame):
    # Reuse the instructor's layout helpers so both sides look the same.
    _build_scroll_area = InstructorView._build_scroll_area
    _wheel = InstructorView._wheel
    _card = InstructorView._card
    _field = InstructorView._field
    _footer = InstructorView._footer
    _failed = InstructorView._failed

    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app
        self.user = user

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")
        ttk.Button(header, text="Exam Approval", command=lambda: ApprovalWindow(self, app)).pack(
            side="right", padx=8
        )
        ttk.Button(
            header, text="Manage Accounts", command=lambda: UsersWindow(self, app, user)
        ).pack(side="right")

        self._build_scroll_area()
        self._build_register_form()

    def destroy(self):
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.unbind_all(sequence)
        super().destroy()

    def _build_register_form(self):
        card = self._card("Register an Account")
        ttk.Label(card, text="Role", style="Muted.Card.TLabel").pack(anchor="w")
        self.role = tk.StringVar(value="Student")
        picker = ttk.Combobox(
            card, textvariable=self.role, values=("Student", "Instructor"), state="readonly"
        )
        picker.pack(anchor="w", pady=(0, 10))
        picker.bind("<<ComboboxSelected>>", lambda _e: self._build_role_fields())

        self.fields = {}
        for key, label in (
            ("firstName", "First name"),
            ("middleName", "Middle name (required for instructors)"),
            ("lastName", "Last name"),
        ):
            self.fields[key] = tk.StringVar()
            self._field(card, label, self.fields[key])
        self.fields["password"] = tk.StringVar()
        ttk.Label(card, text="Temporary password", style="Muted.Card.TLabel").pack(anchor="w")
        ttk.Entry(card, textvariable=self.fields["password"], show="•").pack(fill="x", pady=(0, 10))
        self.role_box = ttk.Frame(card, style="Card.TFrame")
        self.role_box.pack(fill="x")
        self._build_role_fields()
        self.button, self.status = self._footer(card, "Create account", self.register)

    def _build_role_fields(self):
        for child in self.role_box.winfo_children():
            child.destroy()
        for key in ("program", "yearLevel", "block", "subjects"):
            self.fields.pop(key, None)
        if self.role.get() == "Student":
            wanted = (
                ("program", "Program (e.g. BSIT)"),
                ("yearLevel", "Year level"),
                ("block", "Block (e.g. 1)"),
            )
        else:
            wanted = (("subjects", "Subjects (comma separated)"),)
        for key, label in wanted:
            self.fields[key] = tk.StringVar()
            self._field(self.role_box, label, self.fields[key])

    def register(self):
        form = {key: var.get() for key, var in self.fields.items()}
        form["role"] = self.role.get()
        try:
            payload = register_payload(form)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.button.state(["disabled"])
        self.status.set("Creating account… the server may take a moment to wake up.")
        run_async(
            self,
            lambda: api.register_user(self.app.client, payload),
            self._registered,
            lambda exc: self._failed(exc, self.button, self.status),
        )

    def _registered(self, data):
        self.button.state(["!disabled"])
        for var in self.fields.values():
            var.set("")
        data = data or {}
        email = data.get("email", "")
        self.clipboard_clear()
        self.clipboard_append(email)
        self.status.set(f"Account created: {email} (email copied).")
        messagebox.showinfo(
            "Account created", f"{data.get('fullName', '')}\nEmail: {email}", parent=self
        )


class ListWindow(tk.Toplevel):
    """A window with a status line, a Refresh button and a table."""

    def __init__(self, master, app, title: str, columns: dict):
        super().__init__(master, background=theme.BG)
        self.app = app
        self.title(title)
        self.geometry("820x600")
        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        self.status = tk.StringVar()
        ttk.Label(top, textvariable=self.status, wraplength=650).pack(side="left")
        ttk.Button(top, text="Refresh", command=self.load).pack(side="right")
        self.table = ttk.Treeview(
            self, columns=list(columns), show="headings", height=8, selectmode="browse"
        )
        for key, (label, width) in columns.items():
            self.table.heading(key, text=label)
            self.table.column(key, width=width)
        self.table.pack(fill="x", padx=12)

    def run(self, fn, on_ok):
        def done(data):
            try:
                on_ok(data)
            except ValueError as exc:
                self.status.set(str(exc))

        run_async(self, fn, done, self._failed)

    def _failed(self, exc):
        if isinstance(exc, SessionExpired):
            app = self.app
            self.destroy()
            app.show_login(exc.message)
            return
        self.status.set(error_text(exc))


class AccountsWindow(ListWindow):
    def __init__(self, master, app, user: dict):
        columns = {
            "name": ("Name", 230),
            "email": ("Email", 280),
            "role": ("Role", 120),
            "active": ("Active", 80),
        }
        super().__init__(master, app, "Manage Accounts", columns)
        self.me = user.get("userId")
        bar = ttk.Frame(self, padding=12)
        bar.pack(fill="x")
        ttk.Button(
            bar, text="Activate", style="Accent.TButton", command=lambda: self.set_active(True)
        ).pack(side="right")
        ttk.Button(bar, text="Deactivate", command=lambda: self.set_active(False)).pack(
            side="right", padx=8
        )
        self.load()

    def load(self):
        self.status.set("Loading accounts…")
        self.run(lambda: api.list_users(self.app.client), self._loaded)

    def _loaded(self, data):
        users = as_list(data, "users")
        self.table.delete(*self.table.get_children())
        for u in users:
            active = {True: "Yes", False: "No"}.get(u.get("isActive"), "—")
            self.table.insert(
                "",
                "end",
                iid=u.get("userId"),
                values=(u.get("fullName", ""), u.get("email", ""), u.get("role", ""), active),
            )
        self.status.set(f"Total accounts: {len(users)}")

    def set_active(self, active: bool):
        selection = self.table.selection()
        if not selection:
            self.status.set("Click an account first.")
            return
        user_id = selection[0]
        if user_id == self.me and not active:
            self.status.set("You cannot deactivate your own account.")
            return
        verb = "Activate" if active else "Deactivate"
        name = self.table.set(user_id, "name")
        if not messagebox.askyesno(verb, f"{verb} {name}?", parent=self):
            return
        self.status.set("Saving…")
        self.run(
            lambda: api.set_user_active(self.app.client, user_id, active),
            lambda _r: self.load(),
        )


class ApprovalWindow(ListWindow):
    def __init__(self, master, app):
        columns = {
            "title": ("Title", 280),
            "duration": ("Minutes", 70),
            "start": ("Start", 150),
            "end": ("End", 150),
            "state": ("Status", 100),
        }
        super().__init__(master, app, "Exam Approval", columns)
        self.selected: str | None = None
        self.table.bind("<<TreeviewSelect>>", lambda _e: self.open_selected())
        bar = ttk.Frame(self, padding=(12, 8))
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, text="Remarks").pack(side="left")
        self.remarks = tk.StringVar()
        ttk.Entry(bar, textvariable=self.remarks).pack(side="left", fill="x", expand=True, padx=8)
        for text, decision, style in (
            ("Approve", "APPROVED", "Accent.TButton"),
            ("Needs revision", "REVISED", "TButton"),
            ("Reject", "REJECTED", "TButton"),
        ):
            ttk.Button(bar, text=text, style=style, command=lambda d=decision: self.decide(d)).pack(
                side="left", padx=2
            )
        self.detail = tk.Text(self, wrap="word", background=theme.CARD, state="disabled")
        self.detail.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        self.load()

    def load(self):
        self.status.set("Loading exams…")
        self.run(self.app.client.list_exams, self._loaded)

    def _loaded(self, data):
        exams = as_list(data, "exams")
        self.selected = None
        self.table.delete(*self.table.get_children())
        self._show("")
        for e in exams:
            self.table.insert(
                "",
                "end",
                iid=e.get("examId"),
                values=(
                    e.get("title", ""),
                    e.get("duration", ""),
                    when(e.get("startTime")),
                    when(e.get("endTime")),
                    e.get("approvalStatus") or e.get("status") or "—",
                ),
            )
        self.status.set(f"Total exams: {len(exams)}. Click one to review its questions.")

    def open_selected(self):
        selection = self.table.selection()
        if not selection:
            return
        exam_id = self.selected = selection[0]
        self._show("Loading questions…")

        def done(data):
            if exam_id == self.selected:  # ignore a slow reply for an earlier click
                self._show(format_questions(as_list(data, "questions")))

        self.run(lambda: self.app.client.list_questions(exam_id), done)

    def decide(self, decision: str):
        exam_id, remarks = self.selected, self.remarks.get().strip()
        if not exam_id:
            self.status.set("Click an exam first.")
            return
        if decision != "APPROVED" and not remarks:
            self.status.set("Write a remark so the instructor knows why.")
            return
        title = self.table.set(exam_id, "title")
        if not messagebox.askyesno("Confirm", f"Mark “{title}” as {decision}?", parent=self):
            return

        def done(_result):
            self.remarks.set("")
            self.load()

        self.status.set("Saving…")
        self.run(lambda: api.decide_exam(self.app.client, exam_id, decision, remarks), done)

    def _show(self, text: str):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")
