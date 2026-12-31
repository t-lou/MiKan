import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from mikan import rules, store

TASK = {"step": "a", "title": "t", "text": "d", "level": "low", "deadline": "2027-01-04"}


class RulesTests(unittest.TestCase):
    def test_only_canonical_dates(self):
        self.assertEqual(rules.parse_date("2027-01-04"), date(2027, 1, 4))
        for bad in ("20270104", "2027-1-4", "2027-02-30", "", None):
            self.assertIsNone(rules.parse_date(bad))

    def test_working_days_skip_the_weekend(self):
        friday, monday = date(2027, 1, 1), date(2027, 1, 4)
        self.assertEqual(rules.working_days_until(friday, monday), 1)
        self.assertEqual(rules.working_days_until(monday, friday), -1)
        self.assertEqual(rules.upcoming_working_days(friday, 4), ["2027-01-01", "2027-01-04"])

    def test_border_follows_urgency(self):
        monday = date(2027, 1, 4)
        for deadline, border in (
            ("2027-01-01", rules.URGENT_BORDER),
            ("2027-01-05", rules.URGENT_BORDER),
            ("2027-01-07", rules.SOON_BORDER),
            ("2027-01-08", rules.SCHEDULED_BORDER),
        ):
            self.assertEqual(rules.card_colors({**TASK, "deadline": deadline}, monday)[1], border, deadline)


class StoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        store.create_project(self.folder, "p", ["a", "b", "a", "hidden", " "])
        self.path = self.folder / "p.prj"

    def test_create_and_reject(self):
        self.assertEqual(store.list_projects(self.folder), ["p"])
        self.assertEqual(store.Project(self.path).steps, ["a", "b"])
        for name, steps in (("p", ["a"]), ("../x", ["a"]), (".x", ["a"]), ("q", []), ("q", ["hidden"])):
            with self.assertRaises(ValueError):
                store.create_project(self.folder, name, steps)

    def test_changes_are_dirty_until_saved(self):
        project = store.Project(self.path)
        self.assertFalse(project.is_dirty())
        project.put_task(None, dict(TASK))
        project.put_task(None, {**TASK, "step": "hidden"})
        self.assertTrue(project.is_dirty())
        project.save()
        self.assertEqual(list(store.Project(self.path).data["tasks"]), [0, 1])

    def test_formatting_alone_is_not_a_change(self):
        self.path.write_text(json.dumps(json.loads(self.path.read_text())))
        self.assertFalse(store.Project(self.path).is_dirty())

    def test_invalid_data_is_refused_and_old_data_kept(self):
        project = store.Project(self.path)
        before = project.to_json()
        for text in ("{", "[]", '{"name": "p", "steps": ["a"], "tasks": {"x": {}}}'):
            with self.assertRaises(ValueError):
                project.replace(text)
        with self.assertRaises(ValueError):
            project.put_task(None, {**TASK, "step": "nowhere"})
        self.assertEqual(project.to_json(), before)

    def test_backup_stays_after_delete(self):
        project = store.Project(self.path)
        backup = project.backup()
        project.delete()
        self.assertTrue(backup.exists())
        self.assertEqual(store.list_projects(self.folder), [])


if __name__ == "__main__":
    unittest.main()
