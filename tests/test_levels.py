"""Карты уровней и эталонные решения всех 15 уровней."""

from collections import deque
import unittest

from levels import BOOK_PAGES, LEVELS, SYNTAX
from robot import ITEMS, evaluate

RIGHT_HAND = """
while not at_goal():
    turn_right()
    if can_move():
        move()
    else:
        turn_left()
        while not can_move():
            turn_left()
        move()
"""

SOLUTIONS = [
    "move()\nmove()\nmove()\n",
    "move()\nmove()\nturn_right()\nmove()\nmove()\nturn_left()\nmove()\nmove()\nmove()\n",
    "move()\nmove()\nturn_right()\nfor _ in range(3):\n    move()\nturn_left()\nmove()\nmove()\n"
    "turn_left()\nfor _ in range(3):\n    move()\n",
    "for _ in range(6):\n    move()\n",
    "for _ in range(3):\n    move()\n    move()\n    turn_right()\n    move()\n    turn_left()\n",
    "move()\nmove()\npick_up()\nmove()\nmove()\nmove()\ndrop()\n",
    "move()\nmove()\nturn_right()\nmove()\nturn_left()\nmove()\npick_up()\nmove()\nmove()\n"
    "turn_right()\nmove()\nmove()\nturn_right()\nmove()\nmove()\nmove()\ndrop()\n",
    "if can_move():\n    move()\nelse:\n    turn_right()\n    move()\nmove()\nmove()\n",
    'for _ in range(6):\n    if get_item_type() == "батарея":\n        pick_up()\n    move()\ndrop()\n',
    "while can_move():\n    move()\n",
    "def go(n):\n    for _ in range(n):\n        move()\n\ngo(4)\nturn_right()\ngo(2)\nturn_left()\ngo(2)\n"
    "turn_left()\ngo(2)\nturn_right()\ngo(2)\nturn_right()\ngo(4)\npick_up()\n",
    "def walk(n):\n    for _ in range(n):\n        move()\n\nwalk(2)\nturn_right()\nwalk(1)\nturn_left()\n"
    "walk(3)\nturn_right()\nwalk(1)\nturn_left()\nwalk(2)\n",
    "while not at_goal():\n    move()\n",
    RIGHT_HAND,
    RIGHT_HAND,
]


def reachable(board, start):
    seen, queue = {start}, deque([start])
    while queue:
        x, y = queue.popleft()
        for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            column, row = cell
            if cell not in seen and board[row][column] != "#":
                seen.add(cell)
                queue.append(cell)
    return seen


class LevelData(unittest.TestCase):
    def test_count_and_fields(self):
        self.assertEqual(len(LEVELS), 15)
        for level in LEVELS:
            self.assertEqual(len(level["hints"]), 3, level["name"])
            self.assertIn(level["task"], ("reach", "deliver", "key"))
            self.assertIn(level["syntax"], SYNTAX.values())

    def test_maps(self):
        for level in LEVELS:
            for board in level["maps"]:
                cells = {(x, y): cell for y, row in enumerate(board) for x, cell in enumerate(row)}
                width = len(board[0])
                self.assertTrue(all(len(row) == width for row in board), level["name"])
                self.assertTrue(all(cell == "#" for (x, y), cell in cells.items()
                                    if x in (0, width - 1) or y in (0, len(board) - 1)), level["name"])
                robots = [spot for spot, cell in cells.items() if cell in ">v<^"]
                self.assertEqual(len(robots), 1, level["name"])
                area = reachable(board, robots[0])
                wanted = {"reach": "G", "deliver": "G", "key": "K"}[level["task"]]
                self.assertTrue(any(cells[spot] == wanted for spot in area), level["name"])
                if level["task"] == "deliver":
                    item = next(key for key, name in ITEMS.items() if name == level["requires"])
                    self.assertTrue(any(cells[spot] == item for spot in area), level["name"])

    def test_book(self):
        self.assertEqual([title for title, _ in BOOK_PAGES], ["Команды робота", "Python"])


class Solutions(unittest.TestCase):
    def test_every_level_has_a_solution(self):
        self.assertEqual(len(SOLUTIONS), len(LEVELS))
        for index, (level, code) in enumerate(zip(LEVELS, SOLUTIONS)):
            with self.subTest(level=f"{index + 1}. {level['name']}"):
                result = evaluate({"main.py": code}, "main.py", level)
                self.assertTrue(result.success, result.message)

    def test_starters_do_not_solve_levels(self):
        for level in LEVELS:
            result = evaluate({"main.py": level["starter"]}, "main.py", level)
            self.assertFalse(result.success, level["name"])


if __name__ == "__main__":
    unittest.main()
