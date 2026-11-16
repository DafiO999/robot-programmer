"""Окно игры «Робот-программист». Запуск: python game.py."""

from collections import deque
import ctypes
from ctypes.util import find_library
from io import StringIO
import keyword
import multiprocessing
import os
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import font
import tokenize

from levels import LEVELS
from robot import Robot, run_in_process


BG = "#181421"
PANEL = "#241e32"
EDITOR = "#171421"
BORDER = "#49405a"
TEXT = "#f2e9ef"
MUTED = "#b9adc8"
GREEN = "#a8efc9"
AMBER = "#ffd08a"

ROBOT = (
    "...dddddd.......",
    "..dbbbbbbdd.....",
    "..dbmbbbmmd.....",
    "..ddddddddddd...",
    ".dwmmmmmmwwwwd..",
    ".dwwwwwwwwbbwd..",
    ".dwwmmmmwwbgwd..",
    ".dwwmmmmwwbgwdg.",
    ".dwwmmmmwwbgwggg",
    ".dwwwwwwwwbgwdg.",
    ".dwwmmmmwwbbwd..",
    ".dwmmmmmmwwwwd..",
    "..ddddddddddd...",
    "..dbmbbbmmd.....",
    "..dbbbbbbdd.....",
    "...dddddd.......",
)
ROBOT_COLORS = dict(d="#131524", b="#43596d", m="#79abad", w="#dbede4", g=GREEN)

COMMANDS = {"move", "turn_left", "turn_right", "pick_up", "drop", "can_move", "at_goal", "range"}


def load_pixel_font():
    """Подключает шрифт только для процесса игры."""
    path = Path(__file__).with_name("assets") / "Monocraft.ttf"
    if sys.platform == "win32":
        add_font = ctypes.windll.gdi32.AddFontResourceExW
        add_font.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
        add_font(str(path), 0x10, None)
    elif sys.platform.startswith("linux"):
        library = find_library("fontconfig")
        if library:
            add_font = ctypes.CDLL(library).FcConfigAppFontAddFile
            add_font.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
            add_font(None, os.fsencode(path))


def scrollbar(parent, command):
    return tk.Scrollbar(parent, command=command, bg=BORDER, activebackground=MUTED,
                        troughcolor=EDITOR, relief="flat", borderwidth=0, width=10,
                        highlightthickness=0, elementborderwidth=0)


class CodeEditor(tk.Frame):
    def __init__(self, parent, mono):
        super().__init__(parent, bg=EDITOR)
        self.gutter = tk.Canvas(self, width=40, bg="#201a2c", highlightthickness=0)
        self.gutter.pack(side="left", fill="y")
        self.mono = mono
        self.text = tk.Text(
            self, bg=EDITOR, fg=TEXT, insertbackground=AMBER, selectbackground="#514267",
            font=mono, undo=True, wrap="none", padx=8, pady=10, spacing1=3, spacing3=3,
            relief="flat", borderwidth=0, highlightthickness=0, height=8, width=1,
        )
        self.scroll = scrollbar(self, self.text.yview)
        self.scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=self.scrolled)
        for tag, color in (
            ("keyword", "#d5acff"), ("command", GREEN), ("number", AMBER),
            ("comment", MUTED), ("string", "#c5df9d"),
        ):
            self.text.tag_configure(tag, foreground=color)
        self.text.tag_configure("active", background="#2d3d40")
        self.text.tag_configure("error", background="#582d45")
        self.text.tag_lower("active")
        self.text.tag_lower("error")
        self.text.tag_raise("sel")
        self.text.bind("<<Modified>>", self.highlight)
        self.text.bind("<Configure>", self.draw_numbers)
        self.text.bind("<Tab>", self.indent)
        self.text.bind("<Shift-Tab>", self.unindent)
        self.text.bind("<ISO_Left_Tab>", self.unindent)
        self.text.bind("<Return>", self.newline)
        self.text.bind("<Control-a>", self.select_all)

    def scrolled(self, first, last):
        self.scroll.set(first, last)
        self.draw_numbers()

    def draw_numbers(self, event=None):
        self.gutter.delete("all")
        line = int(self.text.index("@0,0").split(".")[0])
        while info := self.text.dlineinfo(f"{line}.0"):
            _, y, _, height, _ = info
            self.gutter.create_text(31, y + height // 2, text=str(line), anchor="e",
                                    fill=MUTED, font=self.mono)
            line += 1

    def highlight(self, event=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        for tag in ("keyword", "command", "number", "comment", "string", "active", "error"):
            self.text.tag_remove(tag, "1.0", "end")
        tags = {tokenize.NUMBER: "number", tokenize.COMMENT: "comment", tokenize.STRING: "string"}
        try:
            for token in tokenize.generate_tokens(StringIO(self.source()).readline):
                tag = tags.get(token.type)
                if token.type == tokenize.NAME:
                    if keyword.iskeyword(token.string):
                        tag = "keyword"
                    elif token.string in COMMANDS:
                        tag = "command"
                if tag:
                    start, end = token.start, token.end
                    self.text.tag_add(tag, f"{start[0]}.{start[1]}", f"{end[0]}.{end[1]}")
        except (tokenize.TokenError, SyntaxError):
            pass  # При наборе строка или блок могут быть ещё не закончены.
        self.draw_numbers()

    def source(self):
        return self.text.get("1.0", "end-1c")

    def load(self, source):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", source)
        self.text.edit_reset()
        self.text.mark_set("insert", "end-1c")
        self.text.see("1.0")

    def marker(self, line=None, error=False):
        self.text.tag_remove("active", "1.0", "end")
        self.text.tag_remove("error", "1.0", "end")
        if line:
            self.text.tag_add("error" if error else "active", f"{line}.0", f"{line + 1}.0")
            self.text.see(f"{line}.0")

    def indent(self, event):
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", "    ")
        return "break"

    def unindent(self, event):
        line = self.text.get("insert linestart", "insert lineend")
        spaces = min(4, len(line) - len(line.lstrip(" ")))
        self.text.delete("insert linestart", f"insert linestart + {spaces} chars")
        return "break"

    def newline(self, event):
        prefix = self.text.get("insert linestart", "insert")
        spaces = len(prefix) - len(prefix.lstrip(" "))
        if prefix.rstrip().endswith(":"):
            spaces += 4
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", "\n" + " " * spaces)
        return "break"

    def select_all(self, event):
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"


class Field(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg="#191625", highlightthickness=2,
                         highlightbackground="#382e49", width=1, height=1)
        self.board = None
        self.bind("<Configure>", self.draw)

    def show(self, board, state):
        self.board = board
        self.state = state
        self.draw()

    def draw(self, event=None):
        if not self.board:
            return
        self.delete("all")
        rows, columns = len(self.board), len(self.board[0])
        width, height = self.winfo_width(), self.winfo_height()
        tile = max(16, min(64, (width - 32) // columns, (height - 32) // rows))
        scale = tile / 16
        left = (width - columns * tile) // 2
        top = (height - rows * tile) // 2
        self.create_rectangle(left - 5, top - 5, left + tile * columns + 5,
                              top + tile * rows + 7, fill="#0e0d18", outline=BORDER, width=2)

        def pixels(x, y, w, h, color):
            self.create_rectangle(origin_x + round(x * scale), origin_y + round(y * scale),
                                  origin_x + round((x + w) * scale), origin_y + round((y + h) * scale),
                                  fill=color, width=0)

        for y, row in enumerate(self.board):
            for x, cell in enumerate(row):
                origin_x, origin_y = left + x * tile, top + y * tile
                if cell == "#":
                    pixels(0, 0, 16, 16, "#2b253d")
                    pixels(0, 0, 15, 13, "#504563")
                    pixels(1, 0, 13, 2, "#786989")
                    pixels(1, 12, 14, 1, "#3a304e")
                    seam = 5 + (x + y) % 3 * 3
                    pixels(seam, 4, 1, 5, "#443954")
                    pixels(2, 9, 12, 1, "#443954")
                    continue
                pixels(0, 0, 16, 16, "#1c182a")
                pixels(0, 0, 15, 15, "#302a41" if (x + y) % 2 else "#2a253a")
                pixels(2, 3, 1, 1, "#45394f")
                pixels(12, 12, 1, 1, "#3a3149")
                if cell == "G":
                    pixels(2, 2, 12, 12, "#4b9b76")
                    pixels(3, 3, 10, 10, "#254c42")
                    pixels(6, 6, 4, 4, GREEN)
                    pixels(2, 2, 3, 1, GREEN)
                    pixels(11, 13, 3, 1, GREEN)

                if (x, y) == self.state.item:
                    if any("K" in row for row in self.board):
                        pixels(2, 5, 7, 7, "#503b30")
                        pixels(2, 4, 6, 6, AMBER)
                        pixels(4, 6, 2, 2, "#503b30")
                        pixels(8, 6, 6, 2, "#f9b956")
                        pixels(12, 8, 2, 3, "#f9b956")
                    else:
                        pixels(2, 2, 12, 13, "#664531")
                        pixels(3, 2, 10, 10, "#c99050")
                        pixels(4, 3, 8, 2, AMBER)
                        pixels(5, 6, 6, 4, "#996237")
                        pixels(3, 9, 10, 2, "#dfad6c")

                if (x, y) == self.state.position:
                    sprite = ROBOT
                    for _ in range(self.state.direction):
                        sprite = tuple(zip(*sprite[::-1]))
                    for py, line in enumerate(sprite):
                        for px, color in enumerate(line):
                            if color != ".":
                                pixels(px, py, 1, 1, ROBOT_COLORS[color])
                    if self.state.carrying:
                        pixels(6, 6, 4, 4, AMBER)


class Game:
    def __init__(self, root):
        self.root = root
        root.title("Робот-программист")
        root.geometry("1180x800")
        root.minsize(910, 640)
        root.configure(bg=BG)
        pixel = "Monocraft"
        if pixel not in font.families(root):
            pixel = font.nametofont("TkFixedFont").actual("family")
        self.ui = (pixel, -16)
        self.small = (pixel, -14)
        self.title = (pixel, -24)
        self.drafts = [level["starter"] for level in LEVELS]
        self.level_index = 0
        self.solved = set()
        self.frames = deque()
        self.result = None
        self.job = None
        self.worker = None
        self.playing = False
        self.context = multiprocessing.get_context("spawn")

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=22, pady=(12, 10))
        icon = tk.PhotoImage(width=16, height=16)
        for y, row in enumerate(ROBOT):
            for x, pixel_code in enumerate(row):
                if pixel_code in ROBOT_COLORS:
                    icon.put(ROBOT_COLORS[pixel_code], (x, y))
        self.icon = icon.zoom(2)
        root.iconphoto(True, self.icon)
        tk.Label(header, image=self.icon, bg=BG, bd=0).pack(side="left", padx=(0, 12))
        self.label(header, "Робот-программист", BG, AMBER, (pixel, -28)).pack(side="left")

        tabs = tk.Frame(root, bg="#14111d", bd=0)
        tabs.pack(fill="x", padx=22, pady=(0, 12))
        self.tabs = []
        for index in range(len(LEVELS)):
            tabs.columnconfigure(index, weight=1, uniform="level")
            button = self.button(tabs, str(index + 1), lambda i=index: self.select_level(i),
                                 compact=True)
            button.grid(row=0, column=index, sticky="ew", padx=2, pady=2)
            self.tabs.append(button)

        content = tk.Frame(root, bg=BG)
        content.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        content.columnconfigure(0, weight=10, uniform="panels")
        content.columnconfigure(1, weight=11, uniform="panels")
        content.rowconfigure(0, weight=1)
        left = tk.Frame(content, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        right = self.panel(content)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        code = self.panel(left)
        code.pack(fill="both", expand=True)
        toolbar = tk.Frame(code, bg=PANEL)
        toolbar.pack(fill="x", padx=8, pady=7)
        self.run_button = self.button(toolbar, "▶ Пуск", self.toggle_run, accent=True)
        self.step_button = self.button(toolbar, "Шаг", self.step)
        self.reset_button = self.button(toolbar, "Сброс", self.reset)
        for button in (self.run_button, self.step_button, self.reset_button):
            button.pack(side="left", padx=(0, 5))
        self.editor = CodeEditor(code, self.ui)
        self.editor.pack(fill="both", expand=True)
        self.status = self.label(code, "", PANEL, MUTED, self.small)
        code.bind("<Configure>", lambda event: self.status.configure(wraplength=event.width - 24))

        guide_panel = self.panel(left)
        guide_panel.pack(fill="x", pady=(10, 0))
        help_buttons = tk.Frame(guide_panel, bg=PANEL)
        help_buttons.pack(side="bottom", fill="x", padx=8, pady=(0, 7))
        self.hint_button = self.button(help_buttons, "Подсказка", self.reveal_hint)
        self.back_hint = self.button(help_buttons, "Назад",
                                     lambda: self.show_guidance(self.hints_shown - 1))
        self.hide_button = self.button(help_buttons, "Скрыть", self.show_guidance)
        self.guide = tk.Text(
            guide_panel, height=7, width=1, font=self.ui, spacing3=3, wrap="word",
            bg=PANEL, fg=TEXT, selectbackground=BORDER, padx=12, pady=10,
            borderwidth=0, highlightthickness=0,
        )
        guide_scroll = scrollbar(guide_panel, self.guide.yview)
        guide_scroll.pack(side="right", fill="y", padx=(0, 4), pady=5)
        self.guide.configure(yscrollcommand=guide_scroll.set)
        self.guide.pack(fill="both", expand=True)
        self.guide.tag_configure("hint", foreground=AMBER)

        field_top = tk.Frame(right, bg=PANEL)
        field_top.pack(fill="x", padx=12, pady=(9, 5))
        self.level_name = self.label(field_top, "", PANEL, TEXT, self.title)
        self.level_name.pack(side="left")
        self.next_button = self.button(field_top, "Дальше →",
                                       lambda: self.select_level(self.level_index + 1), accent=True)
        objective = tk.Frame(right, bg=PANEL)
        objective.pack(fill="x", padx=12, pady=(0, 10))
        self.map_label = self.label(objective, "", PANEL, AMBER, self.small)
        self.goal = self.label(objective, "", PANEL, TEXT)
        self.goal.pack(side="left", fill="x", expand=True)
        self.goal.bind("<Configure>", lambda event: self.goal.configure(wraplength=event.width))
        self.field = Field(right)
        self.field.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        root.bind("<Control-Return>", self.toggle_run)
        root.bind("<F8>", self.step)
        self.editor.text.bind("<Control-Return>", self.toggle_run)
        self.editor.text.bind("<F8>", self.step)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.select_level(0, first=True)

    def panel(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightthickness=2, highlightbackground=BORDER,
                        highlightcolor=BORDER)

    def label(self, parent, text, bg, fg, typeface=None):
        return tk.Label(parent, text=text, bg=bg, fg=fg, font=typeface or self.ui,
                        anchor="w", justify="left", padx=0, pady=0)

    def button(self, parent, text, callback, accent=False, compact=False):
        return tk.Button(
            parent, text=text, command=callback, font=self.ui, relief="raised",
            bg=AMBER if accent else "#473a59", fg=BG if accent else TEXT,
            activebackground="#ffe1ad" if accent else "#59496e",
            activeforeground=BG if accent else TEXT, disabledforeground="#8d7d9f",
            borderwidth=3, highlightthickness=1, highlightbackground="#15101e",
            highlightcolor=AMBER, padx=4 if compact else 9, pady=3, cursor="hand2",
        )

    def select_level(self, index, first=False):
        if not first and index == self.level_index:
            return
        if not first:
            self.drafts[self.level_index] = self.editor.source()
        self.level_index = index
        self.level = LEVELS[index]
        self.editor.text.configure(state="normal")
        self.editor.load(self.drafts[index])
        self.show_guidance()
        self.level_name.configure(text=self.level["name"])
        self.goal.configure(text=self.level["goal"])
        self.reset()
        self.editor.text.focus_set()

    def show_guidance(self, shown=0):
        self.hints_shown = shown
        hints = self.level["hints"]
        self.guide.configure(state="normal")
        self.guide.delete("1.0", "end")
        if shown:
            self.guide.insert("1.0", hints[shown - 1], "hint")
        else:
            self.guide.insert("1.0", self.level["guide"])
        self.guide.configure(state="disabled")
        self.guide.yview_moveto(0)
        for button in (self.hint_button, self.back_hint, self.hide_button):
            button.pack_forget()
        if shown < len(hints):
            self.hint_button.configure(text="Ещё подсказка" if shown else "Подсказка")
            self.hint_button.pack(side="left")
        if shown > 1:
            self.back_hint.pack(side="left", padx=5)
        if shown:
            self.hide_button.pack(side="right")

    def reveal_hint(self):
        self.show_guidance(self.hints_shown + 1)

    def show_field(self, index, state):
        maps = self.level["maps"]
        self.field.show(maps[index], state)
        if len(maps) > 1:
            self.map_label.configure(text=f"{index + 1}/{len(maps)}")
            self.map_label.pack(side="right", before=self.goal, padx=(8, 0))
        else:
            self.map_label.pack_forget()

    def set_status(self, message="", color=MUTED):
        if message:
            self.status.configure(text=message, fg=color)
            self.status.pack(fill="x", padx=12, pady=(6, 7))
        else:
            self.status.pack_forget()

    def update_buttons(self):
        working = self.worker is not None
        waiting = self.result is not None
        self.editor.text.configure(state="disabled" if working or waiting else "normal")
        self.run_button.configure(text="Пауза" if self.playing else "▶ Пуск",
                                  state="disabled" if working else "normal")
        self.step_button.configure(state="disabled" if working or self.playing else "normal")
        for index, button in enumerate(self.tabs):
            if index == self.level_index:
                button.configure(bg=AMBER, fg=BG, activebackground="#ffe1ad", activeforeground=BG)
            elif index in self.solved:
                button.configure(bg="#325847", fg=GREEN, activebackground="#396d57", activeforeground=GREEN)
            else:
                button.configure(bg="#473a59", fg=TEXT, activebackground="#59496e", activeforeground=TEXT)
        if self.level_index in self.solved and self.level_index < len(LEVELS) - 1:
            self.next_button.pack(side="right")
        else:
            self.next_button.pack_forget()

    def reset(self):
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        self.stop_worker()
        self.playing = False
        self.frames.clear()
        self.result = None
        self.editor.marker()
        self.show_field(0, Robot(self.level["maps"][0]).state)
        self.set_status()
        self.update_buttons()

    def start(self, autoplay):
        source = self.editor.source()
        self.reset()
        self.playing = autoplay
        receiver, sender = self.context.Pipe(duplex=False)
        process = self.context.Process(target=run_in_process, args=(sender, source, self.level), daemon=True)
        process.start()
        sender.close()
        self.worker = (process, receiver, time.monotonic() + 4)
        self.update_buttons()
        self.job = self.root.after(25, self.poll_worker)

    def poll_worker(self):
        self.job = None
        process, receiver, deadline = self.worker
        if receiver.poll():
            try:
                self.result = receiver.recv()
            except EOFError:
                self.finish(False, "Выполнение прервано.")
                return
            self.stop_worker()
            self.frames.extend(self.result.frames)
            self.advance()
        elif time.monotonic() >= deadline:
            self.finish(False, "Превышено время выполнения. Проверь циклы.")
        elif not process.is_alive():
            self.finish(False, "Выполнение прервано.")
        else:
            self.job = self.root.after(25, self.poll_worker)

    def stop_worker(self):
        if self.worker is None:
            return
        process, receiver, _ = self.worker
        receiver.close()
        process.join(timeout=0.05)
        if process.is_alive():
            process.kill()
            process.join()
        process.close()
        self.worker = None

    def advance(self):
        self.job = None
        if self.frames:
            frame = self.frames.popleft()
            self.show_field(frame.map_index, frame.state)
            self.editor.marker(frame.line)
        if self.frames:
            if self.playing:
                self.job = self.root.after(160, self.advance)
            self.update_buttons()
        else:
            self.finish(self.result.success, self.result.message, self.result.line)

    def finish(self, success, message, line=None):
        self.stop_worker()
        self.playing = False
        self.result = None
        if success:
            self.solved.add(self.level_index)
            if len(self.solved) == len(LEVELS):
                message = "Все уровни пройдены!"
        if line is not None:
            self.editor.marker(line, error=True)
            message = f"Строка {line} · {message}"
        self.set_status(message, GREEN if success else AMBER)
        self.update_buttons()

    def toggle_run(self, event=None):
        if self.worker is None:
            if self.playing:
                self.playing = False
                if self.job is not None:
                    self.root.after_cancel(self.job)
                    self.job = None
                self.update_buttons()
            elif self.result is not None:
                self.playing = True
                self.advance()
            else:
                self.start(autoplay=True)
        return "break"

    def step(self, event=None):
        if self.worker is None and not self.playing:
            if self.result is None:
                self.start(autoplay=False)
            else:
                self.advance()
        return "break"

    def close(self):
        self.stop_worker()
        self.root.destroy()


if __name__ == "__main__":
    load_pixel_font()
    window = tk.Tk()
    Game(window)
    window.mainloop()
