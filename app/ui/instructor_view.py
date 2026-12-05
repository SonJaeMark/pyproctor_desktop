import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired
from app.exam_forms import DATE_FORMAT, exam_payload, question_payload

from . import theme
from .async_utils import run_async
from .my_exams import MyExamsWindow

EXAM_FIELDS = [
    ("title", "Title"),
    ("description", "Description"),
    ("instruction", "Instructions"),
    ("term", "Term"),
    ("year", "Year"),
    ("duration", "Duration (minutes)"),
    ("passingScore", "Passing score (%)"),
    ("item", "Number of items"),
    ("startTime", "Start (YYYY-MM-DD HH:MM, your local time)"),
    ("endTime", "End (YYYY-MM-DD HH:MM, your local time)"),
    ("block", "Blocks (comma separated)"),
    ("yearLevel", "Year levels (comma separated)"),
    ("specificStudentId", "Specific student IDs (optional, comma separated)"),
]


class ChoiceRow(tk.Frame):
    """Google Forms style option: a circle to click, then the choice text."""

    def __init__(self, master, number: int, on_select):
        super().__init__(master, background=theme.CARD)
        self.text = tk.StringVar()
        self.circle = tk.Canvas(
            self, width=28, height=28, background=theme.CARD, cursor="hand2",
            highlightthickness=1, highlightbackground=theme.CARD,
            highlightcolor=theme.ACCENT, takefocus=True,
        )
        self.circle.pack(side="left")
        self.label = tk.Label(
            self, text=f"Option {number}", width=9, anchor="w", cursor="hand2",
            background=theme.CARD, foreground=theme.MUTED,
        )
        self.label.pack(side="left", padx=(6, 4))
        ttk.Entry(self, textvariable=self.text).pack(side="left", fill="x", expand=True)
        for widget in (self, self.circle, self.label):
            widget.bind("<Button-1>", lambda _e: on_select())
        self.circle.bind("<space>", lambda _e: on_select())
        self.set_selected(False)

    def set_selected(self, selected: bool):
        self.circle.delete("all")
        self.circle.create_oval(
            6, 6, 23, 23, width=2, outline=theme.ACCENT if selected else theme.MUTED
        )
        if selected:
            self.circle.create_oval(10, 10, 19, 19, fill=theme.ACCENT, outline=theme.ACCENT)


class InstructorView(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=16)
        self.app = app
        self.user = user
        self.exam_id: str | None = None
        self.order = 1
        self.item_limit = 0
        self.correct: int | None = None
        self.rows: list[ChoiceRow] = []

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")
        ttk.Button(header, text="My Exams", command=self.open_my_exams).pack(
            side="right", padx=8
        )

        self._build_scroll_area()
        self._build_exam_form()

    def open_my_exams(self):
        MyExamsWindow(self, self.app, self.user)

    # ------------------------------------------------------------ layout
    def _build_scroll_area(self):
        self.canvas = tk.Canvas(self, background=theme.BG, highlightthickness=0)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.page = ttk.Frame(self.canvas)
        window = self.canvas.create_window(0, 0, window=self.page, anchor="nw")
        self.page.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width)
        )
        self.bind_all("<MouseWheel>", self._wheel)  # Windows / macOS
        self.bind_all("<Button-4>", self._wheel)  # Linux
        self.bind_all("<Button-5>", self._wheel)

    def _wheel(self, event):
        if not self.winfo_exists() or self.page.winfo_height() <= self.canvas.winfo_height():
            return
        up = event.num == 4 or event.delta > 0
        self.canvas.yview_scroll(-3 if up else 3, "units")

    def destroy(self):
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.unbind_all(sequence)
        super().destroy()

    def _card(self, title: str) -> ttk.Frame:
        edge = tk.Frame(self.page, background=theme.BORDER)
        edge.pack(fill="x", padx=48, pady=8)
        tk.Frame(edge, background=theme.ACCENT, height=6).pack(fill="x")
        card = ttk.Frame(edge, style="Card.TFrame", padding=20)
        card.pack(fill="x", padx=1, pady=(0, 1))
        ttk.Label(card, text=title, style="Title.Card.TLabel").pack(anchor="w", pady=(0, 12))
        return card

    def _field(self, card, label: str, variable: tk.StringVar):
        ttk.Label(card, text=label, style="Muted.Card.TLabel").pack(anchor="w")
        ttk.Entry(card, textvariable=variable).pack(fill="x", pady=(0, 10))

    def _footer(self, card, button_text: str, command):
        status = tk.StringVar()
        button = ttk.Button(card, text=button_text, style="Accent.TButton", command=command)
        button.pack(anchor="e", pady=(12, 4))
        ttk.Label(card, textvariable=status, style="Muted.Card.TLabel", wraplength=600).pack(
            anchor="w"
        )
        return button, status

    # ------------------------------------------------------------ create exam
    def _build_exam_form(self):
        card = self._card("Create a New Exam")
        start = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0)
        defaults = {
            "term": "1",
            "year": str(start.year),
            "duration": "60",
            "passingScore": "75",
            "item": "10",
            "startTime": start.strftime(DATE_FORMAT),
            "endTime": (start + timedelta(hours=2)).strftime(DATE_FORMAT),
        }
        self.fields = {}
        for key, label in EXAM_FIELDS:
            self.fields[key] = tk.StringVar(value=defaults.get(key, ""))
            self._field(card, label, self.fields[key])
        self.exam_button, self.exam_status = self._footer(card, "Create exam", self.create_exam)

    def create_exam(self):
        try:
            form = {key: var.get() for key, var in self.fields.items()}
            payload = exam_payload(form, self.user.get("userId", ""))
        except ValueError as exc:
            self.exam_status.set(str(exc))
            return
        self.pending_limit = payload["item"]
        self.exam_button.state(["disabled"])
        self.exam_status.set("Creating exam… the server may take a moment to wake up.")
        run_async(
            self,
            lambda: self.app.client.create_exam(payload),
            self._exam_created,
            lambda exc: self._failed(exc, self.exam_button, self.exam_status),
        )

    def _exam_created(self, data):
        exam_id = data.get("examId") if isinstance(data, dict) else None
        if not exam_id:
            self.exam_status.set("The server did not return an exam ID. Check before retrying.")
            self.exam_button.state(["!disabled"])
            return
        self.exam_id = exam_id
        self.order = 1
        self.item_limit = self.pending_limit
        self.exam_status.set(f"Exam created (ID: {exam_id}). Add questions below.")
        if not self.rows:
            self._build_question_form()
        else:
            self._clear_question()
            self.question_status.set("")
        self.question_button.state(["!disabled"])
        self.question_status.set(f"Question 1 of {self.item_limit}.")
        self.exam_button.state(["!disabled"])
        self.update_idletasks()
        self.canvas.yview_moveto(1.0)

    # ------------------------------------------------------------ questions
    def _build_question_form(self):
        card = self._card("Add a Multiple Choice Question")
        self.question = tk.StringVar()
        self._field(card, "Question", self.question)
        ttk.Label(
            card, text="Click the circle beside the correct answer.", style="Muted.Card.TLabel"
        ).pack(anchor="w", pady=(0, 6))
        self.choice_box = ttk.Frame(card, style="Card.TFrame")
        self.choice_box.pack(fill="x")
        ttk.Button(card, text="+ Add option", command=self.add_choice).pack(anchor="w", pady=6)
        self.question_button, self.question_status = self._footer(
            card, "Save question", self.save_question
        )
        self._clear_question()

    def add_choice(self):
        index = len(self.rows)
        row = ChoiceRow(self.choice_box, index + 1, lambda: self.select(index))
        row.pack(fill="x", pady=3)
        self.rows.append(row)

    def select(self, index: int):
        self.correct = index
        for i, row in enumerate(self.rows):
            row.set_selected(i == index)

    def _clear_question(self):
        self.question.set("")
        self.correct = None
        for row in self.rows:
            row.destroy()
        self.rows = []
        for _ in range(4):
            self.add_choice()

    def save_question(self):
        if self.order > self.item_limit:
            self._exam_full()
            return
        try:
            payload = question_payload(
                self.question.get(), [r.text.get() for r in self.rows], self.correct, self.order
            )
        except ValueError as exc:
            self.question_status.set(str(exc))
            return
        exam_id = self.exam_id
        self.question_button.state(["disabled"])
        self.exam_button.state(["disabled"])  # don't switch exams mid-save
        self.question_status.set("Saving…")
        run_async(
            self,
            lambda: self.app.client.add_question(exam_id, payload),
            self._question_saved,
            self._question_failed,
        )

    def _question_saved(self, _data):
        self.question_status.set(f"Question {self.order} of {self.item_limit} saved.")
        self.order += 1
        self._clear_question()
        self.exam_button.state(["!disabled"])
        if self.order > self.item_limit:
            self._exam_full()
        else:
            self.question_button.state(["!disabled"])

    def _exam_full(self):
        self.question_button.state(["disabled"])
        self.question_status.set(
            f"All {self.item_limit} questions are saved. This exam is complete."
        )

    def _question_failed(self, exc):
        self.exam_button.state(["!disabled"])
        self._failed(exc, self.question_button, self.question_status)

    def _failed(self, exc, button, status):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        button.state(["!disabled"])
        status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")
