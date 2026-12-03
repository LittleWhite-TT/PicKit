"""Flat light theme for the Tk UI."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

FONT = "Microsoft YaHei UI"

BG = "#F3F4F7"
CARD = "#FFFFFF"
TEXT = "#1C2026"
MUTED = "#77808F"
BORDER = "#E2E6EC"
ACCENT = "#2F6FED"
ACCENT_HOVER = "#255FD6"
ACCENT_LIGHT = "#EAF1FE"
DANGER = "#D64545"
SUCCESS = "#1E9257"


def apply(root: tk.Misc) -> ttk.Style:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    root.option_add("*Font", (FONT, 9))
    root.option_add("*TCombobox*Listbox.background", CARD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_LIGHT)
    root.option_add("*TCombobox*Listbox.selectForeground", TEXT)

    style.configure(".", background=BG, foreground=TEXT, font=(FONT, 9), focuscolor=ACCENT)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Border.TFrame", background=BORDER)

    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=(FONT, 8))
    style.configure("Section.TLabel", background=CARD, foreground=TEXT, font=(FONT, 10, "bold"))
    style.configure("Title.TLabel", background=CARD, foreground=TEXT, font=(FONT, 17, "bold"))
    style.configure("Subtitle.TLabel", background=CARD, foreground=MUTED, font=(FONT, 8))
    style.configure("Chip.TLabel", background=ACCENT_LIGHT, foreground=ACCENT, font=(FONT, 8), padding=(9, 4))
    style.configure("Count.TLabel", background=CARD, foreground=MUTED, font=(FONT, 8))

    style.configure(
        "Primary.TButton",
        background=ACCENT,
        foreground="#FFFFFF",
        borderwidth=0,
        focusthickness=0,
        padding=(20, 9),
        font=(FONT, 9, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[("disabled", "#B7C6E8"), ("pressed", ACCENT_HOVER), ("active", ACCENT_HOVER)],
        foreground=[("disabled", "#F4F7FD")],
    )
    style.configure(
        "Secondary.TButton",
        background="#F4F6FA",
        foreground=TEXT,
        borderwidth=1,
        bordercolor="#DFE4EC",
        focusthickness=0,
        padding=(11, 6),
        relief="solid",
    )
    style.map(
        "Secondary.TButton",
        background=[("pressed", "#E7EBF2"), ("active", "#EDF0F6")],
        bordercolor=[("active", "#C9D1DD")],
        foreground=[("disabled", "#B4BBC6")],
    )
    style.configure(
        "Link.TButton",
        background=CARD,
        foreground=ACCENT,
        borderwidth=0,
        focusthickness=0,
        padding=(4, 2),
    )
    style.map("Link.TButton", foreground=[("active", ACCENT_HOVER)])

    style.configure(
        "TEntry",
        fieldbackground=CARD,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        insertcolor=TEXT,
        padding=(7, 5),
    )
    style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
              darkcolor=[("focus", ACCENT)])
    style.configure(
        "TCombobox",
        fieldbackground=CARD,
        background=CARD,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        arrowcolor=MUTED,
        padding=(6, 4),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", CARD)],
        bordercolor=[("focus", ACCENT)],
        lightcolor=[("focus", ACCENT)],
        darkcolor=[("focus", ACCENT)],
    )

    style.configure("TCheckbutton", background=CARD, foreground=TEXT, focuscolor=CARD, padding=(0, 2))
    style.map("TCheckbutton", background=[("active", CARD)], foreground=[("disabled", "#B4BBC6")])
    style.configure("TRadiobutton", background=CARD, foreground=TEXT, focuscolor=CARD, padding=(0, 2))
    style.map("TRadiobutton", background=[("active", CARD)])

    style.configure(
        "Horizontal.TScale",
        background=CARD,
        troughcolor="#DDE3EC",
        bordercolor=CARD,
        lightcolor=ACCENT,
        darkcolor=ACCENT,
        sliderlength=16,
        gripcount=0,
    )
    style.configure(
        "Accent.Horizontal.TProgressbar",
        background=ACCENT,
        troughcolor="#E8ECF2",
        bordercolor=CARD,
        lightcolor=ACCENT,
        darkcolor=ACCENT,
        thickness=6,
    )

    style.configure(
        "Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        borderwidth=0,
        rowheight=30,
        font=(FONT, 9),
    )
    style.configure(
        "Treeview.Heading",
        background="#F7F8FA",
        foreground=MUTED,
        relief="flat",
        font=(FONT, 8, "bold"),
        padding=(8, 9),
    )
    style.map("Treeview", background=[("selected", ACCENT_LIGHT)],
              foreground=[("selected", TEXT)])
    style.map("Treeview.Heading", background=[("active", "#F1F3F7")])

    style.configure(
        "Vertical.TScrollbar",
        background="#DCE1E8",
        troughcolor=CARD,
        bordercolor=CARD,
        arrowcolor=MUTED,
        width=8,
        relief="flat",
    )
    style.map("Vertical.TScrollbar", background=[("active", "#C6CDD8")])
    return style
