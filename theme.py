"""Цвета и общие элементы интерфейса."""

import tkinter as tk


BG = "#151b23"
PANEL = "#232e3b"
EDITOR = "#18212c"
BORDER = "#465b6b"
TEXT = "#edf0e5"
MUTED = "#a2b4bc"
GREEN = "#a4dfbb"
AMBER = "#efc18d"
BUTTON = "#364b5c"
HOVER = "#486477"
KEYWORD = "#d5acff"


def scrollbar(parent, command):
    return tk.Scrollbar(parent, command=command, bg=BORDER, activebackground=MUTED,
                        troughcolor=EDITOR, relief="flat", borderwidth=0, width=10,
                        highlightthickness=0, elementborderwidth=0)


def button(parent, text, callback, typeface, accent=False, compact=False, image=None):
    return tk.Button(
        parent, text=text, image=image, command=callback, font=typeface, relief="raised",
        bg=AMBER if accent else BUTTON, fg=BG if accent else TEXT,
        activebackground="#ffdab0" if accent else HOVER,
        activeforeground=BG if accent else TEXT, disabledforeground="#7e939f",
        borderwidth=2, highlightthickness=1, highlightbackground=BG,
        highlightcolor=AMBER, padx=4 if compact else 10, pady=3 if compact else 5, cursor="hand2",
    )
