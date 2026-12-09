import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk

from app.api import instructor_api as api
from app.api.errors import ApiError, SessionExpired

from . import instructor_logic as logic
from .async_utils import run_async

REFRESH_MS = 10_000


def make_table(master, columns: dict, height: int = 8) -> ttk.Treeview:
    box = ttk.Frame(master)
    box.pack(fill="both", expand=True, pady=6)
    tree = ttk.Treeview(
        box, columns=list(columns), show="headings", selectmode="browse", height=height
    )
    for name, (title, width) in columns.items():
        tree.heading(name, text=title)
        tree.column(name, width=width, anchor="w")
    scroll = ttk.Scrollbar(box, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return tree


class ExamList:
    """The exam list shared by the Questions, Monitoring and Scores tabs."""

    def __init__(self):
        self.ids: dict = {}  # label -> exam ID
        self.boxes: list = []

    def set(self, exams: list):
        self.ids = {}
        for exam in exams:
            exam_id = logic.pick(exam, "examId", "exam_id", "id")
            if exam_id:
                self.ids[f"{logic.pick(exam, 'title')} [{exam_id}]"] = exam_id
        for box in self.boxes:
            box.configure(values=list(self.ids))


class BaseTab(ttk.Frame):
    """Shared behaviour: status line, busy buttons, background calls, errors."""

    def __init__(self, master, app, exams: ExamList):
        super().__init__(master, padding=10)
        self.app, self.exams = app, exams
        self.status = tk.StringVar()
        self.buttons: list = []
        self.busy = False
        ttk.Label(self, textvariable=self.status, wraplength=860).pack(side="bottom", anchor="w")

    @property
    def client(self):
        return self.app.client

    def button(self, master, text, command) -> ttk.Button:
        btn = ttk.Button(master, text=text, command=command)
        self.buttons.append(btn)
        return btn

    def _set_busy(self, busy: bool):
        self.busy = busy
        for btn in self.buttons:
            btn.state(["disabled"] if busy else ["!disabled"])

    def call(self, fn, on_ok, waiting="Please wait…"):
        if self.busy:
            return
        self._set_busy(True)
        self.status.set(waiting)

        def ok(result):
            self._set_busy(False)
            try:
                on_ok(result)
            except ApiError as exc:
                self.status.set(exc.message)

        def failed(exc):
            self._set_busy(False)
            if isinstance(exc, SessionExpired):
                self.app.show_login(exc.message)
                return
            self.status.set(exc.message if isinstance(exc, ApiError) else "Unexpected error.")

        run_async(self, fn, ok, failed)

    def exam_picker(self, master) -> tk.StringVar:
        choice = tk.StringVar()
        ttk.Label(master, text="Exam").pack(side="left", padx=(0, 6))
        box = ttk.Combobox(
            master, textvariable=choice, values=list(self.exams.ids), state="readonly", width=44
        )
        box.pack(side="left")
        self.exams.boxes.append(box)
        self.button(master, "Load exams", self.load_exams).pack(side="left", padx=6)
        return choice

    def load_exams(self):
        def done(data):
            self.exams.set(logic.as_rows(data, "exams"))
            self.status.set(f"{len(self.exams.ids)} exam(s) loaded. Choose one from the list.")

        self.call(self.client.list_exams, done, "Loading exams…")

    def selected_exam(self, choice: tk.StringVar):
        exam_id = self.exams.ids.get(choice.get())
        if not exam_id:
            self.status.set("Click Load exams, then choose an exam.")
        return exam_id


# ---------------------------------------------------------------- tab 1
class CreateExamTab(BaseTab):
    """Create an exam and assign it to blocks, year levels or specific students."""

    FIELDS = (
        ("title", "Title"),
        ("description", "Description"),
        ("instruction", "Instructions"),
        ("term", "Term"),
        ("year", "Year"),
        ("duration", "Duration (minutes)"),
        ("passingScore", "Passing score"),
        ("item", "Number of items"),
        ("startTime", "Start (your PC's time)"),
        ("endTime", "End (your PC's time)"),
        ("block", "Assign: blocks (e.g. 1,2,3)"),
        ("yearLevel", "Assign: year levels (e.g. 3)"),
        ("specificStudentId", "Assign: student IDs"),
    )

    def __init__(self, master, app, exams, user: dict):
        super().__init__(master, app, exams)
        self.instructor_id = user.get("userId", "")
        form = ttk.Frame(self)
        form.pack(anchor="n")
        start = (datetime.now() + timedelta(days=1)).replace(minute=0)
        defaults = {
            "term": "1",
            "year": str(start.year),
            "duration": "60",
            "passingScore": "75",
            "startTime": start.strftime(logic.TIME_FORMAT),
            "endTime": (start + timedelta(hours=2)).strftime(logic.TIME_FORMAT),
        }
        self.vars = {}
        for row, (key, label) in enumerate(self.FIELDS):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=1)
            self.vars[key] = tk.StringVar(value=defaults.get(key, ""))
            ttk.Entry(form, textvariable=self.vars[key], width=52).grid(row=row, column=1, pady=1)
        self.button(form, "Create exam", self.submit).grid(
            row=len(self.FIELDS), column=1, sticky="e", pady=(8, 0)
        )

    def submit(self):
        try:
            payload = logic.build_exam_payload(
                {k: v.get() for k, v in self.vars.items()}, self.instructor_id
            )
        except ValueError as exc:
            self.status.set(str(exc))
            return
        if not messagebox.askyesno("Create exam", f"Create \"{payload['title']}\"?", parent=self):
            return
        self.call(lambda: self.client.create_exam(payload), self._created, "Creating exam…")

    def _created(self, result):
        result = result or {}
        for key in ("title", "description", "instruction"):
            self.vars[key].set("")
        self.status.set(
            f"Exam created: {logic.pick(result, 'examId')} "
            f"({logic.pick(result, 'status', default='PENDING')}). "
            "Now add its questions in the Questions tab."
        )


# ---------------------------------------------------------------- tab 2
class QuestionsTab(BaseTab):
    """Add questions by hand or import an AI reply, review them, then upload."""

    def __init__(self, master, app, exams):
        super().__init__(master, app, exams)
        self.drafts: list = []
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.exam = self.exam_picker(top)

        form = ttk.Frame(self)
        form.pack(fill="x", pady=6)
        self.kind = tk.StringVar(value=logic.QUESTION_TYPES[0])
        self.text, self.choices, self.correct = tk.StringVar(), tk.StringVar(), tk.StringVar()
        ttk.Label(form, text="Type").grid(row=0, column=0, sticky="w")
        ttk.Combobox(
            form, textvariable=self.kind, values=logic.QUESTION_TYPES, state="readonly", width=20
        ).grid(row=0, column=1, sticky="w", pady=1)
        rows = (
            ("Question", self.text),
            ("Choices (separate with |)", self.choices),
            ("Correct answer", self.correct),
        )
        for row, (label, var) in enumerate(rows, start=1):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10))
            ttk.Entry(form, textvariable=var, width=80).grid(row=row, column=1, pady=1)

        bar = ttk.Frame(self)
        bar.pack(fill="x")
        self.button(bar, "Add to list", self.add_draft).pack(side="left")
        self.button(bar, "Remove selected", self.remove).pack(side="left", padx=6)
        self.button(bar, "Generate with AI…", self.open_ai).pack(side="left")
        self.button(bar, "Upload to exam", self.upload).pack(side="right")

        ttk.Label(bar, text="First question no.").pack(side="right", padx=(0, 10))
        self.first_number = tk.StringVar(value="1")
        ttk.Entry(bar, textvariable=self.first_number, width=5).pack(side="right", padx=4)

        self.tree = make_table(
            self,
            {
                "kind": ("Type", 140),
                "text": ("Question", 420),
                "correct": ("Correct answer", 200),
            },
            height=6,
        )

    def render(self):
        self.tree.delete(*self.tree.get_children())
        self.items = [
            self.tree.insert("", "end", values=(d["kind"], d["text"], d["correct"]))
            for d in self.drafts
        ]

    def add_draft(self):
        if self.busy:
            return
        draft = {
            "kind": self.kind.get(),
            "text": self.text.get(),
            "choices": self.choices.get().split("|"),
            "correct": self.correct.get(),
        }
        try:
            logic.build_question(order=1, **draft)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        self.drafts.append(draft)
        for var in (self.text, self.choices, self.correct):
            var.set("")
        self.render()
        self.status.set(f"{len(self.drafts)} question(s) ready to upload.")

    def remove(self):
        selected = self.tree.selection()
        if selected:
            del self.drafts[self.items.index(selected[0])]
            self.render()

    def open_ai(self):
        """No AI endpoint is documented, and an API key must never be inside the app.
        So: copy a prompt, run it in any AI chat, then paste the reply back here."""
        win = tk.Toplevel(self)
        win.title("Generate exam with AI")
        win.transient(self.winfo_toplevel())
        topic, count = tk.StringVar(), tk.StringVar(value="5")
        note = tk.StringVar(value="1) Copy the prompt  2) Run it in an AI chat  3) Paste the reply")
        row = ttk.Frame(win, padding=8)
        row.pack(fill="x")
        ttk.Label(row, text="Topic").pack(side="left")
        ttk.Entry(row, textvariable=topic, width=40).pack(side="left", padx=6)
        ttk.Label(row, text="How many").pack(side="left")
        ttk.Entry(row, textvariable=count, width=5).pack(side="left", padx=6)
        reply = tk.Text(win, width=90, height=18, wrap="word")

        def copy():
            if not topic.get().strip() or not count.get().strip().isdecimal():
                note.set("Enter a topic and a number.")
                return
            self.clipboard_clear()
            self.clipboard_append(logic.ai_prompt(topic.get().strip(), int(count.get())))
            note.set("Prompt copied. Paste it into your AI chat.")

        def load():
            try:
                self.import_ai(reply.get("1.0", "end"))
            except ValueError as exc:
                note.set(str(exc))
                return
            win.destroy()

        ttk.Button(row, text="Copy prompt", command=copy).pack(side="left")
        reply.pack(fill="both", expand=True, padx=8)
        ttk.Label(win, textvariable=note, padding=8).pack(side="left")
        ttk.Button(win, text="Add to list", command=load).pack(side="right", padx=8, pady=8)

    def import_ai(self, text: str):
        if self.busy:
            raise ValueError("Wait for the upload to finish.")
        new = logic.parse_ai_questions(text)
        self.drafts.extend(new)
        self.render()
        self.status.set(f"{len(new)} AI question(s) added. CHECK each answer before uploading.")

    def upload(self):
        exam_id = self.selected_exam(self.exam)
        if not exam_id:
            return
        first = self.first_number.get().strip()
        if not self.drafts or not first.isdecimal() or int(first) < 1:
            self.status.set("Add at least one question and a valid first question number.")
            return
        question = f"Upload {len(self.drafts)} question(s) to {self.exam.get()}?"
        if not messagebox.askyesno("Upload", question, parent=self):
            return
        batch = list(self.drafts)

        def send():
            """Upload one at a time and report how far it got, so nothing is sent twice."""
            sent = 0
            try:
                for offset, draft in enumerate(batch):
                    payload = logic.build_question(order=int(first) + offset, **draft)
                    self.client.add_question(exam_id, payload)
                    sent += 1
            except SessionExpired:
                raise
            except ApiError as exc:
                return sent, exc.message
            return sent, None

        def done(result):
            sent, error = result
            del self.drafts[:sent]
            self.first_number.set(str(int(first) + sent))
            self.render()
            if error:
                self.status.set(
                    f"Uploaded {sent}, then stopped: {error} "
                    "Check the exam before retrying: the last request may have saved."
                )
            else:
                self.status.set(f"Uploaded {sent} question(s).")

        self.call(send, done, "Uploading…")


# ---------------------------------------------------------------- tab 3
class MonitorTab(BaseTab):
    """Live monitoring (status, time remaining, score) and pausing a countdown."""

    def __init__(self, master, app, exams):
        super().__init__(master, app, exams)
        self.attempts: dict = {}
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.exam = self.exam_picker(top)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(8, 0))
        self.button(bar, "Refresh now", self.refresh).pack(side="left")
        self.auto = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Auto-refresh every 10 seconds", variable=self.auto).pack(
            side="left", padx=12
        )
        self.button(bar, "Pause countdown", self.pause).pack(side="right")

        self.tree = make_table(
            self,
            {
                "student": ("Student ID", 220),
                "status": ("Status", 150),
                "time": ("Time remaining", 140),
                "score": ("Score", 100),
            },
        )
        self.after(REFRESH_MS, self._tick)

    def _tick(self):
        if self.auto.get() and not self.busy and self.winfo_viewable():
            if self.exams.ids.get(self.exam.get()):
                self.refresh()
        self.after(REFRESH_MS, self._tick)

    def refresh(self):
        exam_id = self.selected_exam(self.exam)
        if not exam_id:
            return

        def fetch():
            sessions = logic.as_rows(api.live_sessions(self.client, exam_id), "sessions")
            try:
                results = logic.as_rows(api.exam_results(self.client, exam_id))
                note = ""
            except SessionExpired:
                raise
            except ApiError as exc:
                results, note = [], f" Scores unavailable: {exc.message}"
            return exam_id, logic.merge_scores(sessions, results), note

        self.call(fetch, self._show, "Refreshing…")

    def _show(self, result):
        exam_id, rows, note = result
        if self.exams.ids.get(self.exam.get()) != exam_id:
            return  # the instructor switched exams while this was loading
        selected = self.tree.selection()
        keep = self.attempts.get(selected[0]) if selected else None
        self.tree.delete(*self.tree.get_children())
        self.attempts = {}
        for row in rows:
            attempt = logic.pick(row, "attemptId", "attempt_id")
            item = self.tree.insert(
                "",
                "end",
                values=(
                    logic.pick(row, "studentId", "student_id"),
                    logic.pick(row, "status"),
                    logic.format_seconds(logic.pick(row, "timeRemaining", "time_remaining")),
                    row["score"],
                ),
            )
            self.attempts[item] = attempt
            if attempt == keep:
                self.tree.selection_set(item)
        updated = datetime.now().strftime("%H:%M:%S")
        self.status.set(f"{len(rows)} session(s). Updated {updated}.{note}")

    def pause(self):
        selected = self.tree.selection()
        if not selected:
            self.status.set("Select a student session first.")
            return
        attempt = self.attempts[selected[0]]
        warning = (
            "Pause this student's countdown?\n\n"
            "This app has no Resume button because the API notes list no Resume endpoint."
        )
        if not messagebox.askyesno("Pause", warning, parent=self):
            return

        def done(_result):
            self.status.set("Countdown paused.")
            self.refresh()

        self.call(lambda: api.pause_session(self.client, attempt), done, "Pausing…")


# ---------------------------------------------------------------- tab 4
class ScoresTab(BaseTab):
    """View scores with summary numbers, and extract CSV."""

    def __init__(self, master, app, exams):
        super().__init__(master, app, exams)
        top = ttk.Frame(self)
        top.pack(fill="x")
        self.exam = self.exam_picker(top)

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(8, 0))
        self.result_filter, self.block = tk.StringVar(value="ALL"), tk.StringVar()
        ttk.Label(bar, text="Result").pack(side="left")
        ttk.Combobox(
            bar,
            textvariable=self.result_filter,
            values=("ALL", "PASSED", "FAILED"),
            state="readonly",
            width=9,
        ).pack(side="left", padx=6)
        ttk.Label(bar, text="Block").pack(side="left")
        ttk.Entry(bar, textvariable=self.block, width=6).pack(side="left", padx=6)
        self.button(bar, "View scores", self.view).pack(side="left")
        self.button(bar, "Extract CSV (whole exam)", self.export).pack(side="right")

        self.summary = tk.StringVar()
        ttk.Label(self, textvariable=self.summary).pack(anchor="w", pady=(8, 0))
        self.tree = make_table(
            self,
            {
                "id": ("Student ID", 140),
                "name": ("Name", 200),
                "program": ("Program", 80),
                "score": ("Score", 70),
                "percent": ("%", 70),
                "status": ("Result", 90),
                "time": ("Time used", 100),
            },
        )

    def view(self):
        exam_id = self.selected_exam(self.exam)
        if not exam_id:
            return
        status = "" if self.result_filter.get() == "ALL" else self.result_filter.get()
        block = self.block.get().strip()
        self.tree.delete(*self.tree.get_children())  # never leave another exam's scores up
        self.summary.set("")
        self.call(
            lambda: api.exam_results(self.client, exam_id, status, block),
            self._show,
            "Loading scores…",
        )

    def _show(self, data):
        rows = logic.as_rows(data)
        stats = data.get("analytics", {}) if isinstance(data, dict) else {}
        if stats:
            self.summary.set(
                "   ".join(
                    f"{label}: {stats.get(key, '—')}"
                    for key, label in (
                        ("total_submissions", "Submissions"),
                        ("passed_count", "Passed"),
                        ("failed_count", "Failed"),
                        ("average_score", "Average"),
                        ("highest_score", "Highest"),
                        ("lowest_score", "Lowest"),
                    )
                )
            )
        for row in rows:
            self.tree.insert(
                "",
                "end",
                values=(
                    logic.pick(row, "student_id"),
                    logic.pick(row, "student_name"),
                    logic.pick(row, "program"),
                    logic.pick(row, "score"),
                    logic.pick(row, "percentage"),
                    logic.pick(row, "status"),
                    logic.format_seconds(logic.pick(row, "time_accumulated_seconds")),
                ),
            )
        self.status.set(f"{len(rows)} result(s).")

    def export(self):
        exam_id = self.selected_exam(self.exam)
        if not exam_id or self.busy:
            return
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(exam_id))
        path = filedialog.asksaveasfilename(
            parent=self,
            defaultextension=".csv",
            initialfile=f"{safe_name}_results.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return

        def done(text):
            try:
                # utf-8-sig lets Excel show letters such as ñ correctly.
                with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                    handle.write(logic.safe_csv(text))
            except OSError:
                self.status.set("Couldn't save the file. Close it in Excel or pick another folder.")
                return
            self.status.set(f"Saved: {path}")

        self.call(lambda: api.export_csv(self.client, exam_id), done, "Downloading CSV…")


# ---------------------------------------------------------------- main view
class InstructorView(ttk.Frame):
    def __init__(self, master, app, user: dict):
        super().__init__(master, padding=12)
        self.app = app

        header = ttk.Frame(self)
        header.pack(fill="x")
        ttk.Label(header, text=user.get("fullName", ""), font=("Segoe UI", 11, "bold")).pack(
            side="left"
        )
        ttk.Button(header, text="Sign out", command=app.sign_out).pack(side="right")

        exams = ExamList()
        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, pady=(8, 0))
        tabs.add(CreateExamTab(tabs, app, exams, user), text="Create & assign exam")
        tabs.add(QuestionsTab(tabs, app, exams), text="Questions & AI")
        tabs.add(MonitorTab(tabs, app, exams), text="Live monitoring")
        tabs.add(ScoresTab(tabs, app, exams), text="Scores & CSV")
