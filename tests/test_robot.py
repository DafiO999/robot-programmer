"""Правила поля: движение, повороты, груз и проверка цели."""

import unittest

from robot import Robot, RobotError, evaluate


CORRIDOR = ("#######", "#>.C.G#", "#######")
LEVEL = {"maps": [CORRIDOR], "task": "deliver", "requires": "посылка"}


def run(code, level=LEVEL, files=None):
    files = dict(files or {}, **{"main.py": code})
    return evaluate(files, "main.py", level)


class RobotRules(unittest.TestCase):
    def test_start_position_and_items(self):
        robot = Robot(CORRIDOR)
        self.assertEqual(robot.state.position, (1, 1))
        self.assertEqual(robot.state.direction, 0)
        self.assertEqual(robot.goal, (5, 1))
        self.assertEqual(robot.state.items, {(3, 1): "посылка"})

    def test_move_and_wall(self):
        robot = Robot(CORRIDOR)
        robot.turn_left()
        self.assertFalse(robot.can_move())
        with self.assertRaisesRegex(RobotError, "стена"):
            robot.move()
        robot.turn_right()
        robot.move()
        self.assertEqual(robot.state.position, (2, 1))

    def test_turns_wrap_around(self):
        robot = Robot(CORRIDOR)
        for _ in range(4):
            robot.turn_right()
        self.assertEqual(robot.state.direction, 0)
        robot.turn_left()
        self.assertEqual(robot.state.direction, 3)

    def test_cargo_errors(self):
        robot = Robot(CORRIDOR)
        with self.assertRaisesRegex(RobotError, "нет предмета"):
            robot.pick_up()
        with self.assertRaisesRegex(RobotError, "ничего не несёт"):
            robot.drop()
        robot.move()
        robot.move()
        self.assertEqual(robot.get_item_type(), "посылка")
        robot.pick_up()
        self.assertEqual(robot.state.carrying, "посылка")
        self.assertIsNone(robot.get_item_type())

    def test_delivery_completes_level(self):
        robot = Robot(CORRIDOR)
        for command in ("move", "move", "pick_up", "move", "move", "drop"):
            getattr(robot, command)()
        self.assertTrue(robot.completed(LEVEL))


class Evaluation(unittest.TestCase):
    def test_success_and_frames(self):
        result = run("move()\nmove()\npick_up()\nmove()\nmove()\ndrop()\n")
        self.assertTrue(result.success)
        self.assertEqual(len(result.frames), 6)
        self.assertEqual([frame.line for frame in result.frames], [1, 2, 3, 4, 5, 6])

    def test_goal_not_reached(self):
        result = run("move()\n")
        self.assertFalse(result.success)
        self.assertEqual(result.message, "Цель ещё не достигнута.")

    def test_syntax_error_reports_line(self):
        result = run("move()\nfor _ in range(2)\n    move()\n")
        self.assertFalse(result.success)
        self.assertEqual(result.line, 2)
        self.assertIn("Ошибка синтаксиса", result.message)

    def test_unknown_name(self):
        result = run("mvoe()\n")
        self.assertEqual(result.message, "Имя «mvoe» не определено.")
        self.assertEqual(result.line, 1)

    def test_wall_error_line(self):
        result = run("turn_left()\nmove()\n")
        self.assertEqual(result.line, 2)
        self.assertIn("стена", result.message)

    def test_endless_loop_is_stopped(self):
        result = run("while True:\n    pass\n")
        self.assertFalse(result.success)
        self.assertIn("слишком долго", result.message)

    def test_too_many_commands(self):
        result = run("while True:\n    turn_left()\n")
        self.assertIn("Слишком много команд", result.message)

    def test_dangerous_names_are_closed(self):
        for code in ("__import__('os')\n", "open('x')\n", "move.__class__\n"):
            result = run(code)
            self.assertFalse(result.success, code)

    def test_import_from_project_file(self):
        helpers = {"помощники.py": "def walk(n):\n    for _ in range(n):\n        move()\n"}
        result = run("from помощники import walk\nwalk(2)\npick_up()\nwalk(2)\ndrop()\n", files=helpers)
        self.assertTrue(result.success)

    def test_error_inside_imported_file(self):
        helpers = {"шаги.py": "def back():\n    turn_left()\n    turn_left()\n    move()\n"}
        result = run("import шаги\nшаги.back()\n", files=helpers)
        self.assertEqual((result.file, result.line), ("шаги.py", 4))

    def test_missing_import(self):
        result = run("from нет import walk\n")
        self.assertIn("нет файла нет.py", result.message)


if __name__ == "__main__":
    unittest.main()
