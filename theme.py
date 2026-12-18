"""Цвета и общие элементы интерфейса."""

import tkinter as tk
from tkinter import font


# Палитра: #f4f1de #e07a5f #3d405b #81b29a #f2cc8f и несколько промежуточных оттенков.
BG = "#3d405b"
PANEL = "#2f3147"
EDITOR = "#272939"
BUTTON = "#3d405b"
HOVER = "#50547a"
BORDER = "#3d405b"
ACCENT = "#e07a5f"
PRESSED = "#f2cc8f"
TEXT = "#f4f1de"
MUTED = "#81b29a"
SAND = "#f2cc8f"
FAINT = "#8a8ca3"
DARK = "#272939"
ERROR = "#83514c"
KEYWORD = ACCENT
COMMAND = MUTED


def scrollbar(parent, command):
    return tk.Scrollbar(parent, command=command, bg=BORDER, activebackground=HOVER,
                        troughcolor=EDITOR, relief="flat", borderwidth=0, width=10,
                        highlightthickness=0, elementborderwidth=0)


def button(parent, text, callback, typeface, accent=False, compact=False, image=None):
    return tk.Button(
        parent, text=text, image=image, command=callback, font=typeface, relief="raised",
        bg=ACCENT if accent else BUTTON, fg=DARK if accent else TEXT,
        activebackground=PRESSED if accent else HOVER,
        activeforeground=DARK if accent else TEXT,
        disabledforeground=BORDER if accent else FAINT,
        borderwidth=2, highlightthickness=1, highlightbackground=DARK,
        highlightcolor=ACCENT, padx=4 if compact else 10, pady=3 if compact else 5, cursor="hand2",
    )


def fonts(root):
    """Пиксельный шрифт Monocraft трёх размеров или моноширинный шрифт системы."""
    pixel = "Monocraft"
    if pixel not in font.families(root):
        pixel = font.nametofont("TkFixedFont").actual("family")
    return (pixel, -16), (pixel, -14), (pixel, -24)
