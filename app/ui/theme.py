"""Blue colour scheme shared by every screen."""

from tkinter import ttk

BG = "#EFF6FF"  # page background
CARD = "#FFFFFF"
ACCENT = "#1D4ED8"  # buttons and selected choice; readable with white text
ACCENT_DARK = "#1E40AF"
SOFT = "#DBEAFE"  # hover / secondary buttons
BORDER = "#BFDBFE"
TEXT = "#1E293B"
MUTED = "#64748B"
ERROR = "#B00020"
FONT = ("Segoe UI", 10)


def apply_theme(root) -> None:
    root.configure(background=BG)
    root.option_add("*Font", FONT)
    style = ttk.Style(root)
    style.theme_use("clam")  # the native Windows theme ignores custom colours
    style.configure(".", background=BG, foreground=TEXT, font=FONT)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Card.TLabel", background=CARD)
    style.configure("Muted.Card.TLabel", background=CARD, foreground=MUTED)
    style.configure("Title.Card.TLabel", background=CARD, font=("Segoe UI", 16, "bold"))
    style.configure("Error.TLabel", foreground=ERROR)
    style.configure(
        "TEntry",
        fieldbackground=CARD,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=6,
    )
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
    style.configure(
        "TButton",
        background=SOFT,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=SOFT,
        darkcolor=SOFT,
        padding=(14, 6),
    )
    style.map("TButton", background=[("active", BORDER)])
    style.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground=CARD,
        bordercolor=ACCENT,
        lightcolor=ACCENT,
        darkcolor=ACCENT,
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", BORDER), ("active", ACCENT_DARK)],
    )
    style.map("TCheckbutton", background=[("active", BG)])
