"""Window listing the instructor's exams and the questions inside each one."""
import tkinter as tk
from tkinter import ttk

from app.api.errors import ApiError, SessionExpired

from . import theme
from .async_utils import run_async
from .scores import ScoresWindow, when as _when


def as_list(data, key: str) -> list:
    """Accept a plain list, or a list wrapped in an object."""
    if isinstance(data, dict):
        data = next((data[k] for k in (key, "results", "data") if k in data), None)
    if not isinstance(data, list):
        raise ValueError("The server sent a response this app does not understand.")
    return data


def format_questions(questions: list) -> str:
    if not questions:
        return "This exam has no questions yet."
    lines = [f"Total questions: {len(questions)}", ""]
    for number, q in enumerate(questions, 1):
        text = q.get("questionText") or q.get("question_text") or "(no text)"
        lines.append(f"{number}. {text}")
        for c in q.get("choices") or []:
            correct = c.get("isCorrect") or c.get("is_correct")
            choice = c.get("choiceText") or c.get("choice_text") or ""
            lines.append(f"     {'●' if correct else '○'} {choice}")
        answer = q.get("correctAnswer") or q.get("correct_answer")
        if answer:
            lines.append(f"     Answer: {answer}")
        lines.append("")
    return "\n".join(lines)


class MyExamsWindow(tk.Toplevel):
    def __init__(self, master, app, user: dict):
        super().__init__(master, background=theme.BG)
        self.app = app
        self.user = user
        self.selected: str | None = None
        self.title("My Exams")
        self.geometry("820x560")

        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        self.status = tk.StringVar()
        ttk.Label(top, textvariable=self.status, wraplength=650).pack(side="left")
        ttk.Button(top, text="Refresh", command=self.load).pack(side="right")
        ttk.Button(top, text="View scores", command=self.view_scores).pack(side="right", padx=8)

        columns = {"title": "Title", "duration": "Minutes", "start": "Start", "end": "End"}
        self.table = ttk.Treeview(self, columns=list(columns), show="headings", height=8)
        for key, label in columns.items():
            self.table.heading(key, text=label)
            self.table.column(key, width=320 if key == "title" else 150)
        self.table.pack(fill="x", padx=12)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self.open_selected())

        ttk.Label(self, text="Click an exam to see its questions.", padding=(12, 8)).pack(
            anchor="w"
        )
        self.detail = tk.Text(self, wrap="word", background=theme.CARD, state="disabled")
        self.detail.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.load()

    def load(self):
        self.status.set("Loading your exams…")
        run_async(self, self.app.client.list_exams, self._loaded, self._failed)

    def _loaded(self, data):
        try:
            exams = as_list(data, "exams")
        except ValueError as exc:
            self.status.set(str(exc))
            return
        mine = self.user.get("userId")
        # Hide other instructors' exams only if the server says who owns them.
        exams = [e for e in exams if e.get("instructorId", mine) == mine]
        self.selected = None
        self.table.delete(*self.table.get_children())
        self._show("")
        for e in exams:
            self.table.insert(
                "", "end", iid=e.get("examId"),
                values=(
                    e.get("title", ""), e.get("duration", ""),
                    _when(e.get("startTime")), _when(e.get("endTime")),
                ),
            )
        self.status.set(f"Total exams: {len(exams)}")

    def view_scores(self):
        if not self.selected:
            self.status.set("Click an exam first, then press View scores.")
            return
        ScoresWindow(self, self.app, self.selected, self.table.set(self.selected, "title"))

    def open_selected(self):
        selection = self.table.selection()
        if not selection:
            return
        exam_id = self.selected = selection[0]
        self._show("Loading questions…")

        def done(data):
            if exam_id != self.selected:
                return  # another exam was clicked meanwhile
            try:
                self._show(format_questions(as_list(data, "questions")))
            except ValueError as exc:
                self._show(str(exc))

        run_async(self, lambda: self.app.client.list_questions(exam_id), done, self._failed)

    def _show(self, text: str):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def _failed(self, exc):
        if isinstance(exc, SessionExpired):
            app = self.app
            self.destroy()
            app.show_login(exc.message)
            return
        message = exc.message if isinstance(exc, ApiError) else "Unexpected error."
        self.status.set(message)
        self._show(message)
