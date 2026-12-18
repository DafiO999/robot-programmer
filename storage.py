"""База данных SQLite: игроки, файлы их проектов, прогресс по уровням и журнал запусков."""

from datetime import datetime
import json
from pathlib import Path
import sqlite3


DB_FILE = Path(__file__).with_name("robot.db")
OLD_SAVE = Path(__file__).with_name("progress.json")
NAME_LIMIT = 24

SCHEMA = """
CREATE TABLE IF NOT EXISTS players (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    name_key    TEXT NOT NULL UNIQUE,
    created     TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    level       INTEGER NOT NULL DEFAULT 0,
    active_file TEXT
);
CREATE TABLE IF NOT EXISTS files (
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    path      TEXT NOT NULL,
    content   TEXT,
    PRIMARY KEY (player_id, path)
);
CREATE TABLE IF NOT EXISTS tabs (
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    path      TEXT NOT NULL,
    PRIMARY KEY (player_id, position)
);
CREATE TABLE IF NOT EXISTS progress (
    player_id  INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    level      INTEGER NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 0,
    hints      INTEGER NOT NULL DEFAULT 0,
    best_steps INTEGER,
    solved     TEXT,
    PRIMARY KEY (player_id, level)
);
CREATE TABLE IF NOT EXISTS runs (
    id        INTEGER PRIMARY KEY,
    player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
    level     INTEGER NOT NULL,
    started   TEXT NOT NULL,
    success   INTEGER NOT NULL,
    steps     INTEGER NOT NULL,
    message   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_by_player ON runs (player_id, level);
"""

# Столбцы таблицы результатов и выражения для сортировки по ним.
RESULT_ORDER = {
    "name": "p.name_key",
    "solved": "solved",
    "attempts": "attempts",
    "hints": "hints",
    "last_seen": "p.last_seen",
}


def name_key(name):
    """Ключ имени без учёта регистра: SQLite сам не приводит к одному регистру кириллицу."""
    return " ".join(name.split()).casefold()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class Storage:
    def __init__(self, path=DB_FILE):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    # Игроки

    def check_name(self, name):
        """Возвращает текст ошибки для поля ввода или None, если имя подходит."""
        name = " ".join(name.split())
        if not name:
            return "Введи имя игрока."
        if len(name) > NAME_LIMIT:
            return f"Имя длиннее {NAME_LIMIT} символов."
        if not all(char.isalnum() or char in " -" for char in name):
            return "В имени допустимы буквы, цифры, пробел и дефис."
        if self.db.execute("SELECT 1 FROM players WHERE name_key = ?", (name_key(name),)).fetchone():
            return "Игрок с таким именем уже есть."
        return None

    def add_player(self, name):
        name = " ".join(name.split())
        error = self.check_name(name)
        if error:
            raise ValueError(error)
        with self.db:
            cursor = self.db.execute(
                "INSERT INTO players (name, name_key, created, last_seen) VALUES (?, ?, ?, ?)",
                (name, name_key(name), now(), now()))
        return cursor.lastrowid

    def delete_player(self, player_id):
        with self.db:
            self.db.execute("DELETE FROM players WHERE id = ?", (player_id,))

    def players(self):
        """Игроки для экрана выбора: недавние сверху."""
        return self.db.execute("""
            SELECT p.id, p.name, COUNT(r.solved)
            FROM players p LEFT JOIN progress r ON r.player_id = p.id
            GROUP BY p.id ORDER BY p.last_seen DESC, p.name_key
        """).fetchall()

    def player_name(self, player_id):
        row = self.db.execute("SELECT name FROM players WHERE id = ?", (player_id,)).fetchone()
        return row[0] if row else None

    # Сохранение проекта

    def load(self, player_id):
        """Данные игрока в том же виде, в каком их понимает Project.load()."""
        level, active = self.db.execute(
            "SELECT level, active_file FROM players WHERE id = ?", (player_id,)).fetchone()
        files, folders = {}, []
        for path, content in self.db.execute(
                "SELECT path, content FROM files WHERE player_id = ? ORDER BY path", (player_id,)):
            if content is None:
                folders.append(path)
            else:
                files[path] = content
        tabs = [path for (path,) in self.db.execute(
            "SELECT path FROM tabs WHERE player_id = ? ORDER BY position", (player_id,))]
        solved = [level for (level,) in self.db.execute(
            "SELECT level FROM progress WHERE player_id = ? AND solved IS NOT NULL", (player_id,))]
        data = {"level": level, "solved": solved, "tabs": tabs, "active": active}
        if files:
            data.update(files=files, folders=folders)
        return data

    def save(self, player_id, level, project, tabs, active):
        """Записывает файлы, вкладки и текущий уровень одной транзакцией."""
        with self.db:
            self.db.execute("DELETE FROM files WHERE player_id = ?", (player_id,))
            self.db.executemany("INSERT INTO files VALUES (?, ?, ?)",
                                [(player_id, path, code) for path, code in project["files"].items()]
                                + [(player_id, path, None) for path in project["folders"]])
            self.db.execute("DELETE FROM tabs WHERE player_id = ?", (player_id,))
            self.db.executemany("INSERT INTO tabs VALUES (?, ?, ?)",
                                [(player_id, index, path) for index, path in enumerate(tabs)])
            self.db.execute("UPDATE players SET level = ?, active_file = ?, last_seen = ? WHERE id = ?",
                            (level, active, now(), player_id))

    # Статистика

    def record_run(self, player_id, level, success, steps, message):
        """Записывает запуск в журнал и обновляет попытки, лучший результат и дату решения."""
        with self.db:
            self.db.execute(
                "INSERT INTO runs (player_id, level, started, success, steps, message) VALUES (?, ?, ?, ?, ?, ?)",
                (player_id, level, now(), int(success), steps, message))
            self.db.execute("""
                INSERT INTO progress (player_id, level, attempts) VALUES (?, ?, 1)
                ON CONFLICT (player_id, level) DO UPDATE SET attempts = attempts + 1
            """, (player_id, level))
            if success:
                self.db.execute("""
                    UPDATE progress SET solved = COALESCE(solved, ?),
                        best_steps = MIN(COALESCE(best_steps, ?), ?)
                    WHERE player_id = ? AND level = ?
                """, (now(), steps, steps, player_id, level))

    def record_hints(self, player_id, level, shown):
        """Запоминает наибольшее число открытых подсказок на уровне."""
        with self.db:
            self.db.execute("""
                INSERT INTO progress (player_id, level, hints) VALUES (?, ?, ?)
                ON CONFLICT (player_id, level) DO UPDATE SET hints = MAX(hints, excluded.hints)
            """, (player_id, level, shown))

    def level_stats(self, player_id, level):
        row = self.db.execute("SELECT attempts, hints, best_steps FROM progress WHERE player_id = ? AND level = ?",
                              (player_id, level)).fetchone()
        return row or (0, 0, None)

    def results(self, search="", order="solved", descending=True):
        """Сводка по игрокам с поиском по имени и сортировкой по выбранному столбцу."""
        direction = "DESC" if descending else "ASC"
        pattern = "%" + name_key(search).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return self.db.execute(f"""
            SELECT p.id, p.name, COUNT(r.solved) AS solved, COALESCE(SUM(r.attempts), 0) AS attempts,
                   COALESCE(SUM(r.hints), 0) AS hints, p.last_seen
            FROM players p LEFT JOIN progress r ON r.player_id = p.id
            WHERE p.name_key LIKE ? ESCAPE '\\'
            GROUP BY p.id
            ORDER BY {RESULT_ORDER[order]} {direction}, p.name_key
        """, (pattern,)).fetchall()

    def player_levels(self, player_id):
        """Прогресс игрока по уровням: номер уровня → (попытки, подсказки, команды, дата решения)."""
        return {level: rest for level, *rest in self.db.execute(
            "SELECT level, attempts, hints, best_steps, solved FROM progress WHERE player_id = ?", (player_id,))}

    # Перенос старого сохранения

    def import_old_save(self, path=OLD_SAVE, name="Игрок"):
        """Переносит progress.json прежних версий в первого игрока, если база ещё пуста."""
        if self.db.execute("SELECT 1 FROM players").fetchone():
            return None
        try:
            data = json.loads(path.read_text())
            files, folders, solved, level = data["files"], data["folders"], data["solved"], data["level"]
            assert isinstance(files, dict) and isinstance(folders, list) and isinstance(level, int)
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            return None
        player_id = self.add_player(name)
        self.save(player_id, level, {"files": files, "folders": folders},
                  [tab for tab in data.get("tabs", []) if tab in files], data.get("active"))
        with self.db:
            self.db.executemany(
                "INSERT INTO progress (player_id, level, attempts, solved) VALUES (?, ?, 0, ?)",
                [(player_id, index, now()) for index in solved if isinstance(index, int)])
        return player_id
