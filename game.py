"""Окно игры «Робот-программист». Запуск: python game.py."""

from collections import deque
import ctypes
from ctypes.util import find_library
import json
import multiprocessing
import os
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import font

from ide import CodeEditor, Explorer, TabBar
from levels import BOOK_PAGES, LEVELS
from project import Project
from robot import Robot, run_in_process
from theme import ACCENT, BG, BORDER, BUTTON, DARK, EDITOR, HOVER, MUTED, PANEL, PRESSED, TEXT, button, scrollbar


SAVE_FILE = Path(__file__).with_name("progress.json")
TEXTURES = Path(__file__).with_name("assets") / "textures"
ITEM_TEXTURES = {"посылка": "parcel", "батарея": "battery", "лом": "scrap", "ключ": "key"}
FACING = ("right", "down", "left", "up")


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


class Field(tk.Canvas):
    def __init__(self, parent, textures):
        super().__init__(parent, bg=EDITOR, highlightthickness=2,
                         highlightbackground=BORDER, width=1, height=1)
        self.textures = textures
        self.zoom = None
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
        # Текстуры 16×16 увеличиваются в целое число раз, чтобы пиксели оставались ровными.
        zoom = max(1, min(4, (width - 32) // (columns * 16), (height - 32) // (rows * 16)))
        if zoom != self.zoom:
            self.zoom = zoom
            self.images = {name: image.zoom(zoom) for name, image in self.textures.items()}
        tile = 16 * zoom
        left = (width - columns * tile) // 2
        top = (height - rows * tile) // 2
        self.create_rectangle(left - 5, top - 5, left + tile * columns + 5,
                              top + tile * rows + 7, fill=PANEL, outline=BORDER, width=2)
        for y, row in enumerate(self.board):
            for x, cell in enumerate(row):
                layers = [f"wall_{(x + y) % 3}" if cell == "#" else f"floor_{(x + y) % 2}"]
                if cell == "G":
                    layers.append("goal")
                if (x, y) in self.state.items:
                    layers.append(ITEM_TEXTURES[self.state.items[x, y]])
                if (x, y) == self.state.position:
                    layers.append(f"robot_{FACING[self.state.direction]}")
                    if self.state.carrying:
                        layers.append("carry")
                for name in layers:
                    self.create_image(left + x * tile, top + y * tile, image=self.images[name], anchor="nw")


class Game:
    def __init__(self, root):
        self.root = root
        root.title("Робот-программист")
        root.geometry("1280x820")
        root.minsize(1040, 660)
        root.configure(bg=BG)
        pixel = "Monocraft"
        if pixel not in font.families(root):
            pixel = font.nametofont("TkFixedFont").actual("family")
        self.ui = (pixel, -16)
        self.small = (pixel, -14)
        self.title = (pixel, -24)
        self.project = Project(LEVELS)
        self.level_index = 0
        self.solved = set()
        self.saved_tabs = []
        self.saved_active = None
        self.load_progress()
        self.frames = deque()
        self.result = None
        self.job = None
        self.worker = None
        self.playing = False
        self.menu_open = False
        self.resume_playback = False
        self.context = multiprocessing.get_context("spawn")
        self.textures = {path.stem: tk.PhotoImage(master=root, file=path) for path in TEXTURES.glob("*.png")}

        self.icon = self.textures["robot_right"].zoom(2)
        root.iconphoto(True, self.icon)

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=22, pady=12)
        self.menu_button = self.button(top, "Пауза", self.toggle_menu)
        self.menu_button.pack(side="right", padx=(10, 0))
        tabs = tk.Frame(top, bg=PANEL, bd=0)
        tabs.pack(side="left", fill="x", expand=True)
        self.tabs = []
        for index in range(len(LEVELS)):
            tabs.columnconfigure(index, weight=1, uniform="level")
            button = self.button(tabs, str(index + 1), lambda i=index: self.select_level(i), compact=True)
            button.grid(row=0, column=index, sticky="ew", padx=2, pady=2)
            self.tabs.append(button)

        content = tk.Frame(root, bg=BG)
        content.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        content.columnconfigure(0, weight=6, uniform="panels")
        content.columnconfigure(1, weight=5, uniform="panels")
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
        for control in (self.run_button, self.step_button, self.reset_button):
            control.pack(side="left", padx=(0, 5))
        self.files_button = self.button(toolbar, "Файлы", self.toggle_explorer)
        self.files_button.pack(side="right")
        self.cursor_label = self.label(toolbar, "", PANEL, MUTED, self.small)
        self.cursor_label.pack(side="right", padx=10)
        self.status = self.label(code, "", PANEL, MUTED, self.small)
        workspace = tk.Frame(code, bg=BORDER)
        workspace.pack(fill="both", expand=True)
        self.explorer = Explorer(workspace, self.project, self.small, self.open_file,
                                 self.files_renamed, self.files_deleted, lambda: self.active)
        self.explorer.configure(width=250)
        self.explorer.pack_propagate(False)
        self.explorer.pack(side="left", fill="y", padx=(0, 2))
        self.editor_area = tk.Frame(workspace, bg=EDITOR)
        self.editor_area.pack(side="left", fill="both", expand=True)
        self.tabbar = TabBar(self.editor_area, self.small, lambda path: self.open_file(path), self.close_tab)
        self.tabbar.pack(fill="x")
        self.editor_host = tk.Frame(self.editor_area, bg=EDITOR)
        self.editor_host.pack(fill="both", expand=True)
        self.placeholder = self.label(self.editor_host, "Открой файл в списке слева.", EDITOR, MUTED, self.small)
        self.editors = {}
        self.open_tabs = []
        self.active = None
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
        self.guide.tag_configure("hint", foreground=ACCENT)
        self.guide.tag_configure("code", foreground=TEXT, background=EDITOR)

        field_top = tk.Frame(right, bg=PANEL)
        field_top.pack(fill="x", padx=12, pady=(9, 5))
        self.level_name = self.label(field_top, "", PANEL, TEXT, self.title)
        self.level_name.pack(side="left", fill="x", expand=True)
        self.level_name.bind("<Configure>", lambda event: self.level_name.configure(wraplength=event.width))
        self.next_button = self.button(field_top, "Дальше →",
                                       lambda: self.select_level(self.level_index + 1), accent=True)
        objective = tk.Frame(right, bg=PANEL)
        objective.pack(fill="x", padx=12, pady=(0, 10))
        self.map_label = self.label(objective, "", PANEL, ACCENT, self.small)
        self.goal = self.label(objective, "", PANEL, TEXT)
        self.goal.pack(side="left", fill="x", expand=True)
        self.goal.bind("<Configure>", lambda event: self.goal.configure(wraplength=event.width))
        self.field = Field(right, self.textures)
        self.field.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.cargo_label = self.label(right, "", PANEL, ACCENT, self.small)
        self.cargo_label.pack(fill="x", padx=12, pady=(0, 8))
        self.build_menu()
        root.bind("<Escape>", self.toggle_menu)
        root.bind("<Tab>", self.menu_tab)
        root.bind("<Shift-Tab>", lambda event: self.menu_tab(event, backwards=True))
        root.bind("<ISO_Left_Tab>", lambda event: self.menu_tab(event, backwards=True))
        root.bind("<Control-Return>", self.toggle_run)
        root.bind("<F8>", self.step)
        root.protocol("WM_DELETE_WINDOW", self.close)
        for path in self.saved_tabs:
            self.open_file(path, switch_level=False)
        self.load_level()
        if self.saved_active in self.open_tabs:
            self.open_file(self.saved_active, switch_level=False)

    def load_progress(self):
        try:
            data = json.loads(SAVE_FILE.read_text())
            solved, level = data["solved"], data["level"]
            assert level in range(len(LEVELS))
            self.project.load(data)
            self.solved = {i for i in solved if i in range(len(LEVELS))}
            self.level_index = level
            self.saved_tabs = [path for path in data.get("tabs", []) if path in self.project.files]
            self.saved_active = data.get("active")
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            pass

    def save_progress(self):
        self.sync_files()
        data = {"level": self.level_index, "solved": sorted(self.solved), **self.project.to_dict(),
                "tabs": self.open_tabs, "active": self.active}
        try:
            temporary = SAVE_FILE.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
            temporary.replace(SAVE_FILE)
        except OSError:
            self.set_status("Не удалось сохранить прогресс.", ACCENT)

    def sync_files(self):
        for path, editor in self.editors.items():
            self.project.files[path] = editor.source()

    def workspace_names(self):
        """Имена для подсказок: файлы и папки проекта и имена из открытых файлов."""
        names = set()
        for path in self.project.files:
            if self.project.level_of(path) is None:
                names.update(path[:-3].split("/"))
        for editor in self.editors.values():
            names |= editor.names
        return names

    def open_file(self, path, switch_level=True):
        if path not in self.project.files:
            return
        if path == self.active:
            if not self.menu_open:
                self.editors[path].text.focus_set()
            return
        level = self.project.level_of(path)
        if switch_level and level is not None and level != self.level_index:
            self.select_level(level)
            return
        if path not in self.editors:
            editor = CodeEditor(self.editor_host, self.ui, self.workspace_names)
            editor.load(self.project.files[path])
            editor.text.bind("<Control-Return>", self.toggle_run)
            editor.text.bind("<F8>", self.step)
            editor.text.bind("<Control-w>", lambda event: self.close_tab(self.active) or "break")
            for sequence in ("<KeyRelease>", "<ButtonRelease-1>"):
                editor.text.bind(sequence, self.show_cursor, add="+")
            self.editors[path] = editor
        if path not in self.open_tabs:
            self.open_tabs.append(path)
        if self.active in self.editors and self.active != path:
            self.editors[self.active].hide_completion()
            self.editors[self.active].pack_forget()
        self.active = path
        self.placeholder.place_forget()
        self.editors[path].pack(fill="both", expand=True)
        self.tabbar.show(self.open_tabs, path)
        self.explorer.reveal(path)
        self.update_buttons()
        if not self.menu_open:
            self.editors[path].text.focus_set()
        self.show_cursor()

    def close_tab(self, path, keep=True):
        if path not in self.open_tabs:
            return
        editor = self.editors.pop(path)
        if keep:
            self.project.files[path] = editor.source()
        editor.destroy()
        index = self.open_tabs.index(path)
        self.open_tabs.remove(path)
        if path == self.active:
            self.active = None
            if self.open_tabs:
                self.open_file(self.open_tabs[min(index, len(self.open_tabs) - 1)], switch_level=False)
        if not self.open_tabs:
            self.placeholder.place(relx=0.5, rely=0.4, anchor="center")
            self.explorer.reveal(None)
            self.show_cursor()
        self.tabbar.show(self.open_tabs, self.active)
        self.save_progress()

    def files_renamed(self, moved):
        for old, new in moved.items():
            if old in self.editors:
                self.editors[new] = self.editors.pop(old)
            if old in self.open_tabs:
                self.open_tabs[self.open_tabs.index(old)] = new
            if self.active == old:
                self.active = new
        self.tabbar.show(self.open_tabs, self.active)
        if self.active:
            self.explorer.reveal(self.active)
        self.save_progress()

    def files_deleted(self, removed):
        for path in removed:
            self.close_tab(path, keep=False)
        self.save_progress()

    def toggle_explorer(self):
        if self.explorer.winfo_manager():
            self.explorer.pack_forget()
            self.files_button.configure(bg=BUTTON, fg=TEXT)
        else:
            self.explorer.pack(side="left", fill="y", padx=(0, 2), before=self.editor_area)
            self.files_button.configure(bg=HOVER, fg=TEXT)

    def show_cursor(self, event=None):
        if self.active in self.editors:
            line, column = self.editors[self.active].text.index("insert").split(".")
            self.cursor_label.configure(text=f"Стр {line}, стлб {int(column) + 1}")
        else:
            self.cursor_label.configure(text="")

    def panel(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightthickness=2, highlightbackground=BORDER,
                        highlightcolor=BORDER)

    def label(self, parent, text, bg, fg, typeface=None):
        return tk.Label(parent, text=text, bg=bg, fg=fg, font=typeface or self.ui,
                        anchor="w", justify="left", padx=0, pady=0)

    def button(self, parent, text, callback, accent=False, compact=False):
        return button(parent, text, callback, self.ui, accent, compact)

    def build_menu(self):
        self.menu = tk.Frame(self.root, bg=BG)
        card = self.panel(self.menu)
        card.place(relx=0.5, rely=0.5, anchor="center", width=700)
        self.menu_title = self.label(card, "Пауза", PANEL, ACCENT, self.title)
        self.menu_title.pack(anchor="center", pady=(22, 8))
        self.menu_level = self.label(card, "", PANEL, MUTED)
        self.menu_level.pack(anchor="center", pady=(0, 16))

        self.menu_actions = tk.Frame(card, bg=PANEL)
        self.continue_button = self.button(self.menu_actions, "Продолжить", self.close_menu, accent=True)
        self.restart_button = self.button(self.menu_actions, "Начать уровень заново", self.restart_level)
        self.book_button = self.button(self.menu_actions, "Справочник", self.show_book)
        self.exit_button = self.button(self.menu_actions, "Выйти из игры", self.close)
        for button in (self.continue_button, self.restart_button, self.book_button, self.exit_button):
            button.pack(fill="x", pady=4)

        self.menu_book = tk.Frame(card, bg=PANEL)
        book_tabs = tk.Frame(self.menu_book, bg=PANEL)
        book_tabs.pack(fill="x", pady=(0, 10))
        self.book_page_buttons = []
        for index, (title, _) in enumerate(BOOK_PAGES):
            button = self.button(book_tabs, title, lambda i=index: self.show_book_page(i))
            button.pack(side="left", padx=(0, 6))
            self.book_page_buttons.append(button)
        reading = tk.Frame(self.menu_book, bg=EDITOR)
        reading.pack(fill="both", expand=True)
        self.book_text = tk.Text(
            reading, height=14, width=1, font=self.ui, spacing3=3, wrap="word",
            bg=EDITOR, fg=TEXT, selectbackground=BORDER, padx=12, pady=10,
            borderwidth=0, highlightthickness=0, takefocus=True,
        )
        book_scroll = scrollbar(reading, self.book_text.yview)
        book_scroll.pack(side="right", fill="y")
        self.book_text.configure(yscrollcommand=book_scroll.set)
        self.book_text.pack(fill="both", expand=True)
        self.book_text.tag_configure("heading", foreground=ACCENT, spacing1=8)
        self.book_text.tag_configure("code", foreground=TEXT, background=PANEL)
        self.book_text.bind("<Tab>", self.menu_tab)
        self.book_text.bind("<Shift-Tab>", lambda event: self.menu_tab(event, backwards=True))
        self.book_text.bind("<ISO_Left_Tab>", lambda event: self.menu_tab(event, backwards=True))
        self.book_back = self.button(self.menu_book, "← Назад", self.show_menu_actions)
        self.book_back.pack(pady=(12, 0))

    def show_book(self):
        self.menu_actions.pack_forget()
        self.menu_level.pack_forget()
        self.menu_title.configure(text="Справочник")
        self.menu_book.pack(fill="x", padx=18, pady=(0, 22))
        self.show_book_page(0)

    def show_book_page(self, index):
        self.book_text.configure(state="normal")
        self.book_text.delete("1.0", "end")
        for heading, description, example in BOOK_PAGES[index][1]:
            self.book_text.insert("end", heading + "\n", "heading")
            self.book_text.insert("end", description + "\n\n")
            self.book_text.insert("end", example + "\n", "code")
            self.book_text.insert("end", "\n")
        self.book_text.configure(state="disabled")
        self.book_text.yview_moveto(0)
        for page, button in enumerate(self.book_page_buttons):
            button.configure(bg=ACCENT if page == index else BUTTON, fg=DARK if page == index else TEXT)
        self.book_text.focus_set()

    def show_menu_actions(self):
        self.menu_book.pack_forget()
        self.menu_title.configure(text="Пауза")
        self.menu_level.pack(anchor="center", after=self.menu_title, pady=(0, 16))
        self.menu_actions.pack(fill="x", padx=125, pady=(0, 22))
        self.continue_button.focus_set()

    def toggle_menu(self, event=None):
        if self.menu_open:
            if self.menu_book.winfo_manager():
                self.show_menu_actions()
            else:
                self.close_menu()
            return "break"
        self.resume_playback = self.playing
        for editor in self.editors.values():
            editor.hide_completion()
        self.playing = False
        if self.job is not None and self.worker is None:
            self.root.after_cancel(self.job)
            self.job = None
        self.menu_open = True
        self.menu_level.configure(text=f"{self.level_index + 1}. {self.level['name']}")
        self.save_progress()
        self.update_buttons()
        self.show_menu_actions()
        self.menu.place(x=0, y=0, relwidth=1, relheight=1)
        self.menu.lift()
        self.menu.grab_set()
        return "break"

    def close_menu(self, resume=True):
        self.menu.grab_release()
        self.menu.place_forget()
        self.menu_open = False
        self.playing = resume and self.resume_playback and (self.worker is not None or self.result is not None)
        self.resume_playback = False
        if self.active in self.editors:
            self.editors[self.active].text.focus_set()
        if resume and self.result is not None and (self.playing or not self.frames):
            self.advance()
        else:
            self.update_buttons()

    def restart_level(self):
        self.close_menu(resume=False)
        self.reset()

    def menu_tab(self, event, backwards=False):
        if not self.menu_open:
            return
        if self.menu_book.winfo_manager():
            buttons = self.book_page_buttons + [self.book_text, self.book_back]
        else:
            buttons = self.menu_actions.winfo_children()
        current = self.root.focus_get()
        index = buttons.index(current) if current in buttons else 0
        buttons[(index + (-1 if backwards else 1)) % len(buttons)].focus_set()
        return "break"

    def select_level(self, index):
        old, new = self.project.level_paths[self.level_index], self.project.level_paths[index]
        if index == self.level_index:
            self.open_file(new, switch_level=False)
            return
        self.cancel_run()
        # Вкладка прошлого уровня уступает место файлу нового уровня.
        if old in self.open_tabs and new not in self.open_tabs:
            self.open_tabs[self.open_tabs.index(old)] = new
            editor = self.editors.pop(old)
            self.project.files[old] = editor.source()
            editor.destroy()
            if self.active == old:
                self.active = None
        self.level_index = index
        self.load_level()
        self.save_progress()

    def load_level(self):
        self.level = LEVELS[self.level_index]
        self.level_name.configure(text=self.level["name"])
        self.goal.configure(text=self.level["goal"])
        self.open_file(self.project.level_paths[self.level_index], switch_level=False)
        self.reset()
        self.show_guidance()

    def show_guidance(self, shown=0):
        self.hints_shown = shown
        hints = self.level["hints"]
        self.guide.configure(state="normal")
        self.guide.delete("1.0", "end")
        if shown:
            self.guide.insert("1.0", hints[shown - 1], "hint")
        else:
            self.guide.insert("1.0", self.level["guide"])
        self.guide.insert("end", "\n\n")
        self.guide.insert("end", self.level["syntax"] + "\n", "code")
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
        self.cargo_label.configure(text=f"В руках · {state.carrying or 'пусто'}")
        if len(maps) > 1:
            self.map_label.configure(text=f"{index + 1}/{len(maps)}")
            self.map_label.pack(side="right", before=self.goal, padx=(8, 0))
        else:
            self.map_label.pack_forget()

    def set_status(self, message="", color=MUTED):
        if message:
            self.status.configure(text=message, fg=color)
            self.status.pack(side="bottom", fill="x", padx=12, pady=(6, 7))
        else:
            self.status.pack_forget()

    def update_buttons(self):
        working = self.worker is not None
        waiting = self.result is not None
        for editor in self.editors.values():
            editor.text.configure(state="disabled" if working or waiting else "normal")
        self.run_button.configure(state="disabled" if working or self.playing else "normal")
        self.step_button.configure(state="disabled" if working or self.playing else "normal")
        for index, button in enumerate(self.tabs):
            if index == self.level_index:
                button.configure(bg=ACCENT, fg=DARK, activebackground=PRESSED, activeforeground=DARK)
            elif index in self.solved:
                button.configure(bg=MUTED, fg=DARK, activebackground=PRESSED, activeforeground=DARK)
            else:
                button.configure(bg=BUTTON, fg=TEXT, activebackground=HOVER, activeforeground=TEXT)
        if self.level_index in self.solved and self.level_index < len(LEVELS) - 1:
            self.next_button.pack(side="right", before=self.level_name, padx=(8, 0))
        else:
            self.next_button.pack_forget()

    def cancel_run(self):
        if self.job is not None:
            self.root.after_cancel(self.job)
            self.job = None
        self.stop_worker()
        self.playing = False
        self.frames.clear()
        self.result = None
        self.mark()

    def reset(self):
        self.cancel_run()
        self.show_field(0, Robot(self.level["maps"][0]).state)
        self.set_status()
        self.update_buttons()

    def start(self, autoplay):
        self.sync_files()
        files = dict(self.project.files)
        entry = self.project.level_paths[self.level_index]
        self.reset()
        self.playing = autoplay
        self.open_file(entry, switch_level=False)
        receiver, sender = self.context.Pipe(duplex=False)
        process = self.context.Process(target=run_in_process, args=(sender, files, entry, self.level),
                                       daemon=True)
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
            if not self.menu_open:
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
        process.join(timeout=0.05)
        if process.is_alive():
            process.kill()
            process.join()
        receiver.close()
        process.close()
        self.worker = None

    def advance(self):
        self.job = None
        if self.frames:
            frame = self.frames.popleft()
            self.show_field(frame.map_index, frame.state)
            self.mark(frame.file, frame.line)
        if self.frames:
            if self.playing:
                self.job = self.root.after(160, self.advance)
            self.update_buttons()
        else:
            self.finish(self.result.success, self.result.message, self.result.line, self.result.file)

    def mark(self, path=None, line=None, error=False):
        """Подсвечивает строку и открывает файл, в котором робот сейчас выполняет код."""
        for editor in self.editors.values():
            editor.marker()
        if path in self.project.files and line is not None:
            if path != self.active:
                self.open_file(path, switch_level=False)
            self.editors[path].marker(line, error)

    def finish(self, success, message, line=None, path=None):
        self.stop_worker()
        self.playing = False
        self.result = None
        if success:
            self.solved.add(self.level_index)
            if len(self.solved) == len(LEVELS):
                message = "Все уровни пройдены!"
        if line is not None:
            self.mark(path, line, error=True)
            message = f"Строка {line} · {message}"
            if path and path != self.project.level_paths[self.level_index]:
                message = f"{path.rpartition('/')[2]}, {message[0].lower()}{message[1:]}"
        self.set_status(message, TEXT if success else ACCENT)
        self.update_buttons()
        self.save_progress()

    def toggle_run(self, event=None):
        if self.menu_open:
            return "break"
        if self.playing:
            self.toggle_menu()
        elif self.worker is None:
            if self.result is not None:
                self.playing = True
                self.advance()
            else:
                self.start(autoplay=True)
        return "break"

    def step(self, event=None):
        if not self.menu_open and self.worker is None and not self.playing:
            if self.result is None:
                self.start(autoplay=False)
            else:
                self.advance()
        return "break"

    def close(self):
        self.cancel_run()
        self.save_progress()
        self.root.destroy()


if __name__ == "__main__":
    load_pixel_font()
    window = tk.Tk()
    Game(window)
    window.mainloop()
