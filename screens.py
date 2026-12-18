"""Экран выбора игрока и таблица результатов."""

import tkinter as tk
from tkinter import font, messagebox, ttk

from levels import LEVELS
from theme import ACCENT, BG, BORDER, BUTTON, DARK, EDITOR, MUTED, PANEL, SAND, TEXT, button, scrollbar


def panel(parent):
    return tk.Frame(parent, bg=PANEL, highlightthickness=2, highlightbackground=BORDER, highlightcolor=BORDER)


def entry(parent, typeface):
    return tk.Entry(parent, font=typeface, bg=EDITOR, fg=TEXT, insertbackground=TEXT,
                    selectbackground=BORDER, relief="flat", highlightthickness=2,
                    highlightbackground=BORDER, highlightcolor=ACCENT)


class PlayerScreen(tk.Frame):
    """Список игроков этого компьютера, добавление и удаление игрока."""

    def __init__(self, root, storage, fonts, on_play, on_results, on_exit):
        super().__init__(root, bg=BG)
        self.storage = storage
        self.on_play = on_play
        ui, small, title = fonts
        card = panel(self)
        card.place(relx=0.5, rely=0.5, anchor="center", width=600)
        tk.Label(card, text="Робот-программист", bg=PANEL, fg=ACCENT, font=title).pack(pady=(22, 4))
        tk.Label(card, text="Выбери игрока или добавь нового.", bg=PANEL, fg=MUTED, font=ui).pack(pady=(0, 14))

        body = tk.Frame(card, bg=PANEL)
        body.pack(fill="x", padx=28)
        listing = tk.Frame(body, bg=EDITOR)
        listing.pack(fill="x")
        self.listbox = tk.Listbox(listing, height=8, font=ui, bg=EDITOR, fg=TEXT, selectbackground=ACCENT,
                                  selectforeground=DARK, activestyle="none", relief="flat",
                                  highlightthickness=0, borderwidth=0, exportselection=False)
        list_scroll = scrollbar(listing, self.listbox.yview)
        list_scroll.pack(side="right", fill="y")
        self.listbox.configure(yscrollcommand=list_scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        self.listbox.bind("<Double-Button-1>", lambda event: self.play())
        self.listbox.bind("<Return>", lambda event: self.play())
        self.listbox.bind("<Delete>", lambda event: self.delete())

        adding = tk.Frame(body, bg=PANEL)
        adding.pack(fill="x", pady=(12, 0))
        tk.Label(adding, text="Новый игрок", bg=PANEL, fg=MUTED, font=small).pack(anchor="w")
        self.name = entry(adding, ui)
        self.name.pack(side="left", fill="x", expand=True, ipady=4)
        self.name.bind("<Return>", lambda event: self.add())
        button(adding, "Добавить", self.add, ui).pack(side="left", padx=(8, 0))
        self.message = tk.Label(body, text="", bg=PANEL, fg=ACCENT, font=small, anchor="w", justify="left",
                                wraplength=540)
        self.message.pack(fill="x", pady=(6, 0))

        actions = tk.Frame(card, bg=PANEL)
        actions.pack(fill="x", padx=28, pady=(10, 24))
        button(actions, "▶ Играть", self.play, ui, accent=True).pack(side="left")
        button(actions, "Результаты", on_results, ui).pack(side="left", padx=8)
        button(actions, "Выход", on_exit, ui).pack(side="right")
        button(actions, "Удалить", self.delete, ui).pack(side="right", padx=8)
        self.ids = []
        self.refresh()

    def refresh(self, select=None):
        self.listbox.delete(0, "end")
        self.ids = []
        players = self.storage.players()
        width = max((len(name) for _, name, _ in players), default=0)
        for player_id, name, solved in players:
            self.listbox.insert("end", f"{name:<{width}}  ·  решено {solved} из {len(LEVELS)}")
            self.ids.append(player_id)
        if self.ids:
            index = self.ids.index(select) if select in self.ids else 0
            self.listbox.selection_set(index)
            self.listbox.see(index)
            self.listbox.focus_set()
        else:
            self.show("Добавь первого игрока: впиши имя и нажми «Добавить».", MUTED)
            self.name.focus_set()

    def show(self, text, color=ACCENT):
        self.message.configure(text=text, fg=color)

    def selected(self):
        chosen = self.listbox.curselection()
        return self.ids[chosen[0]] if chosen else None

    def add(self):
        error = self.storage.check_name(self.name.get())
        if error:
            self.show(error)
            self.name.focus_set()
            return
        player_id = self.storage.add_player(self.name.get())
        self.name.delete(0, "end")
        self.show("")
        self.refresh(select=player_id)

    def play(self):
        player_id = self.selected()
        if player_id is None:
            self.show("Сначала выбери игрока в списке.")
            return
        self.on_play(player_id)

    def delete(self):
        player_id = self.selected()
        if player_id is None:
            self.show("Сначала выбери игрока в списке.")
            return
        name = self.storage.player_name(player_id)
        if messagebox.askyesno("Удаление игрока", f"Удалить игрока «{name}» вместе с файлами и результатами? "
                               "Это нельзя отменить.", icon="warning", parent=self):
            self.storage.delete_player(player_id)
            self.show(f"Игрок «{name}» удалён.", MUTED)
            self.refresh()


class ResultsView(tk.Frame):
    """Сводка по всем игрокам с поиском и сортировкой и прогресс выбранного игрока по уровням."""

    COLUMNS = (("name", "Игрок", 220), ("solved", "Решено", 110), ("attempts", "Запусков", 120),
               ("hints", "Подсказок", 120), ("last_seen", "Последняя игра", 200))
    LEVEL_COLUMNS = (("number", "№", 50), ("level", "Уровень", 230), ("status", "Статус", 120),
                     ("attempts", "Запусков", 110), ("hints", "Подсказок", 110),
                     ("steps", "Команд", 100), ("solved", "Решён", 190))

    def __init__(self, root, storage, fonts, on_back):
        super().__init__(root, bg=BG)
        self.storage = storage
        ui, small, title = fonts
        self.order, self.descending = "solved", True

        style = ttk.Style(self)
        style.theme_use("clam")
        row = font.Font(font=ui).metrics("linespace") + 10
        style.configure("Results.Treeview", background=EDITOR, fieldbackground=EDITOR, foreground=TEXT,
                        font=ui, rowheight=row, borderwidth=0)
        style.map("Results.Treeview", background=[("selected", ACCENT)], foreground=[("selected", DARK)])
        style.configure("Results.Treeview.Heading", background=PANEL, foreground=SAND, font=small,
                        relief="flat", borderwidth=0, padding=(6, 6))
        style.map("Results.Treeview.Heading", background=[("active", BUTTON)])

        card = panel(self)
        card.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.9, relheight=0.9)
        top = tk.Frame(card, bg=PANEL)
        top.pack(fill="x", padx=18, pady=(16, 10))
        tk.Label(top, text="Результаты", bg=PANEL, fg=ACCENT, font=title).pack(side="left")
        button(top, "← Назад", on_back, ui).pack(side="right")
        self.search = entry(top, ui)
        self.search.pack(side="right", padx=(0, 12), ipady=3)
        tk.Label(top, text="Поиск по имени", bg=PANEL, fg=MUTED, font=small).pack(side="right", padx=(0, 8))
        self.search.bind("<KeyRelease>", lambda event: self.refresh())

        self.players = self.table(card, self.COLUMNS, height=6)
        for key, heading, _ in self.COLUMNS:
            self.players.heading(key, command=lambda k=key: self.sort(k))
        self.players.bind("<<TreeviewSelect>>", lambda event: self.show_levels())
        self.caption = tk.Label(card, text="", bg=PANEL, fg=MUTED, font=small, anchor="w")
        self.caption.pack(fill="x", padx=18, pady=(12, 6))
        self.levels = self.table(card, self.LEVEL_COLUMNS, height=8, expand=True)
        for widget in (self.search, self.players, self.levels):
            widget.bind("<Escape>", lambda event: on_back() or "break")

    def table(self, parent, columns, height, expand=False):
        host = tk.Frame(parent, bg=EDITOR)
        host.pack(fill="both", expand=expand, padx=18, pady=(0, 16 if expand else 0))
        tree = ttk.Treeview(host, columns=[key for key, _, _ in columns], show="headings",
                            height=height, selectmode="browse", style="Results.Treeview")
        for key, heading, width in columns:
            tree.heading(key, text=heading, anchor="w")
            tree.column(key, width=width, minwidth=40, anchor="w", stretch=key in ("name", "level"))
        tree_scroll = scrollbar(host, tree.yview)
        tree_scroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=tree_scroll.set)
        tree.pack(side="left", fill="both", expand=True)
        return tree

    def sort(self, key):
        """Повторный щелчок по заголовку меняет направление сортировки."""
        self.descending = not self.descending if key == self.order else key != "name"
        self.order = key
        self.refresh()

    def refresh(self, select=None):
        chosen = self.players.selection()
        select = select or (int(chosen[0]) if chosen else None)
        for key, heading, _ in self.COLUMNS:
            arrow = (" ↓" if self.descending else " ↑") if key == self.order else ""
            self.players.heading(key, text=heading + arrow)
        self.players.delete(*self.players.get_children())
        rows = self.storage.results(self.search.get(), self.order, self.descending)
        for player_id, name, solved, attempts, hints, last_seen in rows:
            self.players.insert("", "end", iid=str(player_id),
                                values=(name, f"{solved} из {len(LEVELS)}", attempts, hints, last_seen))
        if rows:
            ids = [str(row[0]) for row in rows]
            target = str(select) if str(select) in ids else ids[0]
            self.players.selection_set(target)
            self.players.see(target)
        self.show_levels()

    def show_levels(self):
        self.levels.delete(*self.levels.get_children())
        chosen = self.players.selection()
        if not chosen:
            self.caption.configure(text="Игроки не найдены." if self.search.get().strip()
                                   else "Пока нет ни одного игрока.")
            return
        player_id = int(chosen[0])
        self.caption.configure(text=f"Уровни игрока {self.storage.player_name(player_id)}")
        progress = self.storage.player_levels(player_id)
        for index, level in enumerate(LEVELS):
            attempts, hints, steps, solved = progress.get(index, (0, 0, None, None))
            status = "решён" if solved else "начат" if attempts or hints else "—"
            self.levels.insert("", "end", values=(index + 1, level["name"], status, attempts, hints,
                                                  steps if steps is not None else "—", solved or "—"))

    def open(self, select=None):
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.lift()
        self.refresh(select)
        self.players.focus_set()

    def close(self):
        self.place_forget()
