"""Файлы и папки проекта игрока: файлы уровней и собственные модули."""

import keyword


LEVELS_FOLDER = "уровни"
HELPERS = (
    "# Свои функции можно хранить в отдельных файлах\n"
    "# и подключать в файле уровня строкой:\n"
    "# from помощники import turn_around\n"
    "\n"
    "def turn_around():\n"
    "    turn_left()\n"
    "    turn_left()\n"
)


def parent(path):
    return path.rpartition("/")[0]


def join(folder, name):
    return f"{folder}/{name}" if folder else name


class Project:
    def __init__(self, levels):
        self.level_paths = [
            join(LEVELS_FOLDER, f"{index + 1:02d}_{level['name'].lower().replace(' ', '_')}.py")
            for index, level in enumerate(levels)
        ]
        self.starters = [level["starter"] for level in levels]
        self.files = dict(zip(self.level_paths, self.starters), **{"помощники.py": HELPERS})
        self.folders = {LEVELS_FOLDER}

    def level_of(self, path):
        return self.level_paths.index(path) if path in self.level_paths else None

    def locked(self, path):
        return path == LEVELS_FOLDER or path in self.level_paths

    def is_folder(self, path):
        return path in self.folders

    def children(self, folder):
        folders = sorted(path for path in self.folders if parent(path) == folder)
        files = sorted(path for path in self.files if parent(path) == folder)
        return folders, files

    def contents(self, folder):
        prefix = folder + "/"
        return [path for path in self.files if path.startswith(prefix)]

    def make_path(self, folder, name, is_folder, current=None):
        """Возвращает путь нового имени или текст ошибки для поля ввода."""
        name = name.strip()
        if not is_folder and name.endswith(".py"):
            name = name[:-3]
        if not name:
            return None, "Введи имя."
        if keyword.iskeyword(name):
            return None, f"«{name}» — слово Python. Выбери другое имя."
        if not name.isidentifier() or name.startswith("_"):
            return None, "Имя может содержать буквы, цифры и _ и не может начинаться с цифры или _."
        path = join(folder, name if is_folder else name + ".py")
        taken = path in self.files or path in self.folders or join(folder, name) in self.folders
        if is_folder:
            taken = taken or join(folder, name + ".py") in self.files
        if path != current and taken:
            return None, "Такое имя уже есть в этой папке."
        return path, None

    def create(self, path, is_folder):
        if is_folder:
            self.folders.add(path)
        else:
            self.files[path] = ""

    def rename(self, old, new):
        """Переименовывает файл или папку и возвращает новые пути затронутых файлов."""
        if old in self.files:
            self.files[new] = self.files.pop(old)
            return {old: new}
        moved = {path: new + path[len(old):] for path in self.contents(old)}
        for path, target in moved.items():
            self.files[target] = self.files.pop(path)
        self.folders = {new + path[len(old):] if path == old or path.startswith(old + "/") else path
                        for path in self.folders}
        return moved

    def delete(self, path):
        """Удаляет файл или папку с содержимым и возвращает удалённые файлы."""
        if path in self.files:
            del self.files[path]
            return [path]
        removed = self.contents(path)
        for file in removed:
            del self.files[file]
        self.folders = {folder for folder in self.folders
                        if folder != path and not folder.startswith(path + "/")}
        return removed

    def to_dict(self):
        return {"files": self.files, "folders": sorted(self.folders)}

    def load(self, data):
        """Загружает сохранённый проект. Старое сохранение с черновиками уровней тоже подходит."""
        if "drafts" in data:
            drafts = data["drafts"]
            assert len(drafts) == len(self.level_paths) and all(isinstance(code, str) for code in drafts)
            self.files.update(zip(self.level_paths, drafts))
            return
        files, folders = data["files"], data["folders"]
        assert all(isinstance(path, str) and isinstance(code, str) for path, code in files.items())
        assert all(isinstance(path, str) for path in folders)
        for path in [*files, *folders]:
            assert all(part and part not in (".", "..") for part in path.split("/"))
        assert all(path.endswith(".py") for path in files)
        self.files = dict(files)
        self.folders = set(folders) | {LEVELS_FOLDER}
        for path in [*self.files, *folders]:
            while parent(path):
                path = parent(path)
                self.folders.add(path)
        for path, starter in zip(self.level_paths, self.starters):
            self.files.setdefault(path, starter)
