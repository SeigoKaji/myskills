import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(prefix="workflow storage ")
        self.addCleanup(root.cleanup)
        self.home = Path(root.name).resolve() / "設定"
        self.skill = self.home / ".agents/skills/cross-model-workflow"
        self.rules = self.home / ".codex/AGENTS.md"
        self.note = self.skill / "references/profiles.md"
        self.main = self.skill / "SKILL.md"
        self.layout = SimpleNamespace(home=self.home, skill_dirs={self.skill},
                                      targets={self.main, self.note, self.rules})

    def change(self, path, data):
        return storage.Change(path, storage.read_file(path), data)

    def install(self):
        return storage.apply(self.layout, [
            self.change(self.main, b"skill"), self.change(self.note, b"reference"),
            self.change(self.rules, b"rules"),
        ], "install")

    def test_backup_restore_and_undo_restore(self):
        self.assertEqual(storage.backups(self.layout), [])
        self.assertFalse(self.home.exists())
        self.rules.parent.mkdir(parents=True)
        self.rules.write_bytes(b"personal\r\n")
        self.assertEqual(self.change(self.note, None).action, "UNCHANGED")
        first = self.install()
        self.assertIsNone(self.install())
        self.assertEqual(storage.backups(self.layout), [first])
        local_time, action = storage.backup_info(self.layout, first)
        self.assertRegex(local_time, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertEqual(action, "install")
        if os.name != "nt":
            directory = storage._backup_dir(self.layout)
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((directory / (first + ".json")).stat().st_mode), 0o600)
        plan = storage.restore_plan(self.layout, first)
        self.assertEqual([c.action for c in plan], ["DELETE", "DELETE", "UPDATE"])
        second = storage.apply(self.layout, plan, "restore")
        self.assertEqual(storage.backups(self.layout), [second, first])
        self.assertEqual(storage.backup_info(self.layout, second)[1], "restore")
        self.assertFalse(self.skill.exists())
        self.assertEqual(self.rules.read_bytes(), b"personal\r\n")
        storage.apply(self.layout, storage.restore_plan(self.layout, second), "restore")
        self.assertIsNone(self.install())

    def test_reject_post_install_edit_but_leave_unrelated_files_alone(self):
        backup = self.install()
        self.rules.write_bytes(b"later edits")
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, backup)
        self.assertEqual(self.main.read_bytes(), b"skill")
        private = self.note.with_name("other.md")
        private.write_bytes(b"other")
        deletion = [self.change(p, None) for p in (self.main, self.note)]
        saved = storage.apply(self.layout, deletion, "uninstall")
        self.assertEqual(private.read_bytes(), b"other")
        self.rules.write_bytes(b"changed again")
        storage.apply(self.layout, storage.restore_plan(self.layout, saved), "restore")
        self.assertEqual(self.rules.read_bytes(), b"changed again")
        self.assertEqual(self.main.read_bytes(), b"skill")

    def test_check_plans_before_writes(self):
        first = self.change(self.main, b"new")
        stale = self.change(self.rules, None)
        self.rules.parent.mkdir(parents=True)
        self.rules.write_bytes(b"newer")
        for change in (stale, first, self.change(self.home / "elsewhere", b"wrong")):
            with self.assertRaises(ValueError):
                storage.apply(self.layout, [first, change], "install")
        self.assertFalse(self.main.exists())
        self.assertEqual(storage.backups(self.layout), [])
        self.assertEqual(self.rules.read_bytes(), b"newer")

    def test_backup_failure_leaves_all_targets_intact(self):
        previous = self.install()
        with mock.patch.object(os, "fsync", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                storage.apply(self.layout, [self.change(p, None) for p in self.layout.targets],
                              "uninstall")
        self.assertIsNone(self.install())
        self.assertEqual(storage.backups(self.layout), [previous])

    def test_reject_invalid_id_changed_layout_and_modified_backup(self):
        key = self.install()
        for value in ("../" + key, key + ".json", "", "20000101T000000000000Z-00000000"):
            with self.assertRaises(ValueError):
                storage.restore_plan(self.layout, value)
        self.layout.targets.remove(self.rules)
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, key)
        self.layout.targets.add(self.rules)
        path = storage._backup_dir(self.layout) / (key + ".json")
        backup = json.loads(path.read_bytes())
        backup["files"].pop(str(self.note))
        path.write_text(json.dumps(backup), encoding="ascii")
        with self.assertRaises(ValueError):
            storage.backup_info(self.layout, key)
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, key)
        del backup["sha256"]
        backup["files"][str(self.home / "other")] = backup["files"].pop(str(self.main))
        backup["sha256"] = storage._checksum(backup)
        path.write_text(json.dumps(backup), encoding="ascii")
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, key)
        self.assertEqual(self.main.read_bytes(), b"skill")

    def test_linked_backup_directory_is_rejected_before_read_or_write(self):
        key = self.install()
        original = Path.lstat

        def linked(path):
            if path == storage._backup_dir(self.layout).parent:
                return SimpleNamespace(st_mode=stat.S_IFLNK)
            return original(path)

        with mock.patch.object(Path, "lstat", linked):
            with self.assertRaises(ValueError):
                storage.backups(self.layout)
            with self.assertRaises(ValueError):
                storage.restore_plan(self.layout, key)
            with self.assertRaises(ValueError):
                storage.apply(self.layout, [self.change(self.main, None)], "uninstall")
        self.assertEqual(self.main.read_bytes(), b"skill")

    def test_failure_reverts_completed_changes_without_losing_external_edit(self):
        self.install()
        changes = [self.change(p, None) for p in (self.main, self.note, self.rules)]
        original = storage.apply_change

        def interrupted(change):
            if change.path == self.rules:
                self.main.write_bytes(b"edited while running")
                raise OSError("disk failure")
            original(change)

        with mock.patch.object(storage, "apply_change", interrupted):
            with self.assertRaisesRegex(RuntimeError, "disk failure"):
                storage.apply(self.layout, changes, "uninstall")
        self.assertEqual(self.rules.read_bytes(), b"rules")
        self.assertEqual(self.note.read_bytes(), b"reference")
        self.assertEqual(self.main.read_bytes(), b"edited while running")
        self.assertEqual(len(storage.backups(self.layout)), 2)


if __name__ == "__main__":
    unittest.main()
