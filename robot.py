"""Правила поля и выполнение файлов проекта игрока обычным Python."""

import ast
from copy import deepcopy
from dataclasses import dataclass
from types import SimpleNamespace
import sys
import traceback


# Направления идут по часовой стрелке. Координата y растёт вниз.
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
ITEMS = {"C": "посылка", "B": "батарея", "X": "лом", "K": "ключ"}


@dataclass
class State:
    position: tuple
    direction: int
    items: dict
    carrying: str | None = None


@dataclass
class Frame:
    map_index: int
    state: State
    line: int | None
    file: str | None = None


@dataclass
class Result:
    frames: list
    success: bool
    message: str
    line: int | None = None
    file: str | None = None


class RobotError(Exception):
    pass


class PlayerError(Exception):
    """Ошибка в файле игрока, у которой известны файл и строка."""

    def __init__(self, message, file=None, line=None):
        super().__init__(message)
        self.file = file
        self.line = line


class Robot:
    def __init__(self, board):
        self.board = board
        self.goal = None
        self.state = State((0, 0), 0, {})
        for y, row in enumerate(board):
            for x, cell in enumerate(row):
                if cell in ">v<^":
                    self.state.position = (x, y)
                    self.state.direction = ">v<^".index(cell)
                elif cell == "G":
                    self.goal = (x, y)
                elif cell in ITEMS:
                    self.state.items[x, y] = ITEMS[cell]

    def ahead(self):
        x, y = self.state.position
        dx, dy = DIRECTIONS[self.state.direction]
        return x + dx, y + dy

    def can_move(self):
        x, y = self.ahead()
        return 0 <= y < len(self.board) and 0 <= x < len(self.board[y]) and self.board[y][x] != "#"

    def move(self):
        if not self.can_move():
            raise RobotError("Впереди стена. Проверь маршрут.")
        self.state.position = self.ahead()

    def turn_left(self):
        self.state.direction = (self.state.direction - 1) % 4

    def turn_right(self):
        self.state.direction = (self.state.direction + 1) % 4

    def get_item_type(self):
        return self.state.items.get(self.state.position)

    def pick_up(self):
        if self.state.carrying:
            raise RobotError("Робот уже несёт груз. Сначала вызови drop().")
        if self.state.position not in self.state.items:
            raise RobotError("Под роботом нет предмета.")
        self.state.carrying = self.state.items.pop(self.state.position)

    def drop(self):
        if not self.state.carrying:
            raise RobotError("Робот ничего не несёт.")
        if self.state.position in self.state.items:
            raise RobotError("На этой клетке уже лежит предмет.")
        self.state.items[self.state.position] = self.state.carrying
        self.state.carrying = None

    def at_goal(self):
        return self.state.position == self.goal

    def completed(self, level):
        task = level["task"]
        if task == "deliver":
            return self.state.items.get(self.goal) == level.get("requires", "посылка")
        if task == "key":
            return self.state.carrying == "ключ"
        return self.at_goal()


def record_action(action, robot, frames, map_index):
    """Обёртка сохраняет копию состояния робота, файл и строку вызова после команды."""
    def command():
        if len(frames) >= 800:
            raise RobotError("Слишком много команд робота. Проверь условие остановки.")
        action()
        caller = sys._getframe(1)
        frames.append(Frame(map_index, deepcopy(robot.state), caller.f_lineno, caller.f_code.co_filename))

    return command


def compile_file(files, path):
    """Проверяет файл игрока и компилирует его. Имя файла попадает в трассировку."""
    source = files[path]
    if len(source) > 16000:
        raise PlayerError("Файл слишком длинный.", path)
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as error:
        raise PlayerError(f"Ошибка синтаксиса · {error.msg}", path, error.lineno) from None
    except (ValueError, RecursionError):
        raise PlayerError("Python не смог разобрать файл.", path) from None
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            raise PlayerError("Пиши путь от корня проекта: from папка.файл import имя.", path, node.lineno)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imported.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Name):
            names = [node.id]
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [part for alias in node.names for part in (alias.name, alias.asname or "")]
            names.append(getattr(node, "module", None) or "")
        elif isinstance(node, ast.Attribute):
            root = node.value
            while isinstance(root, ast.Attribute):
                root = root.value
            if not isinstance(root, ast.Name) or root.id not in imported:
                raise PlayerError("Через точку можно обращаться только к импортированным файлам.",
                                  path, node.lineno)
            if node.attr.startswith("_"):
                raise PlayerError("Имена с подчёркиванием в начале закрыты для других файлов.",
                                  path, node.lineno)
        if any(name.startswith("__") or "._" in name for name in names):
            raise PlayerError("Имена с двумя подчёркиваниями недоступны.", path, node.lineno)
    return compile(tree, path, "exec")


class Importer:
    """import для файлов проекта: moves.py — это moves, папка/moves.py — это папка.moves."""

    def __init__(self, files, commands):
        self.files = files
        self.commands = commands
        self.modules = {}
        self.loading = set()

    def run(self, path, name):
        namespace = dict(self.commands, __builtins__={"range": range, "__import__": self.__call__},
                         __name__=name)
        exec(compile_file(self.files, path), namespace)
        return namespace

    def is_folder(self, name):
        prefix = name.replace(".", "/") + "/"
        return any(path.startswith(prefix) for path in self.files)

    def load(self, name):
        if name in self.modules:
            return self.modules[name]
        path = name.replace(".", "/") + ".py"
        if path in self.files:
            if name in self.loading:
                raise PlayerError(f"Файлы импортируют друг друга по кругу: {path}.")
            self.loading.add(name)
            namespace = self.run(path, name)
            self.loading.discard(name)
            module = SimpleNamespace(**{key: value for key, value in namespace.items()
                                        if not key.startswith("_")})
        elif self.is_folder(name):
            module = SimpleNamespace()
        else:
            raise PlayerError(f"В проекте нет файла {path}.")
        self.modules[name] = module
        if "." in name:
            parent, child = name.rsplit(".", 1)
            setattr(self.load(parent), child, module)
        return module

    def __call__(self, name, globals=None, locals=None, fromlist=(), level=0):
        module = self.load(name)
        for item in fromlist or ():
            if item != "*" and not hasattr(module, item):
                if self.is_folder(name):
                    self.load(f"{name}.{item}")
                else:
                    raise PlayerError(f"В файле {name.replace('.', '/')}.py нет имени «{item}».")
        return module if fromlist else self.load(name.split(".")[0])


def evaluate(files, entry, level):
    """Запускает файл уровня на каждом поле и собирает кадры для пошагового показа."""
    frames = []
    ticks = 0

    def count_lines(frame, event, arg):
        nonlocal ticks
        if frame.f_code.co_filename not in files:
            return None
        if event == "line":
            ticks += 1
            if ticks > 20000:
                raise RobotError("Программа выполняется слишком долго. Проверь циклы.")
        return count_lines

    for index, board in enumerate(level["maps"]):
        robot = Robot(board)
        if index:
            frames.append(Frame(index, deepcopy(robot.state), None))
        commands = {"can_move": robot.can_move, "at_goal": robot.at_goal,
                    "get_item_type": robot.get_item_type}
        for action in (robot.move, robot.turn_left, robot.turn_right, robot.pick_up, robot.drop):
            commands[action.__name__] = record_action(action, robot, frames, index)
        previous_trace = sys.gettrace()
        try:
            sys.settrace(count_lines)
            Importer(files, commands).run(entry, "__main__")
        except Exception as error:
            file = line = None
            for entry_frame in traceback.extract_tb(error.__traceback__):
                if entry_frame.filename in files:
                    file, line = entry_frame.filename, entry_frame.lineno
            if isinstance(error, PlayerError) and error.file:
                file, line = error.file, error.line
            message = f"Имя «{error.name}» не определено." if isinstance(error, NameError) else str(error)
            return Result(frames, False, message[:180], line, file)
        finally:
            sys.settrace(previous_trace)
        if not robot.completed(level):
            if index:
                return Result(frames, False, "Цель на втором поле не достигнута.")
            return Result(frames, False, "Цель ещё не достигнута.")
    return Result(frames, True, "Уровень пройден!")


def run_in_process(connection, files, entry, level):
    """Отдельный процесс позволяет прервать зависшую программу."""
    with connection:
        connection.send(evaluate(files, entry, level))
