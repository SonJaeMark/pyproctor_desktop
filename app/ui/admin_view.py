import random
import tkinter as tk
from tkinter import messagebox, ttk

from app.api.errors import ApiError, SessionExpired

from .async_utils import run_async

EXAM_STATUSES = ("PENDING", "APPROVED", "REJECTED", "REVISED")
PROGRAMS = ("BSIT", "BSCS", "BSIS", "BSCpE")  # edit to match your school's programs
YEAR_LEVELS = ("1", "2", "3", "4")
EMAIL_DOMAIN = "@ntc.edu.ph"
STUDENT_ID_MIN = 424001234
STUDENT_ID_MAX = 424009999


def _friendly(exc) -> str:
    if isinstance(exc, ApiError):
        if exc.status_code in (404, 405):
            return f"This feature is not available on the server yet (HTTP {exc.status_code})."
        return exc.message
    return "Unexpected error."


def _make_tree(parent, columns):
    """columns: list of (key, heading, width). Returns a Treeview with a scrollbar."""
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, pady=(8, 0))
    tree = ttk.Treeview(
        frame, columns=[c[0] for c in columns], show="headings", selectmode="browse"
    )
    for key, heading, width in columns:
        tree.heading(key, text=heading)
        tree.column(key, width=width, anchor="w")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return tree


class AdminView(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app
        self.client = app.client
        self.user = user

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Label(header, text="  (Admin)").pack(side="left")
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, pady=(12, 0))

        self.register_tab = RegisterTab(notebook, self)
        self.users_tab = UsersTab(notebook, self)
        self.exams_tab = ExamsTab(notebook, self)
        notebook.add(self.register_tab, text="Register account")
        notebook.add(self.users_tab, text="Accounts")
        notebook.add(self.exams_tab, text="Exam approvals")

        self.users_tab.load()
        self.exams_tab.load()

    def fail(self, exc, status: tk.StringVar):
        """Shared error handler: expired session -> login screen, otherwise show message."""
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        status.set(_friendly(exc))


# --------------------------------------------------------------------------- Register
class RegisterTab(ttk.Frame):
    def __init__(self, parent, view: AdminView):
        super().__init__(parent, padding=16)
        self.view = view
        self.status = tk.StringVar()
        self._used: set[str] = set()  # student IDs already taken
        self._ids_known = False  # True once the accounts list loaded

        self.role = tk.StringVar(value="INSTRUCTOR")
        self.first = tk.StringVar()
        self.middle = tk.StringVar()
        self.last = tk.StringVar()
        self.email = tk.StringVar()
        self.password = tk.StringVar()
        self.student_id = tk.StringVar()
        self.program = tk.StringVar(value=PROGRAMS[0])
        self.year = tk.StringVar(value=YEAR_LEVELS[0])

        form = ttk.Frame(self)
        form.pack(anchor="nw")
        self._row = 0

        role_box = self._field(
            form,
            "Role",
            ttk.Combobox,
            self.role,
            values=("INSTRUCTOR", "STUDENT"),
            state="readonly",
        )
        role_box.bind("<<ComboboxSelected>>", lambda _e: self._sync_fields())
        self._field(form, "First name", ttk.Entry, self.first)
        self._field(form, "Middle name (optional)", ttk.Entry, self.middle)
        self._field(form, "Last name", ttk.Entry, self.last)
        self.email_w = self._field(form, "NTC email", ttk.Entry, self.email)
        self._field(form, "Temporary password", ttk.Entry, self.password, show="•")
        self.sid_w = self._field(form, "Student ID (auto)", ttk.Entry, self.student_id)
        self.prog_w = self._field(
            form, "Program", ttk.Combobox, self.program, values=PROGRAMS, state="readonly"
        )
        self.year_w = self._field(
            form, "Year level", ttk.Combobox, self.year, values=YEAR_LEVELS, state="readonly"
        )

        self.button = ttk.Button(self, text="Create account", command=self.submit)
        self.button.pack(anchor="w", pady=(14, 4))
        ttk.Label(self, textvariable=self.status, wraplength=520).pack(anchor="w")
        self._sync_fields()
        self._refresh_ids()

    def _field(self, form, label, widget_cls, var, **kw):
        ttk.Label(form, text=label).grid(row=self._row, column=0, sticky="w", pady=4, padx=(0, 12))
        w = widget_cls(form, width=34, textvariable=var, **kw)
        w.grid(row=self._row, column=1, sticky="w", pady=4)
        self._row += 1
        return w

    def _sync_fields(self):
        is_student = self.role.get() == "STUDENT"
        self.email_w.configure(state="disabled" if is_student else "normal")
        self.sid_w.configure(state="readonly" if is_student else "disabled")
        self.prog_w.configure(state="readonly" if is_student else "disabled")
        self.year_w.configure(state="readonly" if is_student else "disabled")
        if is_student and not self.student_id.get():
            self._assign_id()

    # ---- student ID generation
    def _pick_id(self):
        """Lowest free ID if we know the existing ones, otherwise a random free ID."""
        if self._ids_known:
            for n in range(STUDENT_ID_MIN, STUDENT_ID_MAX + 1):
                if str(n) not in self._used:
                    return str(n)
            return None
        for _ in range(500):
            s = str(random.randint(STUDENT_ID_MIN, STUDENT_ID_MAX))
            if s not in self._used:
                return s
        return None

    def _assign_id(self):
        new = self._pick_id()
        self.student_id.set(new or "")

    def _refresh_ids(self):
        run_async(self, self.view.client.list_users, self._ids_loaded, lambda _e: None)

    def _ids_loaded(self, users):
        for u in users:
            candidates = (str(u.get("studentId") or ""), str(u.get("email") or "").split("@")[0])
            for c in candidates:
                if c.isdigit() and STUDENT_ID_MIN <= int(c) <= STUDENT_ID_MAX:
                    self._used.add(c)
        self._ids_known = True
        if self.role.get() == "STUDENT" and (
            not self.student_id.get() or self.student_id.get() in self._used
        ):
            self._assign_id()

    @staticmethod
    def _is_duplicate(exc: ApiError) -> bool:
        msg = exc.message.lower()
        if exc.status_code == 409:
            return True
        return exc.status_code in (400, 422) and any(
            w in msg for w in ("exist", "duplicate", "already", "taken")
        )

    # ---- submit
    def _build_payload(self):
        """Returns (payload, error_message)."""
        role = self.role.get()
        first, last = self.first.get().strip(), self.last.get().strip()
        middle, password = self.middle.get().strip(), self.password.get()
        if not first or not last:
            return None, "First name and last name are required."
        if len(password) < 8:
            return None, "Password must be at least 8 characters."

        payload = {"role": role, "firstName": first, "lastName": last, "password": password}
        if middle:
            payload["middleName"] = middle

        if role == "INSTRUCTOR":
            email = self.email.get().strip().lower()
            if not email.endswith(EMAIL_DOMAIN) or len(email) <= len(EMAIL_DOMAIN):
                return None, f"Instructor email must end with {EMAIL_DOMAIN}."
            payload["email"] = email
        else:
            sid = self.student_id.get().strip()
            if not sid.isdigit() or not (STUDENT_ID_MIN <= int(sid) <= STUDENT_ID_MAX):
                return None, (
                    f"No free student ID available in {STUDENT_ID_MIN} to {STUDENT_ID_MAX}."
                )
            payload["studentId"] = sid
            payload["email"] = f"{sid}{EMAIL_DOMAIN}"
            payload["program"] = self.program.get()
            payload["yearLevel"] = int(self.year.get())
        return payload, ""

    def submit(self):
        payload, error = self._build_payload()
        if error:
            self.status.set(error)
            return
        self.button.state(["disabled"])
        self.status.set("Creating account… (the server may be waking up)")
        self.password.set("")  # don't keep the password around
        run_async(self, lambda: self._do_register(payload), self._ok, self._failed)

    def _do_register(self, payload: dict):
        """Runs in a worker thread: no Tk widgets or Tk variables in here."""
        is_student = payload["role"] == "STUDENT"
        for attempt in range(5):
            try:
                return self.view.client.register_user(payload), payload
            except ApiError as exc:
                if not (is_student and attempt < 4 and self._is_duplicate(exc)):
                    raise
                self._used.add(payload["studentId"])
                new = self._pick_id()
                if new is None:
                    raise
                payload["studentId"] = new
                payload["email"] = f"{new}{EMAIL_DOMAIN}"

    def _ok(self, data):
        result, payload = data
        self.button.state(["!disabled"])
        name = (result or {}).get("fullName", "account")
        message = f"Created: {name} ({(result or {}).get('role', '')})"
        sid = payload.get("studentId")
        if sid:
            self._used.add(sid)
            message += f". Student ID: {sid}, email: {payload['email']}"
        self.status.set(message)
        for var in (self.first, self.middle, self.last, self.email):
            var.set("")
        self.student_id.set("")
        if self.role.get() == "STUDENT":
            self._assign_id()
        self._refresh_ids()
        self.view.users_tab.load()

    def _failed(self, exc):
        self.button.state(["!disabled"])
        self.view.fail(exc, self.status)


# --------------------------------------------------------------------------- Accounts
class UsersTab(ttk.Frame):
    def __init__(self, parent, view: AdminView):
        super().__init__(parent, padding=12)
        self.view = view
        self.status = tk.StringVar()

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Refresh", command=self.load).pack(side="left")
        ttk.Button(bar, text="Activate", command=lambda: self.set_active(True)).pack(
            side="left", padx=6
        )
        ttk.Button(bar, text="Deactivate", command=lambda: self.set_active(False)).pack(side="left")
        self.tree = _make_tree(
            self,
            [
                ("email", "Email", 260),
                ("name", "Name", 220),
                ("role", "Role", 110),
                ("active", "Active", 70),
            ],
        )
        ttk.Label(self, textvariable=self.status, wraplength=700).pack(anchor="w", pady=(8, 0))

    def load(self):
        self.status.set("Loading accounts…")
        run_async(
            self,
            self.view.client.list_users,
            self._loaded,
            lambda e: self.view.fail(e, self.status),
        )

    def _loaded(self, users):
        self.tree.delete(*self.tree.get_children())
        for i, u in enumerate(users):
            active = u.get("isActive")
            shown = "Yes" if active is True else "No" if active is False else "—"
            self.tree.insert(
                "",
                "end",
                iid=str(u.get("userId") or i),
                values=(u.get("email", ""), u.get("fullName", ""), u.get("role", ""), shown),
            )
        self.status.set(f"{len(users)} account(s).")

    def set_active(self, active: bool):
        selected = self.tree.selection()
        if not selected:
            self.status.set("Select an account first.")
            return
        user_id = selected[0]
        if user_id == self.view.user.get("userId"):
            self.status.set("You cannot change your own account.")
            return
        email = self.tree.set(user_id, "email")
        verb = "activate" if active else "deactivate"
        if not messagebox.askyesno("Confirm", f"Do you want to {verb} {email}?"):
            return
        self.status.set("Saving…")
        run_async(
            self,
            lambda: self.view.client.set_user_active(user_id, active),
            lambda _r: self.load(),
            lambda e: self.view.fail(e, self.status),
        )


# --------------------------------------------------------------------------- Exam approvals
class ExamsTab(ttk.Frame):
    def __init__(self, parent, view: AdminView):
        super().__init__(parent, padding=12)
        self.view = view
        self.status = tk.StringVar()
        self.filter = tk.StringVar(value="ALL")
        self._exams: list = []

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Button(bar, text="Refresh", command=self.load).pack(side="left")
        ttk.Button(bar, text="Approve", command=lambda: self.set_status("APPROVED")).pack(
            side="left", padx=(12, 6)
        )
        ttk.Button(bar, text="Reject", command=lambda: self.set_status("REJECTED")).pack(
            side="left"
        )
        ttk.Button(bar, text="Needs revision", command=lambda: self.set_status("REVISED")).pack(
            side="left", padx=6
        )
        flt = ttk.Combobox(
            bar,
            textvariable=self.filter,
            width=12,
            state="readonly",
            values=("ALL",) + EXAM_STATUSES,
        )
        flt.pack(side="right")
        ttk.Label(bar, text="Show:").pack(side="right", padx=(0, 6))
        flt.bind("<<ComboboxSelected>>", lambda _e: self._render())

        self.tree = _make_tree(
            self,
            [
                ("title", "Title", 280),
                ("status", "Status", 100),
                ("start", "Start", 160),
                ("end", "End", 160),
            ],
        )
        ttk.Label(self, textvariable=self.status, wraplength=700).pack(anchor="w", pady=(8, 0))

    def load(self):
        self.status.set("Loading exams…")
        run_async(
            self,
            self.view.client.list_exams_for_review,
            self._loaded,
            lambda e: self.view.fail(e, self.status),
        )

    def _loaded(self, exams):
        self._exams = exams
        self._render()

    def _render(self):
        wanted = self.filter.get()
        self.tree.delete(*self.tree.get_children())
        shown = 0
        for i, e in enumerate(self._exams):
            status = str(e.get("status") or "").upper()
            if wanted != "ALL" and status != wanted:
                continue
            self.tree.insert(
                "",
                "end",
                iid=str(e.get("examId") or i),
                values=(
                    e.get("title", ""),
                    status or "—",
                    e.get("startTime", ""),
                    e.get("endTime", ""),
                ),
            )
            shown += 1
        self.status.set(f"{shown} exam(s) shown.")

    def set_status(self, new_status: str):
        selected = self.tree.selection()
        if not selected:
            self.status.set("Select an exam first.")
            return
        exam_id = selected[0]
        title = self.tree.set(exam_id, "title")
        if not messagebox.askyesno("Confirm", f"Mark “{title}” as {new_status}?"):
            return
        self.status.set("Saving…")
        run_async(
            self,
            lambda: self.view.client.set_exam_status(exam_id, new_status),
            lambda _r: self.load(),
            lambda e: self.view.fail(e, self.status),
        )
