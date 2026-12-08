"""Pink colour scheme shared by every screen."""
from tkinter import ttk

BG = "#FFE9EF"  # page background
CARD = "#FFFFFF"
ACCENT = "#C2185B"  # buttons and selected choice; readable with white text
ACCENT_DARK = "#9C1149"
SOFT = "#FFD6E1"  # hover / secondary buttons
BORDER = "#F4B6C8"
TEXT = "#3A1F29"
MUTED = "#7A5662"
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
        "TEntry", fieldbackground=CARD, bordercolor=BORDER, lightcolor=BORDER,
        darkcolor=BORDER, padding=6,
    )
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)])
    style.configure(
        "TButton", background=SOFT, foreground=TEXT, bordercolor=BORDER,
        lightcolor=SOFT, darkcolor=SOFT, padding=(14, 6),
    )
    style.map("TButton", background=[("active", BORDER)])
    style.configure(
        "Accent.TButton", background=ACCENT, foreground=CARD, bordercolor=ACCENT,
        lightcolor=ACCENT, darkcolor=ACCENT,
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", BORDER), ("active", ACCENT_DARK)],
    )
    style.map("TCheckbutton", background=[("active", BG)])
