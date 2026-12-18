"""Файлы и папки проекта игрока."""

import unittest

from levels import LEVELS
from project import LEVELS_FOLDER, Project


class ProjectFiles(unittest.TestCase):
    def setUp(self):
        self.project = Project(LEVELS)

    def test_level_files(self):
        self.assertEqual(len(self.project.level_paths), len(LEVELS))
        self.assertEqual(self.project.level_paths[0], "уровни/01_первый_шаг.py")
        self.assertTrue(self.project.locked(LEVELS_FOLDER))
        self.assertEqual(self.project.level_of(self.project.level_paths[3]), 3)

    def test_name_checks(self):
        self.assertEqual(self.project.make_path("", "", False)[1], "Введи имя.")
        self.assertIn("слово Python", self.project.make_path("", "for", False)[1])
        self.assertIsNotNone(self.project.make_path("", "1шаг", False)[1])
        self.assertIsNotNone(self.project.make_path("", "помощники", False)[1])
        self.assertEqual(self.project.make_path("", "шаги.py", False), ("шаги.py", None))

    def test_create_rename_delete(self):
        self.project.create("инструменты", True)
        self.project.create("инструменты/шаги.py", False)
        moved = self.project.rename("инструменты", "утилиты")
        self.assertEqual(moved, {"инструменты/шаги.py": "утилиты/шаги.py"})
        self.assertIn("утилиты", self.project.folders)
        self.assertEqual(self.project.delete("утилиты"), ["утилиты/шаги.py"])
        self.assertNotIn("утилиты", self.project.folders)

    def test_load_restores_missing_level_files(self):
        data = {"files": {"мой.py": "move()\n"}, "folders": ["папка/вложенная"]}
        self.project.load(data)
        self.assertIn("папка", self.project.folders)
        for path in self.project.level_paths:
            self.assertIn(path, self.project.files)

    def test_load_rejects_bad_paths(self):
        with self.assertRaises(AssertionError):
            self.project.load({"files": {"../x.py": ""}, "folders": []})


if __name__ == "__main__":
    unittest.main()
