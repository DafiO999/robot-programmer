"""База данных игроков, прогресса и запусков."""

import json
import tempfile
import unittest
from pathlib import Path

from levels import LEVELS
from project import Project
from storage import Storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.storage = Storage(":memory:")

    def tearDown(self):
        self.storage.close()

    def test_player_names(self):
        self.assertEqual(self.storage.check_name("   "), "Введи имя игрока.")
        self.assertIn("длиннее", self.storage.check_name("а" * 25))
        self.assertIn("допустимы", self.storage.check_name("Аня!"))
        self.storage.add_player("Аня")
        self.assertEqual(self.storage.check_name("аня"), "Игрок с таким именем уже есть.")
        self.assertIsNone(self.storage.check_name("Мария Л"))
        with self.assertRaises(ValueError):
            self.storage.add_player("")

    def test_save_and_load_project(self):
        player = self.storage.add_player("Аня")
        project = Project(LEVELS)
        project.create("инструменты", True)
        project.create("инструменты/шаги.py", False)
        tabs = [project.level_paths[2], "инструменты/шаги.py"]
        self.storage.save(player, 2, project.to_dict(), tabs, tabs[1])
        data = self.storage.load(player)
        self.assertEqual(data["level"], 2)
        self.assertEqual(data["tabs"], tabs)
        self.assertEqual(data["active"], "инструменты/шаги.py")
        self.assertIn("инструменты", data["folders"])
        restored = Project(LEVELS)
        restored.load(data)
        self.assertEqual(restored.files, project.files)

    def test_runs_and_progress(self):
        player = self.storage.add_player("Аня")
        self.storage.record_run(player, 0, False, 2, "Цель ещё не достигнута.")
        self.storage.record_run(player, 0, True, 5, "Уровень пройден!")
        self.storage.record_run(player, 0, True, 3, "Уровень пройден!")
        self.storage.record_hints(player, 0, 2)
        self.storage.record_hints(player, 0, 1)
        self.assertEqual(self.storage.level_stats(player, 0), (3, 2, 3))
        self.assertEqual(self.storage.load(player)["solved"], [0])
        attempts, hints, steps, solved = self.storage.player_levels(player)[0]
        self.assertEqual((attempts, hints, steps), (3, 2, 3))
        self.assertIsNotNone(solved)

    def test_results_search_and_sort(self):
        anna, boris = self.storage.add_player("Аня"), self.storage.add_player("Борис")
        self.storage.record_run(boris, 0, True, 3, "Уровень пройден!")
        self.storage.record_run(boris, 1, True, 9, "Уровень пройден!")
        self.storage.record_run(anna, 0, True, 3, "Уровень пройден!")
        names = [row[1] for row in self.storage.results(order="solved")]
        self.assertEqual(names, ["Борис", "Аня"])
        names = [row[1] for row in self.storage.results(order="name", descending=False)]
        self.assertEqual(names, ["Аня", "Борис"])
        self.assertEqual([row[1] for row in self.storage.results("бор")], ["Борис"])
        self.assertEqual(self.storage.results("%"), [])

    def test_delete_player_cascades(self):
        player = self.storage.add_player("Аня")
        self.storage.record_run(player, 0, True, 3, "Уровень пройден!")
        self.storage.delete_player(player)
        for table in ("players", "progress", "runs", "files", "tabs"):
            count = self.storage.db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            self.assertEqual(count, 0, table)

    def test_import_old_save(self):
        project = Project(LEVELS)
        data = {"level": 4, "solved": [0, 1, 2], **project.to_dict(), "tabs": [project.level_paths[4]],
                "active": project.level_paths[4]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "progress.json")
            path.write_text(json.dumps(data, ensure_ascii=False))
            player = self.storage.import_old_save(path)
            self.assertIsNone(self.storage.import_old_save(path))
        loaded = self.storage.load(player)
        self.assertEqual((loaded["level"], sorted(loaded["solved"])), (4, [0, 1, 2]))


if __name__ == "__main__":
    unittest.main()
