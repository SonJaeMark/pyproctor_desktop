import tkinter as tk
from tkinter import messagebox, ttk

from app.api import admin_api as user_admin_api
from app.api.errors import ApiError, SessionExpired

from . import theme
from .async_utils import run_async

ROLES = ("All roles", "STUDENT", "INSTRUCTOR", "ADMIN")
STATUSES = {"All statuses": None, "Active": True, "Inactive": False}
COLUMNS = {
    "name": ("Name", 200),
    "email": ("Email", 240),
    "role": ("Role", 100),
    "studentId": ("Student ID", 110),
    "status": ("Status", 80),
}


class UsersWindow(tk.Toplevel):
    """User list with search, filters, paging and activate/deactivate."""

    def __init__(self, master, app, user: dict):
        super().__init__(master, background=theme.BG)
        self.title("User management")
        self.geometry("900x560")
        self.minsize(760, 400)
        self.app = app
        self.my_id = user.get("userId")
        self.page = 1
        self.pages = 1
        self.users: dict = {}  # table row ID (userId) -> user
        self.filters = ("", "", None)  # search, role, is_active
        self.busy = False

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=12, pady=(12, 8))
        self.search = tk.StringVar()
        ttk.Label(bar, text="Search").pack(side="left")
        entry = ttk.Entry(bar, textvariable=self.search, width=28)
        entry.pack(side="left", padx=6)
        entry.bind("<Return>", lambda _e: self.apply_filters())
        self.role = tk.StringVar(value=ROLES[0])
        self.state_filter = tk.StringVar(value="All statuses")
        for var, values in ((self.role, ROLES), (self.state_filter, list(STATUSES))):
            ttk.Combobox(bar, textvariable=var, values=values, state="readonly", width=13).pack(
                side="left", padx=(0, 6)
            )
        self.search_button = ttk.Button(
            bar, text="Search", style="Accent.TButton", command=self.apply_filters
        )
        self.search_button.pack(side="left")

        # Pack the bottom rows first so a small window shrinks the table, not the buttons.
        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, wraplength=700).pack(
            side="bottom", anchor="w", padx=12, pady=(0, 8)
        )
        footer = ttk.Frame(self)
        footer.pack(side="bottom", fill="x", padx=12, pady=8)
        self.prev_button = ttk.Button(footer, text="Previous", command=lambda: self.turn(-1))
        self.prev_button.pack(side="left")
        self.page_label = ttk.Label(footer, text="")
        self.page_label.pack(side="left", padx=10)
        self.next_button = ttk.Button(footer, text="Next", command=lambda: self.turn(1))
        self.next_button.pack(side="left")
        self.deactivate_button = ttk.Button(
            footer, text="Deactivate", command=lambda: self.change_status(False)
        )
        self.deactivate_button.pack(side="right")
        self.activate_button = ttk.Button(
            footer, text="Activate", command=lambda: self.change_status(True)
        )
        self.activate_button.pack(side="right", padx=8)

        self.table = ttk.Treeview(self, columns=list(COLUMNS), show="headings", selectmode="browse")
        for key, (title, width) in COLUMNS.items():
            self.table.heading(key, text=title)
            self.table.column(key, width=width)
        self.table.pack(fill="both", expand=True, padx=12)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._update_buttons())

        self.load()

    # ------------------------------------------------------------ list
    def apply_filters(self):
        if self.busy:
            return
        role = "" if self.role.get() == ROLES[0] else self.role.get()
        self.filters = (self.search.get().strip(), role, STATUSES[self.state_filter.get()])
        self.page = 1
        self.load()

    def turn(self, step: int):
        self.page += step
        self.load()

    def load(self, message: str = ""):
        page, filters = self.page, self.filters

        def done(data):
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                self.status.set("The server sent a response this app does not understand.")
                return
            count = data.get("count", 0)
            size = data.get("pageSize") or user_admin_api.PAGE_SIZE
            self.pages = max(1, -(-count // size))
            if self.page > self.pages:  # the last row of the last page was filtered out
                self.page = self.pages
                self.load(message)
                return
            self.users = {u["userId"]: u for u in data["results"]}
            self.table.delete(*self.table.get_children())
            for user_id, u in self.users.items():
                self.table.insert(
                    "",
                    "end",
                    iid=user_id,
                    values=(
                        u.get("fullName", ""),
                        u.get("email", ""),
                        u.get("role", ""),
                        u.get("studentId", ""),
                        "Active" if u.get("isActive") else "Inactive",
                    ),
                )
            self.page_label.configure(text=f"Page {self.page} of {self.pages}")
            self.status.set(message or f"{count} user(s) found.")

        self._call(
            lambda: user_admin_api.list_users(self.app.client, page, *filters),
            done,
            "Loading users…",
        )

    # ------------------------------------------------------------ activate / deactivate
    def _selected(self) -> dict | None:
        selection = self.table.selection()
        return self.users.get(selection[0]) if selection else None

    def change_status(self, is_active: bool):
        user = self._selected()
        if not user or self.busy:
            return
        verb = "Activate" if is_active else "Deactivate"
        question = f"{verb} {user.get('fullName')} ({user.get('email')})?"
        if not messagebox.askyesno(f"{verb} account", question, parent=self):
            return
        done_text = f"{verb}d {user.get('fullName')}."
        self._call(
            lambda: user_admin_api.set_user_active(self.app.client, user["userId"], is_active),
            lambda _result: self.load(done_text),
            "Saving…",
        )

    # ------------------------------------------------------------ shared
    def _update_buttons(self):
        user = None if self.busy else self._selected()
        active = bool(user and user.get("isActive"))
        enabled = {
            self.search_button: not self.busy,
            self.prev_button: not self.busy and self.page > 1,
            self.next_button: not self.busy and self.page < self.pages,
            self.activate_button: bool(user) and not active,
            self.deactivate_button: active and user["userId"] != self.my_id,
        }
        for button, on in enabled.items():
            button.state(["!disabled"] if on else ["disabled"])

    def _call(self, fn, on_ok, waiting: str):
        self.busy = True
        self.status.set(waiting)
        self._update_buttons()

        def ok(result):
            self.busy = False
            on_ok(result)
            self._update_buttons()

        def failed(exc):
            self.busy = False
            if isinstance(exc, SessionExpired):
                app = self.app
                self.destroy()
                app.show_login(exc.message)
                return
            self.status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")
            self._update_buttons()

        run_async(self, fn, ok, failed)
