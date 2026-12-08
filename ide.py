"""Панель кода в стиле IDE: проводник файлов, вкладки и редактор с подсказками."""

from io import StringIO
import keyword
from pathlib import Path
import re
import tkinter as tk
from tkinter import font, messagebox, ttk
import tokenize

from project import parent
from theme import ACCENT, BORDER, BUTTON, COMMAND, EDITOR, ERROR, FAINT, HOVER, KEYWORD, MUTED, PANEL, SAND, TEXT, button, scrollbar


COMMANDS = {"move", "turn_left", "turn_right", "pick_up", "drop", "can_move", "at_goal", "get_item_type", "range"}
ICONS = Path(__file__).with_name("assets") / "icons"
NEW_ITEM = "\0new"


class Explorer(tk.Frame):
    """Дерево файлов проекта с созданием, переименованием и удалением."""

    def __init__(self, parent_widget, project, typeface, on_open, on_rename, on_delete, active):
        super().__init__(parent_widget, bg=PANEL)
        self.project = project
        self.active = active
        self.typeface = typeface
        self.on_open, self.on_rename, self.on_delete = on_open, on_rename, on_delete
        self.icons = {path.stem: tk.PhotoImage(master=self, file=path) for path in ICONS.glob("*.png")}
        self.editing = None

        style = ttk.Style(self)
        style.theme_use("clam")
        row = font.Font(font=typeface).metrics("linespace") + 8
        style.configure("Explorer.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        font=typeface, rowheight=row, borderwidth=0, indent=14)
        style.map("Explorer.Treeview", background=[("selected", BUTTON)], foreground=[("selected", TEXT)])
        style.layout("Explorer.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.layout("Explorer.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
            ("Treeitem.indicator", {"side": "left", "sticky": ""}),
            ("Treeitem.image", {"side": "left", "sticky": ""}),
            ("Treeitem.text", {"side": "left", "sticky": ""}),
        ]})])
        style.configure("Explorer.Treeview.Item", indicatorsize=10, indicatormargins=(2, 2, 4, 2),
                        foreground=MUTED)

        header = self.header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x", padx=(10, 6), pady=(6, 4))
        tk.Label(header, text="ФАЙЛЫ", bg=PANEL, fg=MUTED, font=typeface).pack(side="left")
        for icon, is_folder in (("new_folder", True), ("new_file", False)):
            control = button(header, "", lambda f=is_folder: self.start_create(f), typeface,
                             compact=True, image=self.icons[icon])
            control.configure(padx=2, pady=2)
            control.pack(side="right", padx=(4, 0))

        self.message = tk.Label(self, text="", bg=PANEL, fg=ACCENT, font=typeface,
                                justify="left", anchor="w")
        self.bind("<Configure>", lambda event: self.message.configure(wraplength=event.width - 16))
        body = tk.Frame(self, bg=PANEL)
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, show="tree", selectmode="browse", style="Explorer.Treeview")
        tree_scroll = scrollbar(body, self.tree.yview)
        tree_scroll.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.selected)
        self.tree.bind("<<TreeviewOpen>>", lambda event: self.folder_icon(True))
        self.tree.bind("<<TreeviewClose>>", lambda event: self.folder_icon(False))
        self.tree.bind("<Button-3>", self.context_menu)
        self.tree.bind("<F2>", lambda event: self.start_rename())
        self.tree.bind("<Delete>", lambda event: self.delete())

        self.menu = tk.Menu(self, tearoff=False, bg=PANEL, fg=TEXT, activebackground=HOVER,
                            activeforeground=TEXT, disabledforeground=FAINT, font=typeface,
                            borderwidth=1, relief="solid")
        self.menu.add_command(label="Новый файл", command=lambda: self.start_create(False))
        self.menu.add_command(label="Новая папка", command=lambda: self.start_create(True))
        self.menu.add_separator()
        self.menu.add_command(label="Переименовать   F2", command=self.start_rename)
        self.menu.add_command(label="Удалить   Delete", command=self.delete)
        self.opened = set()
        self.refresh()

    def refresh(self):
        self.opened = {item for item in self.opened if self.project.is_folder(item)}
        self.tree.delete(*self.tree.get_children())

        def insert(folder):
            folders, files = self.project.children(folder)
            for path in folders:
                is_open = path in self.opened
                self.tree.insert(folder, "end", iid=path, text=" " + path.rpartition("/")[2], open=is_open,
                                 image=self.icons["folder_open" if is_open else "folder"])
                insert(path)
            for path in files:
                icon = "level" if self.project.level_of(path) is not None else "file"
                self.tree.insert(folder, "end", iid=path, text=" " + path.rpartition("/")[2],
                                 image=self.icons[icon])

        insert("")

    def folder_icon(self, is_open):
        item = self.tree.focus()
        if self.project.is_folder(item):
            (self.opened.add if is_open else self.opened.discard)(item)
            self.tree.item(item, image=self.icons["folder_open" if is_open else "folder"])

    def reveal(self, path):
        """Выделяет открытый файл. Свёрнутые папки остаются свёрнутыми."""
        if not path or not self.tree.exists(path):
            self.tree.selection_remove(self.tree.selection())
            return
        self.tree.selection_set(path)
        self.tree.focus(path)
        folder = parent(path)
        while folder and folder in self.opened:
            folder = parent(folder)
        if not folder:
            self.tree.see(path)

    def selected(self, event):
        # Выделение приходит и после reveal(), поэтому уже открытый файл пропускается.
        item = self.tree.focus()
        if item in self.project.files and item != self.active():
            self.on_open(item)

    def target_folder(self):
        item = self.tree.focus()
        if self.project.is_folder(item):
            return item
        return parent(item) if item in self.project.files else ""

    def context_menu(self, event):
        item = self.tree.identify_row(event.y)
        if item:
            self.tree.selection_set(item)
            self.tree.focus(item)
        else:
            self.tree.selection_remove(self.tree.selection())
            self.tree.focus("")
        state = "normal" if item and not self.project.locked(item) else "disabled"
        self.menu.entryconfigure(3, state=state)
        self.menu.entryconfigure(4, state=state)
        self.menu.tk_popup(event.x_root, event.y_root)

    def show_message(self, text=""):
        if text:
            self.message.configure(text=text)
            self.message.pack(fill="x", padx=10, pady=(0, 6), after=self.header)
        else:
            self.message.pack_forget()

    def start_create(self, is_folder):
        self.finish_edit(commit=False)
        folder = self.target_folder()
        if folder:
            self.opened.add(folder)
            self.tree.item(folder, open=True, image=self.icons["folder_open"])
        index = 0 if is_folder else len(self.project.children(folder)[0])
        self.tree.insert(folder, index, iid=NEW_ITEM, text="",
                         image=self.icons["folder" if is_folder else "file"])
        self.edit(NEW_ITEM, "", folder, is_folder, None)

    def start_rename(self):
        item = self.tree.focus()
        if item and not self.project.locked(item):
            self.finish_edit(commit=False)
            name = item.rpartition("/")[2]
            is_folder = self.project.is_folder(item)
            self.edit(item, name if is_folder else name[:-3], parent(item), is_folder, item)

    def edit(self, item, name, folder, is_folder, current):
        """Поле ввода поверх строки дерева, как в редакторах кода."""
        self.tree.see(item)
        depth = 0 if not folder else folder.count("/") + 1
        offset = 14 * depth + 34
        entry = tk.Entry(self.tree, font=self.typeface, bg=EDITOR, fg=TEXT, insertbackground=ACCENT,
                         selectbackground=BORDER, relief="flat", highlightthickness=1,
                         highlightbackground=ACCENT, highlightcolor=ACCENT)
        entry.insert(0, name)
        entry.select_range(0, "end")
        entry.focus_set()

        def place():
            bounds = self.tree.bbox(item) if self.tree.exists(item) else ""
            if bounds and entry.winfo_exists():
                x, y, width, height = bounds
                entry.place(x=x + offset, y=y, width=max(60, width - offset - 2), height=height)

        self.after_idle(place)
        entry.bind("<Return>", lambda event: self.finish_edit(commit=True))
        entry.bind("<KP_Enter>", lambda event: self.finish_edit(commit=True))
        entry.bind("<Escape>", lambda event: self.finish_edit(commit=False) or "break")
        entry.bind("<FocusOut>", lambda event: self.finish_edit(commit=True, quiet=True))
        self.editing = (entry, folder, is_folder, current)

    def finish_edit(self, commit, quiet=False):
        if self.editing is None:
            return
        entry, folder, is_folder, current = self.editing
        if commit:
            path, error = self.project.make_path(folder, entry.get(), is_folder, current)
            if error and not quiet:
                self.show_message(error)
                return
            if error or path == current:
                commit = False
        self.editing = None
        entry.destroy()
        self.show_message()
        if self.tree.exists(NEW_ITEM):
            self.tree.delete(NEW_ITEM)
        if not commit:
            self.tree.focus_set()
            return
        if current is None:
            self.project.create(path, is_folder)
            if is_folder:
                self.opened.add(path)
            self.refresh()
            self.reveal(path)
            if not is_folder:
                self.on_open(path)
        else:
            if is_folder:
                self.opened = {path + item[len(current):] if item == current or item.startswith(current + "/")
                               else item for item in self.opened}
            moved = self.project.rename(current, path)
            self.refresh()
            self.reveal(path)
            self.on_rename(moved)
        self.tree.focus_set()

    def delete(self):
        item = self.tree.focus()
        if not item or self.project.locked(item):
            return
        name = item.rpartition("/")[2]
        if self.project.is_folder(item):
            count = len(self.project.contents(item))
            question = f"Удалить папку «{name}»?" + (f" Файлов внутри: {count}." if count else "")
        else:
            question = f"Удалить файл «{name}»?"
        if messagebox.askyesno("Удаление", question + " Это нельзя отменить.", icon="warning", parent=self):
            removed = self.project.delete(item)
            self.refresh()
            self.on_delete(removed)


class TabBar(tk.Frame):
    """Вкладки открытых файлов. Колесо мыши прокручивает их по горизонтали."""

    def __init__(self, parent_widget, typeface, on_select, on_close):
        super().__init__(parent_widget, bg=PANEL)
        self.typeface = typeface
        self.on_select, self.on_close = on_select, on_close
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, height=1)
        self.canvas.pack(fill="x")
        self.strip = tk.Frame(self.canvas, bg=PANEL)
        self.canvas.create_window(0, 0, window=self.strip, anchor="nw")
        self.strip.bind("<Configure>", self.resized)
        self.canvas.bind("<Configure>", lambda event: self.reveal(self.active_tab))
        self.active_tab = None
        for widget in (self.canvas, self.strip):
            widget.bind("<MouseWheel>", lambda event: self.scroll(-1 if event.delta > 0 else 1))
            widget.bind("<Button-4>", lambda event: self.scroll(-1))
            widget.bind("<Button-5>", lambda event: self.scroll(1))

    def scroll(self, direction):
        self.canvas.xview_scroll(direction * 40, "units")

    def show(self, paths, active):
        for child in self.strip.winfo_children():
            child.destroy()
        self.active_tab = None
        for path in paths:
            current = path == active
            tab = tk.Frame(self.strip, bg=EDITOR if current else PANEL, cursor="hand2",
                           highlightthickness=0)
            tab.pack(side="left", padx=(0, 1))
            tk.Frame(tab, bg=ACCENT if current else PANEL, height=2).pack(fill="x")
            title = tk.Label(tab, text=path.rpartition("/")[2], font=self.typeface,
                             bg=tab["bg"], fg=TEXT if current else MUTED, padx=10, pady=5)
            title.pack(side="left")
            close = tk.Label(tab, text="×", font=self.typeface, bg=tab["bg"],
                             fg=TEXT if current else MUTED, padx=6)
            close.pack(side="left", padx=(0, 4))
            close.bind("<Enter>", lambda event, label=close: label.configure(fg=ACCENT))
            close.bind("<Leave>", lambda event, label=close, c=current: label.configure(fg=TEXT if c else MUTED))
            close.bind("<Button-1>", lambda event, p=path: self.on_close(p))
            for widget in (tab, title):
                widget.bind("<Button-1>", lambda event, p=path: self.on_select(p))
            for widget in (tab, title, close):
                widget.bind("<Button-2>", lambda event, p=path: self.on_close(p))
                widget.bind("<MouseWheel>", lambda event: self.scroll(-1 if event.delta > 0 else 1))
                widget.bind("<Button-4>", lambda event: self.scroll(-1))
                widget.bind("<Button-5>", lambda event: self.scroll(1))
            if current:
                self.active_tab = tab
                tab.bind("<Configure>", lambda event, t=tab: self.reveal(t), add="+")

    def resized(self, event):
        self.canvas.configure(height=event.height, scrollregion=(0, 0, event.width, 0))

    def reveal(self, tab):
        """Прокручивает полосу так, чтобы активная вкладка была видна целиком."""
        if tab is None or not tab.winfo_exists() or self.canvas.winfo_width() <= 1:
            return
        width = self.strip.winfo_reqwidth()
        self.canvas.configure(scrollregion=(0, 0, width, 0))
        left, right = tab.winfo_x(), tab.winfo_x() + tab.winfo_width()
        first, last = self.canvas.xview()
        if not width:
            return
        if left < first * width:
            self.canvas.xview_moveto(left / width)
        elif right > last * width:
            self.canvas.xview_moveto((right - self.canvas.winfo_width()) / width)


class CodeEditor(tk.Frame):
    def __init__(self, parent, mono, extra_names=set):
        super().__init__(parent, bg=EDITOR)
        self.extra_names = extra_names
        self.gutter = tk.Canvas(self, width=40, bg=PANEL, highlightthickness=0)
        self.gutter.pack(side="left", fill="y")
        self.mono = mono
        self.text = tk.Text(
            self, bg=EDITOR, fg=TEXT, insertbackground=ACCENT, selectbackground=HOVER, selectforeground=TEXT,
            font=mono, undo=True, wrap="none", padx=8, pady=10, spacing1=3, spacing3=3,
            relief="flat", borderwidth=0, highlightthickness=0, height=8, width=1,
        )
        self.scroll = scrollbar(self, self.text.yview)
        self.scroll.pack(side="right", fill="y")
        self.horizontal = scrollbar(self, self.text.xview)
        self.horizontal.configure(orient="horizontal")
        self.horizontal.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.configure(yscrollcommand=self.scrolled, xscrollcommand=self.horizontal.set)
        for tag, color in (
            ("keyword", KEYWORD), ("command", COMMAND), ("number", SAND),
            ("comment", FAINT), ("string", SAND),
        ):
            self.text.tag_configure(tag, foreground=color)
        self.text.tag_configure("active", background=BUTTON)
        self.text.tag_configure("error", background=ERROR)
        self.text.tag_lower("active")
        self.text.tag_lower("error")
        self.text.tag_raise("sel")
        self.names = set()
        self.completions = tk.Listbox(
            self, bg=PANEL, fg=TEXT, font=mono, selectbackground=BUTTON,
            selectforeground=TEXT, activestyle="none", exportselection=False,
            takefocus=False, borderwidth=0, highlightthickness=2,
            highlightbackground=BORDER, selectborderwidth=0,
        )
        self.completions.bind("<Button-1>", self.choose_completion)
        self.text.bind("<<Modified>>", self.highlight)
        self.text.bind("<Configure>", self.draw_numbers)
        self.text.bind("<Configure>", self.hide_completion, add="+")
        self.text.bind("<KeyRelease>", self.completion_key)
        self.text.bind("<Control-space>", lambda event: self.show_completions(force=True))
        self.text.bind("<Down>", lambda event: self.move_completion(1))
        self.text.bind("<Up>", lambda event: self.move_completion(-1))
        self.text.bind("<Escape>", self.hide_completion)
        self.text.bind("<FocusOut>", self.hide_completion)
        self.text.bind("<Button-1>", self.hide_completion)
        self.text.bind("<MouseWheel>", self.hide_completion)
        self.text.bind("<Button-4>", self.hide_completion)
        self.text.bind("<Button-5>", self.hide_completion)
        self.scroll.bind("<Button-1>", self.hide_completion, add="+")
        self.horizontal.bind("<Button-1>", self.hide_completion, add="+")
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
                                    fill=FAINT, font=self.mono)
            line += 1

    def highlight(self, event=None):
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        for tag in ("keyword", "command", "number", "comment", "string", "active", "error"):
            self.text.tag_remove(tag, "1.0", "end")
        tags = {tokenize.NUMBER: "number", tokenize.COMMENT: "comment", tokenize.STRING: "string"}
        self.names.clear()
        try:
            for token in tokenize.generate_tokens(StringIO(self.source()).readline):
                tag = tags.get(token.type)
                if token.type == tokenize.NAME:
                    self.names.add(token.string)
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
        self.hide_completion()
        self.text.delete("1.0", "end")
        self.text.insert("1.0", source)
        self.text.edit_reset()
        self.text.mark_set("insert", "end-1c")
        self.text.see("1.0")

    def marker(self, line=None, error=False):
        self.hide_completion()
        self.text.tag_remove("active", "1.0", "end")
        self.text.tag_remove("error", "1.0", "end")
        if line:
            self.text.tag_add("error" if error else "active", f"{line}.0", f"{line + 1}.0")
            self.text.see(f"{line}.0")

    def indent(self, event):
        if self.completions.winfo_manager():
            return self.choose_completion()
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", "    ")
        return "break"

    def unindent(self, event):
        self.hide_completion()
        line = self.text.get("insert linestart", "insert lineend")
        spaces = min(4, len(line) - len(line.lstrip(" ")))
        self.text.delete("insert linestart", f"insert linestart + {spaces} chars")
        return "break"

    def newline(self, event):
        if self.completions.winfo_manager():
            return self.choose_completion()
        prefix = self.text.get("insert linestart", "insert")
        spaces = len(prefix) - len(prefix.lstrip(" "))
        if prefix.rstrip().endswith(":"):
            spaces += 4
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", "\n" + " " * spaces)
        return "break"

    def select_all(self, event):
        self.hide_completion()
        self.text.tag_add("sel", "1.0", "end-1c")
        return "break"

    def hide_completion(self, event=None):
        if self.completions.winfo_manager():
            self.completions.place_forget()
            if event is not None and event.keysym == "Escape":
                return "break"

    def completion_key(self, event):
        if event.keysym in ("Up", "Down", "Return", "Tab", "Escape",
                            "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R"):
            return
        if event.keysym == "space" and event.state & 4:
            return
        if event.state & 4 or event.keysym in ("Left", "Right", "Home", "End", "Prior", "Next", "Delete"):
            self.hide_completion()
        else:
            self.show_completions()

    def show_completions(self, force=False):
        self.hide_completion()
        if str(self.text["state"]) == "disabled" or self.text.tag_ranges("sel"):
            return "break"
        before = self.text.get("insert linestart", "insert")
        match = re.search(r"\w+$", before)
        prefix = match.group() if match else ""
        if (not prefix and not force) or (prefix and not prefix.isidentifier()):
            return "break"
        if {"comment", "string"} & set(self.text.tag_names("insert - 1 char")):
            return "break"
        try:
            # tokenize распознаёт открытые кавычки, когда строка ещё дописывается.
            for token in tokenize.generate_tokens(StringIO(self.text.get("1.0", "insert")).readline):
                if token.type == tokenize.ERRORTOKEN and token.string in ("'", '"'):
                    return "break"
        except (tokenize.TokenError, SyntaxError) as error:
            if "string" in str(error):
                return "break"
        names = COMMANDS | set(keyword.kwlist) | self.names | self.extra_names()
        matches = sorted(
            name for name in names
            if name.startswith(prefix) and (name != prefix or name in COMMANDS or force)
        )
        bounds = self.text.bbox("insert")
        if not matches or bounds is None:
            return "break"
        self.completions.delete(0, "end")
        for name in matches:
            self.completions.insert("end", name + "()" if name in COMMANDS else name)
            color = TEXT
            if name in COMMANDS:
                color = COMMAND
            elif keyword.iskeyword(name):
                color = KEYWORD
            self.completions.itemconfigure("end", foreground=color)
        self.completions.selection_set(0)
        self.completions.activate(0)
        self.completion_names = matches
        suffix = re.match(r"\w*", self.text.get("insert", "insert lineend")).group()
        self.completion_start = self.text.index(f"insert - {len(prefix)} chars")
        self.completion_end = self.text.index(f"insert + {len(suffix)} chars")
        x, y, _, line_height = bounds
        typeface = font.Font(font=self.mono)
        row_height = typeface.metrics("linespace")
        available_rows = max(1, (self.text.winfo_height() // row_height - 1) // 2)
        rows = min(6, len(matches), available_rows)
        self.completions.configure(height=rows)
        height = self.completions.winfo_reqheight()
        label_width = max(typeface.measure(self.completions.get(i)) for i in range(len(matches)))
        width = min(self.text.winfo_width(), label_width + 22)
        x = max(0, min(x, self.text.winfo_width() - width))
        if y + line_height + height <= self.text.winfo_height():
            y += line_height
        else:
            y -= height
        self.completions.place(x=self.text.winfo_x() + x, y=self.text.winfo_y() + max(0, y),
                               width=width, height=height)
        self.completions.lift()
        return "break"

    def move_completion(self, direction):
        if self.completions.winfo_manager():
            selected = (self.completions.curselection()[0] + direction) % self.completions.size()
            self.completions.selection_clear(0, "end")
            self.completions.selection_set(selected)
            self.completions.activate(selected)
            self.completions.see(selected)
            return "break"

    def choose_completion(self, event=None):
        if event is not None:
            selected = self.completions.nearest(event.y)
        else:
            selected = self.completions.curselection()[0]
        name = self.completion_names[selected]
        following = self.text.get(self.completion_end, f"{self.completion_end} lineend").lstrip()
        insert = name
        if name in COMMANDS and not following.startswith("("):
            insert += "()"
        self.text.edit_separator()
        self.text.configure(autoseparators=False)
        self.text.delete(self.completion_start, self.completion_end)
        self.text.insert(self.completion_start, insert)
        self.text.mark_set("insert", f"{self.completion_start} + {len(insert)} chars")
        if name == "range" and insert.endswith("()"):
            self.text.mark_set("insert", "insert - 1 char")
        self.text.configure(autoseparators=True)
        self.text.edit_separator()
        self.hide_completion()
        self.text.focus_set()
        return "break"
