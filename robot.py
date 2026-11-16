"""Правила поля и выполнение программы игрока обычным Python."""

import ast
from dataclasses import dataclass, replace
import sys
import traceback


# Направления идут по часовой стрелке. Координата y растёт вниз.
DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
PLAYER_FILE = "program.py"


@dataclass
class State:
    position: tuple
    direction: int
    item: tuple | None
    carrying: bool = False


@dataclass
class Frame:
    map_index: int
    state: State
    line: int | None


@dataclass
class Result:
    frames: list
    success: bool
    message: str
    line: int | None = None


class RobotError(Exception):
    pass


class Robot:
    def __init__(self, board):
        self.board = board
        self.goal = None
        self.state = State((0, 0), 0, None)
        for y, row in enumerate(board):
            for x, cell in enumerate(row):
                if cell in ">v<^":
                    self.state.position = (x, y)
                    self.state.direction = ">v<^".index(cell)
                elif cell == "G":
                    self.goal = (x, y)
                elif cell in "CK":
                    self.state.item = (x, y)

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

    def pick_up(self):
        if self.state.item != self.state.position:
            raise RobotError("Под роботом нет предмета.")
        self.state.item = None
        self.state.carrying = True

    def drop(self):
        if not self.state.carrying:
            raise RobotError("Робот ничего не несёт.")
        self.state.item = self.state.position
        self.state.carrying = False

    def at_goal(self):
        return self.state.position == self.goal

    def completed(self, task):
        if task == "deliver":
            return self.state.item == self.goal
        if task == "key":
            return self.state.carrying
        return self.at_goal()


def record_action(action, robot, frames, map_index):
    """Обёртка сохраняет положение робота и строку вызова после команды."""
    def command():
        if len(frames) >= 400:
            raise RobotError("Слишком много команд робота. Проверь условие остановки.")
        action()
        line = sys._getframe(1).f_lineno
        frames.append(Frame(map_index, replace(robot.state), line))

    return command


def evaluate(source, level):
    """Компилирует программу и собирает кадры для пошагового показа."""
    frames = []
    if len(source) > 16000:
        return Result(frames, False, "Программа слишком длинная.")

    try:
        tree = ast.parse(source, filename=PLAYER_FILE)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom, ast.Attribute)):
                return Result(frames, False, "Используй команды игры и range().", node.lineno)
            if isinstance(node, ast.Name) and node.id.startswith("__"):
                return Result(frames, False, "Имена с двумя подчёркиваниями недоступны.", node.lineno)
        program = compile(tree, PLAYER_FILE, "exec")
    except SyntaxError as error:
        return Result(frames, False, f"Ошибка синтаксиса · {error.msg}", error.lineno)
    except (ValueError, RecursionError):
        return Result(frames, False, "Python не смог скомпилировать программу.")

    ticks = 0

    def count_lines(frame, event, arg):
        nonlocal ticks
        if frame.f_code.co_filename != PLAYER_FILE:
            return None
        if event == "line":
            ticks += 1
            if ticks > 20000:
                raise RobotError("Программа выполняется слишком долго. Проверь циклы.")
        return count_lines

    for index, board in enumerate(level["maps"]):
        robot = Robot(board)
        if index:
            frames.append(Frame(index, replace(robot.state), None))

        commands = {
            "__builtins__": {"range": range},
            "can_move": robot.can_move,
            "at_goal": robot.at_goal,
        }
        for action in (robot.move, robot.turn_left, robot.turn_right, robot.pick_up, robot.drop):
            commands[action.__name__] = record_action(action, robot, frames, index)

        previous_trace = sys.gettrace()
        try:
            sys.settrace(count_lines)
            exec(program, commands)
        except Exception as error:
            line = None
            for entry in traceback.extract_tb(error.__traceback__):
                if entry.filename == PLAYER_FILE:
                    line = entry.lineno
            message = f"Имя «{error.name}» не определено." if isinstance(error, NameError) else str(error)
            return Result(frames, False, message[:180], line)
        finally:
            sys.settrace(previous_trace)

        if not robot.completed(level["task"]):
            if index:
                return Result(frames, False, "Цель на втором поле не достигнута.")
            return Result(frames, False, "Цель ещё не достигнута.")

    return Result(frames, True, "Уровень пройден!")


def run_in_process(connection, source, level):
    """Отдельный процесс позволяет прервать зависшую программу."""
    with connection:
        connection.send(evaluate(source, level))
