"""Check the state of each client without touching the user's home."""
import codecs
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import storage
import workflow as w


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="workflow status ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.layout = w.Layout(self.home, isolated=True)
        self.skill, (self.override, self.rules) = self.layout.clients["Codex"]
        self.record = self.skill / w.RECORD
        self.profile = self.skill / "references/profiles.md"

    def apply(self, action="install", replace=False):
        plan = w.plan(self.layout, action, replace)
        self.assertFalse(plan.errors, plan.errors)
        return storage.apply(self.layout, plan.changes, action)

    def test_existing_rules_are_not_an_installation(self):
        self.rules.parent.mkdir()
        self.rules.write_bytes(b"Mention cross-model-workflow when installed.\n")
        before = w.plan(self.layout)
        self.assertEqual(before.status["Codex"], "未インストール")
        self.assertEqual(next(c.action for c in before.changes if c.path == self.rules), "UPDATE")
        self.assertIsNone(self.apply("uninstall"))
        self.apply()
        self.profile.unlink()
        status = w.plan(self.layout).status
        self.assertIn("一部不足", status["Codex"])
        self.assertEqual(status["Claude Code"], "インストール済み " + w.VERSION)
        self.apply()
        self.assertIsNone(self.apply())

    def test_upgrade_checks_content_and_compares_versions_numerically(self):
        payload = w.sources()
        payload["references/profiles.md"] += b"\nupdated\n"
        with mock.patch.object(w, "VERSION", "1.2.0"):
            self.apply()
        with mock.patch.object(w, "VERSION", "1.10.0"), mock.patch.object(w, "sources", return_value=payload):
            status = w.plan(self.layout).status
            self.assertIn("更新あり 1.2.0", status["Codex"])
            self.apply()
            self.assertEqual(self.profile.read_bytes(), payload["references/profiles.md"])
        plan = w.plan(self.layout)
        self.assertIn("導入版の方が新しい", plan.status["Codex"])
        self.assertTrue(plan.errors)
        self.assertFalse(w.plan(self.layout, "uninstall").errors)
        self.apply(replace=True)
        self.assertIsNone(self.apply())

    def test_legacy_install_without_metadata_and_windows_line_endings(self):
        self.apply()
        self.record.unlink()
        for path in [self.skill / f for f in w.FILES] + [self.rules]:
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        plan = w.plan(self.layout)
        self.assertIn("版情報なし", plan.status["Codex"])
        self.assertEqual([c.path for c in plan.changes if c.action != "UNCHANGED"], [self.record])
        self.apply()
        self.assertIsNone(self.apply())

    def test_force_cannot_claim_a_personal_prompting_file_on_legacy_installs(self):
        legacy_skill = w.OWNER + b"\nOlder skill without prompting.md\n"
        self.profile.parent.mkdir(parents=True)
        (self.skill / "SKILL.md").write_bytes(legacy_skill)
        self.profile.write_bytes(w.sources()["references/profiles.md"])
        personal = self.profile.with_name("prompting.md")
        known = (w.digest(legacy_skill), *w.LEGACY["SKILL.md"])
        with mock.patch.dict(w.LEGACY, {"SKILL.md": known}):
            self.assertFalse(w.plan(self.layout).errors)
            personal.write_bytes(b"personal notes")
            for action in ("install", "uninstall"):
                with self.subTest(action=action):
                    plan = w.plan(self.layout, action, replace_modified=True)
                    self.assertEqual(plan.status["Codex"], "競合")
                    self.assertTrue(any(str(personal) in error for error in plan.errors))
                    self.assertNotIn(personal, [c.path for c in plan.changes])

    def test_move_to_override_and_remove_both_blocks_without_deleting_neighbors(self):
        self.apply()
        original = self.rules.read_bytes()
        prefix = codecs.BOM_UTF8 + b"Personal instructions\r\n\r\n"
        self.override.write_bytes(prefix)
        self.apply()
        self.assertNotIn(w.BEGIN, self.rules.read_bytes())
        self.assertIn(w.BEGIN + b"\r\n", self.override.read_bytes())
        self.rules.write_bytes(b"keep\n" + original + b"suffix")
        extra = self.skill / "references/personal.md"
        extra.write_bytes(b"unmanaged")
        self.apply("uninstall")
        self.assertEqual(self.override.read_bytes(), prefix)
        self.assertEqual(self.rules.read_bytes(), b"keep\nsuffix")
        self.assertEqual(extra.read_bytes(), b"unmanaged")
        self.assertFalse(self.record.exists())
        self.assertIsNone(self.apply("uninstall"))

    def test_uninstall_removes_only_the_matching_added_separator(self):
        self.rules.parent.mkdir()
        for original in (b"keep", b"keep\n", b"keep\r\n", b"keep\r\n\r\n", b"keep\n \n",
                         codecs.BOM_UTF8 + b"keep\r\nlast", b""):
            with self.subTest(original=original):
                self.rules.write_bytes(original)
                self.apply()
                self.assertIsNone(self.apply())
                self.apply("uninstall")
                self.assertEqual(self.rules.read_bytes(), original)

    def test_edited_or_untracked_prefix_does_not_lose_whitespace(self):
        self.rules.parent.mkdir()
        for before, after, legacy in ((b"new\n", b"", False), (b"", b"\n", False), (b"", b"", True)):
            with self.subTest(before=before, after=after, legacy=legacy):
                self.rules.write_bytes(b"keep\n")
                self.apply()
                self.rules.write_bytes(before + self.rules.read_bytes() + after)
                if legacy:
                    self.record.unlink()
                self.apply("uninstall")
                self.assertEqual(self.rules.read_bytes(), before + b"keep\n\n" + after)

    def test_manual_edits_in_rules_and_reference_require_opt_in(self):
        self.apply()
        _, (gemini,) = self.layout.clients["Antigravity"]
        gemini.write_bytes(b"personal\n" + w.BEGIN + b"\ncustom\n" + w.END)
        self.profile.write_bytes(b"changed")
        self.rules.write_bytes(b"keep\n" + w.BEGIN + b"\ncustom\n" + w.END)
        for action in ("install", "uninstall"):
            plan = w.plan(self.layout, action)
            self.assertIn("手動変更", plan.status["Codex"])
            self.assertIn("手動変更", plan.status["Antigravity"])
            for path in (self.profile, self.rules, gemini):
                self.assertTrue(any(str(path) in error for error in plan.errors))
        self.apply("uninstall", replace=True)
        self.assertEqual(self.rules.read_bytes(), b"keep\n")
        self.assertEqual(gemini.read_bytes(), b"personal\n")

    def test_force_cannot_claim_another_skill_or_unknown_record_targets(self):
        self.apply()
        record = json.loads(self.record.read_bytes())
        record["sha256"]["../unmanaged"] = "a" * 64
        self.record.write_text(json.dumps(record), encoding="utf-8")
        for action in ("install", "uninstall"):
            self.assertTrue(w.plan(self.layout, action, True).errors)
        self.record.unlink()
        (self.skill / "SKILL.md").write_bytes(b"another skill")
        self.assertEqual(w.plan(self.layout, "uninstall", True).status["Codex"], "競合")

    def test_antigravity_update_uninstall_and_restore_preserve_personal_rules(self):
        skill, (rules,) = self.layout.clients["Antigravity"]
        personal = codecs.BOM_UTF8 + "自分の指示\r\n末尾に改行なし".encode()
        rules.parent.mkdir()
        rules.write_bytes(personal)
        previous = w.sources()
        previous["short.md"] = b"old rules\n"
        with mock.patch.object(w, "sources", return_value=previous):
            self.apply()
        self.assertIn("更新あり", w.plan(self.layout).status["Antigravity"])
        self.apply()
        installed = rules.read_bytes()
        self.assertTrue(installed.startswith(personal + b"\r\n\r\n" + w.BEGIN))
        self.assertNotIn(b"old rules", installed)
        self.assertIsNone(self.apply())
        backup = self.apply("uninstall")
        self.assertFalse(skill.exists())
        self.assertEqual(rules.read_bytes(), personal)
        self.assertIsNone(self.apply("uninstall"))
        storage.apply(self.layout, storage.restore_plan(self.layout, backup), "restore")
        self.assertEqual(rules.read_bytes(), installed)
        self.assertIsNone(self.apply())

    def test_two_client_backup_still_restores_only_the_original_targets(self):
        skill, (rules,) = self.layout.clients.pop("Antigravity")
        with mock.patch.object(w, "VERSION", "1.0.1"):
            old_backup = self.apply()
        self.layout = w.Layout(self.home, isolated=True)
        self.assertEqual(w.plan(self.layout).status["Antigravity"], "未インストール")
        upgrade = self.apply()
        self.assertTrue(skill.is_dir())
        storage.apply(self.layout, storage.restore_plan(self.layout, upgrade), "restore")
        self.assertFalse(skill.exists() or rules.exists())
        self.assertEqual(json.loads(self.record.read_bytes())["version"], "1.0.1")
        rules.parent.mkdir(exist_ok=True)
        rules.write_bytes(b"personal")
        storage.apply(self.layout, storage.restore_plan(self.layout, old_backup), "restore")
        self.assertFalse(self.skill.exists())
        self.assertEqual(rules.read_bytes(), b"personal")

    def test_shared_directory_and_isolated_layout(self):
        env = {"CLAUDE_CONFIG_DIR": str(self.home / ".agents"), "CODEX_HOME": str(self.home / "custom")}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(w.Layout(self.home, True).targets, self.layout.targets)
            self.layout = w.Layout(self.home, False)
            gemini_skill, _ = self.layout.clients["Antigravity"]
            self.assertEqual(self.layout.skill_dirs, {self.skill, gemini_skill})
            custom = self.home / "custom/AGENTS.md"
            claude = self.home / ".agents/CLAUDE.md"
            custom.parent.mkdir()
            claude.parent.mkdir()
            custom.write_bytes(b"codex")
            claude.write_bytes(b"claude\r\n")
            self.apply()
            self.assertFalse(self.rules.exists())
            self.assertIn(w.BEGIN, custom.read_bytes())
            self.assertIsNone(self.apply())
            self.apply("uninstall")
            self.assertEqual(custom.read_bytes(), b"codex")
            self.assertEqual(claude.read_bytes(), b"claude\r\n")
