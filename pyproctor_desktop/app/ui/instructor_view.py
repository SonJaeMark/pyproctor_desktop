import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired
from app.exam_forms import (  # CHANGED: added LOCAL_TZ
    DATE_FORMAT,
    LOCAL_TZ,
    exam_payload,
    question_payload,
)

from . import theme
from .async_utils import run_async
from .change_password import ChangePasswordWindow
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
    ("startTime", "Start (YYYY-MM-DD hh:mm AM/PM, Manila time)"),
    ("endTime", "End (YYYY-MM-DD hh:mm AM/PM, Manila time)"),
    ("block", "Blocks (comma separated)"),
    ("yearLevel", "Year levels (comma separated)"),
    ("specificStudentId", "Specific student IDs (optional, comma separated)"),
]


QUESTION_TYPES = {
    "Multiple choice": "MULTIPLE_CHOICE",
    "True or false": "TRUE_FALSE",
    "Identification": "IDENTIFICATION",
}


class ChoiceRow(tk.Frame):
    """Google Forms style option: a circle to click, then the choice text."""

    def __init__(self, master, number: int, on_select):
        super().__init__(master, background=theme.CARD)
        self.text = tk.StringVar()
        self.circle = tk.Canvas(
            self,
            width=28,
            height=28,
            background=theme.CARD,
            cursor="hand2",
            highlightthickness=1,
            highlightbackground=theme.CARD,
            highlightcolor=theme.ACCENT,
            takefocus=True,
        )
        self.circle.pack(side="left")
        self.label = tk.Label(
            self,
            text=f"Option {number}",
            width=9,
            anchor="w",
            cursor="hand2",
            background=theme.CARD,
            foreground=theme.MUTED,
        )
        self.label.pack(side="left", padx=(6, 4))
        self.entry = ttk.Entry(self, textvariable=self.text)
        self.entry.pack(side="left", fill="x", expand=True)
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
        self.item_limit = 0
        self.drafts: list = []
        self.position = 0
        self.sent = 0
        self.form_ready = False
        self.correct: int | None = None
        self.rows: list[ChoiceRow] = []

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")
        ttk.Button(header, text="My Exams", command=self.open_my_exams).pack(side="right", padx=8)
        ttk.Button(
            header, text="Change password", command=lambda: ChangePasswordWindow(self, app)
        ).pack(side="right")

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
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))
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
        # CHANGED: use Manila time for the default start (was datetime.now())
        start = (datetime.now(LOCAL_TZ) + timedelta(days=1)).replace(hour=9, minute=0)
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
        self.item_limit = self.pending_limit
        self.drafts = [None] * self.item_limit
        self.sent = 0
        self.exam_status.set(f"Exam created (ID: {exam_id}). Add questions below.")
        if not self.form_ready:
            self._build_question_form()
        self._load(0)
        self.exam_button.state(["!disabled"])
        self.update_idletasks()
        self.canvas.yview_moveto(1.0)

    # ------------------------------------------------------------ questions
    def _build_question_form(self):
        card = self._card("Add a Question")
        ttk.Label(card, text="Question type", style="Muted.Card.TLabel").pack(anchor="w")
        self.question_type = tk.StringVar(value="Multiple choice")
        picker = ttk.Combobox(
            card, textvariable=self.question_type, values=list(QUESTION_TYPES), state="readonly"
        )
        picker.pack(anchor="w", pady=(0, 10))
        picker.bind("<<ComboboxSelected>>", lambda _e: self._build_answers())
        self.question = tk.StringVar()
        self._field(card, "Question", self.question)
        self.hint = tk.StringVar()
        ttk.Label(card, textvariable=self.hint, style="Muted.Card.TLabel").pack(
            anchor="w", pady=(0, 6)
        )
        self.choice_box = ttk.Frame(card, style="Card.TFrame")
        self.choice_box.pack(fill="x")
        self.add_button = ttk.Button(card, text="+ Add option", command=self.add_choice)
        self.add_button.pack(anchor="w", pady=6)
        nav = ttk.Frame(card, style="Card.TFrame")
        nav.pack(fill="x", pady=(12, 4))
        self.back_button = ttk.Button(nav, text="← Back", command=self.go_back)
        self.back_button.pack(side="left")
        self.question_button = ttk.Button(
            nav, text="Next question", style="Accent.TButton", command=self.next_question
        )
        self.question_button.pack(side="right")
        self.question_status = tk.StringVar()
        ttk.Label(
            card, textvariable=self.question_status, style="Muted.Card.TLabel", wraplength=600
        ).pack(anchor="w")
        self.form_ready = True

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
        self._build_answers()

    def _build_answers(self):
        """Show the answer inputs that fit the chosen question type."""
        kind = QUESTION_TYPES[self.question_type.get()]
        self.correct = None
        self.rows = []
        for child in self.choice_box.winfo_children():
            child.destroy()
        self.answer = tk.StringVar()
        if kind == "IDENTIFICATION":
            self.hint.set("Type the correct answer.")
            ttk.Entry(self.choice_box, textvariable=self.answer).pack(fill="x")
        else:
            self.hint.set("Click the circle beside the correct answer.")
            for _ in range(2 if kind == "TRUE_FALSE" else 4):
                self.add_choice()
        if kind == "TRUE_FALSE":
            for row, text in zip(self.rows, ("True", "False")):
                row.text.set(text)
                row.entry.state(["readonly"])
        self.add_button.state(["!disabled" if kind == "MULTIPLE_CHOICE" else "disabled"])

    # Questions stay in this app until "Submit exam", so Back can fix any of them.
    def _read_form(self) -> dict:
        return {
            "kind": QUESTION_TYPES[self.question_type.get()],
            "text": self.question.get(),
            "choices": [r.text.get() for r in self.rows],
            "correct": self.correct,
            "answer": self.answer.get(),
        }

    @staticmethod
    def _payload(draft: dict, order: int) -> dict:
        if draft["kind"] == "IDENTIFICATION":
            choices, correct = [draft["answer"]], 0
        else:
            choices, correct = draft["choices"], draft["correct"]
        return question_payload(draft["text"], choices, correct, order, draft["kind"])

    def _load(self, position: int):
        """Show question number `position` (0-based), filled in if it was typed before."""
        self.position = position
        draft = self.drafts[position]
        self.question.set(draft["text"] if draft else "")
        names = {kind: name for name, kind in QUESTION_TYPES.items()}
        self.question_type.set(names[draft["kind"]] if draft else "Multiple choice")
        self._build_answers()
        if draft:
            if draft["kind"] == "IDENTIFICATION":
                self.answer.set(draft["answer"])
            else:
                if draft["kind"] == "MULTIPLE_CHOICE":
                    while len(self.rows) < len(draft["choices"]):
                        self.add_choice()
                    for row, text in zip(self.rows, draft["choices"]):
                        row.text.set(text)
                if draft["correct"] is not None:
                    self.select(draft["correct"])
        last = position == self.item_limit - 1
        self.question_button.configure(text="Submit exam" if last else "Next question")
        self.question_button.state(["!disabled"])
        self.back_button.state(["disabled" if position == 0 or self.sent else "!disabled"])
        self.question_status.set(f"Question {position + 1} of {self.item_limit}.")

    def go_back(self):
        if self.position == 0:
            return
        self.drafts[self.position] = self._read_form()  # keep what was typed
        self._load(self.position - 1)

    def next_question(self):
        draft = self._read_form()
        try:
            self._payload(draft, self.position + 1)
        except ValueError as exc:
            self.question_status.set(str(exc))
            return
        self.drafts[self.position] = draft
        if self.position < self.item_limit - 1:
            self._load(self.position + 1)
        else:
            self.submit_exam()

    def submit_exam(self):
        payloads = []
        for number, draft in enumerate(self.drafts, 1):
            try:
                if draft is None:
                    raise ValueError("This question is empty.")
                payloads.append(self._payload(draft, number))
            except ValueError as exc:
                self._load(number - 1)
                self.question_status.set(f"Question {number}: {exc}")
                return
        exam_id = self.exam_id

        def send():  # resumes after the last question that was sent, so no duplicates
            for index in range(self.sent, len(payloads)):
                self.app.client.add_question(exam_id, payloads[index])
                self.sent = index + 1

        self.question_button.state(["disabled"])
        self.back_button.state(["disabled"])
        self.exam_button.state(["disabled"])
        self.question_status.set("Submitting the questions…")
        run_async(self, send, self._all_sent, self._submit_failed)

    def _all_sent(self, _result):
        self.exam_button.state(["!disabled"])
        self.question_status.set(f"Done. All {self.item_limit} questions were sent to the exam.")

    def _submit_failed(self, exc):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        self.exam_button.state(["!disabled"])
        self.question_button.state(["!disabled"])
        self.back_button.state(["disabled" if self.sent else "!disabled"])
        message = exc.message if isinstance(exc, ApiError) else "Unexpected error."
        self.question_status.set(
            f"{message} {self.sent} of {self.item_limit} questions were sent. "
            "Press Submit exam to continue."
        )

    def _failed(self, exc, button, status):
        if isinstance(exc, SessionExpired):
            self.app.show_login(exc.message)
            return
        button.state(["!disabled"])
        status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")
