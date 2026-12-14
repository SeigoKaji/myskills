"""Offline tests. All target files, including backups, belong to a temporary home."""

import codecs
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import storage
import writing as w


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data)


class Installer(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.home = self.base / "作業 用"
        self.layout = w.Layout(self.home, True)
        self.agents = self.home / ".codex/AGENTS.md"
        self.override = self.home / ".codex/AGENTS.override.md"
        self.claude = self.home / ".claude/CLAUDE.md"
        self.gemini = self.home / ".gemini/GEMINI.md"
        self.copilot = self.home / ".copilot/copilot-instructions.md"
        self.skill = self.home / ".agents/skills" / w.NAME / "SKILL.md"
        self.copilot_skill = self.home / ".copilot/skills" / w.NAME / "SKILL.md"
        self.config = {"CODEX_HOME": "", "CLAUDE_CONFIG_DIR": "", "COPILOT_HOME": ""}

    def cli(self, *args, input_text="", success=True, runner=None, isolated=True):
        cmd = runner or [sys.executable, "-I", "-B", str(ROOT / "install.py")]
        home = ["--home", str(self.home)] if isolated else []
        child = subprocess.run(
            [*cmd, *home, *args], cwd=self.base, text=True,
            input=input_text, capture_output=True, encoding="utf-8", timeout=20,
            env={**os.environ, **self.config, "HOME": str(self.base), "USERPROFILE": str(self.base),
                 "POWERSHELL_TELEMETRY_OPTOUT": "1"},
        )
        self.assertEqual(child.returncode == 0, success, child.stdout + child.stderr)
        return child.stdout + child.stderr

    def snapshot(self, root=None):
        return {p: p.read_bytes() for p in (root or self.home).rglob("*") if p.is_file()}

    def execute(self, action="install", layout=None):
        layout = layout or self.layout
        plan = w.plan(layout, action)
        self.assertFalse(plan.errors, plan.errors)
        return storage.apply(layout, plan.changes, action)

    def test_all_locations_and_rerun(self):
        self.execute()
        current = self.snapshot()
        for directory in (".agents", ".claude", ".gemini/config", ".copilot"):
            skill = self.home / directory / "skills" / w.NAME / "SKILL.md"
            self.assertEqual(skill.read_bytes(), w.sources()["SKILL.md"])
        for path in (self.agents, self.claude, self.gemini, self.copilot):
            self.assertEqual(path.read_bytes().count(w.BEGIN), 1)
            self.assertIn(w.sources()["short.md"], path.read_bytes())
        self.assertIsNone(self.execute())
        self.assertEqual(self.snapshot(), current)

    def test_preview_and_status_write_nothing(self):
        self.assertIn("CREATE", self.cli("--dry-run"))
        self.assertIn("CREATE", self.cli("--action", "status"))
        self.cli("--action", "status", "--apply", success=False)
        self.cli("--apply", "--dry-run", success=False)
        self.assertFalse(self.home.exists())

    def test_cli_single_target(self):
        self.cli("--target", "antigravity", "--apply")
        self.assertFalse(self.agents.exists() or self.claude.exists())
        self.assertIn(w.BEGIN, self.gemini.read_bytes())
        self.assertIn("UNCHANGED", self.cli("--target", "antigravity", "--dry-run"))

    def test_copilot_only_preserves_user_instructions_and_restores(self):
        target = ("--target", "copilot")
        personal = codecs.BOM_UTF8 + "私の指示\r\n次の行".encode()
        put(self.copilot, personal)
        put(self.skill, b"independent Codex skill")
        before = self.snapshot()
        self.assertIn(str(self.copilot), self.cli(*target, "--dry-run"))
        self.assertEqual(self.snapshot(), before)
        self.cli(*target, "--apply")
        installed = self.copilot.read_bytes()
        self.assertTrue(installed.startswith(personal + b"\r\n\r\n" + w.BEGIN))
        self.assertEqual(installed.count(w.BEGIN), 1)
        self.assertIn(w.sources()["short.md"].replace(b"\n", b"\r\n"), installed)
        self.assertEqual(self.copilot_skill.read_bytes(), w.sources()["SKILL.md"])
        self.assertIn("インストール済み", self.cli(*target, "--action", "status"))
        self.cli(*target, "--apply")
        self.assertEqual(len(storage.backups(self.layout)), 1)
        self.cli(*target, "--action", "uninstall", "--apply")
        self.assertEqual(self.copilot.read_bytes(), personal)
        self.assertFalse(self.copilot_skill.parent.exists())
        backup = storage.backups(self.layout)[0]
        self.cli(*target, "--action", "restore", "--backup-id", backup, "--apply")
        self.assertEqual(self.copilot.read_bytes(), installed)
        self.assertEqual(self.copilot_skill.read_bytes(), w.sources()["SKILL.md"])
        self.assertEqual(self.skill.read_bytes(), before[self.skill])
        self.assertFalse(self.agents.exists() or self.claude.exists() or self.gemini.exists())

    def test_uninstall_keeps_manual_copilot_skill_with_or_without_target(self):
        for client in ("codex", "claude", "antigravity"):
            self.execute(layout=w.Layout(self.home, True, client))
        put(self.copilot_skill, w.sources()["SKILL.md"])
        put(self.copilot, b"personal")
        before = self.snapshot()
        self.cli("--target", "copilot", "--action", "uninstall", "--apply")
        self.assertEqual(self.snapshot(), before)
        self.cli("--action", "uninstall", "--apply")
        for client in ("codex", "claude", "antigravity"):
            directory, _ = self.layout.clients[client]
            self.assertFalse(directory.exists())
        self.assertEqual(self.copilot_skill.read_bytes(), before[self.copilot_skill])
        self.assertEqual(self.copilot.read_bytes(), before[self.copilot])

    def test_copilot_install_discloses_management_of_existing_skill(self):
        put(self.copilot_skill, w.sources()["SKILL.md"])
        target = ("--target", "copilot")
        preview = self.cli(*target, "--dry-run")
        self.assertIn("管理対象", preview)
        self.assertIn("アンインストール時に削除", preview)
        self.cli(*target, "--apply")
        self.cli(*target, "--action", "uninstall", "--apply")
        self.assertFalse(self.copilot_skill.exists())

    def test_copilot_conflict_stops_all_targets(self):
        self.cli("--target", "codex", "--apply")
        put(self.copilot_skill, w.sources()["SKILL.md"])
        put(self.copilot, b"personal\n" + w.BEGIN + b"\nmy rules\n" + w.END + b"\n")
        before = self.snapshot()
        for action in ("install", "uninstall"):
            self.assertIn("copilot", self.cli("--action", action, "--apply", success=False))
            self.assertEqual(self.snapshot(), before)

    def test_menu_cancel_and_accept(self):
        self.cli("--menu", input_text="1\nn\n0\n")
        self.assertFalse(self.home.exists())
        self.cli("--menu", input_text="1\ny\n3\n0\n")
        self.assertTrue(self.skill.exists())
        self.cli("--menu", input_text="2\ny\n4\n1\ny\n0\n")
        self.assertTrue(self.skill.exists())

    def test_target_environment_and_isolation(self):
        custom = self.base / "other"
        self.config.update(CODEX_HOME=str(custom / "c"), CLAUDE_CONFIG_DIR=str(custom / "a"),
                           COPILOT_HOME=str(custom / "p"))
        self.cli("--apply", isolated=False)
        for default in (".codex", ".claude", ".copilot"):
            self.assertFalse((self.base / default).exists())
        for rule in ("c/AGENTS.md", "a/CLAUDE.md", "p/copilot-instructions.md"):
            self.assertIn(w.BEGIN, (custom / rule).read_bytes())
        for directory in (custom / "a", custom / "p", self.base / ".agents"):
            self.assertTrue((directory / "skills" / w.NAME / "SKILL.md").exists())
        self.cli("--apply")
        for path in (self.agents, self.claude, self.copilot, self.copilot_skill):
            self.assertTrue(path.exists())

    def test_overlapping_skill_directories_only_block_affected_targets(self):
        self.config["COPILOT_HOME"] = str(self.base / ".agents")
        for target in ("all", "copilot", "codex"):
            result = self.cli("--target", target, "--apply", isolated=False, success=False)
            self.assertIn("COPILOT_HOME", result)
        self.assertFalse(any(self.base.iterdir()))
        self.cli("--target", "claude", "--apply", isolated=False)
        self.assertTrue((self.base / ".claude/CLAUDE.md").exists())

    def test_unselected_copilot_home_does_not_prevent_codex_install(self):
        self.config["COPILOT_HOME"] = "~no-such-copilot-user"
        self.cli("--target", "codex", "--apply", isolated=False)
        self.assertTrue((self.base / ".codex/AGENTS.md").exists())

    @unittest.skipUnless(os.name == "nt", "Needs Windows path aliases")
    def test_copilot_home_aliases_cannot_take_over_codex_skill(self):
        import ctypes

        agents = self.base / ".agents"
        agents.mkdir()
        short = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(agents), short, len(short))
        names = {str(agents), short.value} if size else {str(agents)}
        aliases = [prefix + name for name in names for prefix in ("", "\\\\?\\", "\\\\.\\")]
        for alias in aliases:
            self.config["COPILOT_HOME"] = alias
            preview = self.cli("--target", "copilot", "--dry-run", isolated=False, success=False)
            self.assertIn("COPILOT_HOME", preview)
        self.execute(layout=w.Layout(self.base, True, "codex"))
        before = self.snapshot(self.base)
        for alias in aliases:
            self.config["COPILOT_HOME"] = alias
            self.cli("--target", "copilot", "--action", "uninstall", "--apply",
                     isolated=False, success=False)
            self.assertEqual(self.snapshot(self.base), before)

    def test_whitespace_override_and_switch(self):
        spaces = "  \t　\r\n".encode()
        put(self.override, spaces)
        put(self.agents, b"user")
        self.execute()
        self.assertEqual(self.override.read_bytes(), spaces)
        self.assertIn(w.BEGIN, self.agents.read_bytes())
        self.override.write_bytes(b"local\r\n")
        self.execute()
        self.assertIn(w.BEGIN, self.override.read_bytes())
        self.assertEqual(self.agents.read_bytes(), b"user")
        self.override.unlink()
        self.execute()
        self.assertEqual(self.agents.read_bytes().count(w.BEGIN), 1)
        self.assertFalse(self.override.exists())

    def test_override_that_only_has_a_managed_block(self):
        put(self.override, w.BEGIN + b"\n" + w.sources()["short.md"] + w.END + b"\n")
        put(self.agents, b"real settings")
        self.execute()
        self.assertEqual(self.override.read_bytes(), b"")
        self.assertTrue(self.agents.read_bytes().startswith(b"real settings\n\n" + w.BEGIN))

    def test_crlf_bom_no_final_newline_and_preserved_siblings(self):
        for path, data in [(self.agents, codecs.BOM_UTF8 + b"user\r\nmore\r\n"),
                           (self.claude, b"header\n\n"), (self.gemini, b"no newline")]:
            put(path, data)
        put(self.agents.with_suffix(".md.bak"), b"my backup")
        put(self.skill.with_name("notes.md"), b"other")
        original = self.snapshot()
        self.execute()
        self.assertNotIn(b"\n", self.agents.read_bytes().replace(b"\r\n", b""))
        self.execute("uninstall")
        for path, old in original.items():
            self.assertEqual(path.read_bytes(), old)
        self.assertFalse(self.skill.exists())
        self.assertIsNone(self.execute("uninstall"))

    def test_migration_keeps_neighbors(self):
        old_detail = b"old version\n"
        old_short = b"old rules\n"
        put(self.skill, old_detail)
        put(self.agents, b"before\r\n" + w.BEGIN + b"\r\nold rules\r\n" + w.END + b"\r\nafter")
        with patch.dict(w.LEGACY, {"short.md": w.digest(old_short), "SKILL.md": w.digest(old_detail)}):
            self.execute()
        data = self.agents.read_bytes()
        self.assertEqual(data.count(w.BEGIN), 1)
        self.assertTrue(data.startswith(b"before\r\n") and data.endswith(b"\r\nafter"))
        self.assertNotIn(b"old rules", data)
        self.assertEqual(self.skill.read_bytes(), w.sources()["SKILL.md"])

    def test_incomplete_duplicate_or_modified_blocks_stop_all_targets(self):
        block = w.BEGIN + b"\n" + w.sources()["short.md"] + w.END + b"\n"
        for bad in (w.BEGIN, w.END, w.END + b"\n" + w.BEGIN, block * 2,
                    b"prefix" + block, block.replace(w.END, b"mine\n" + w.END),
                    b"\xff", b"\0U\0T\0F"):
            with self.subTest(prefix=bad[:15]):
                put(self.gemini, bad + b"\nkeep these rules\n")
                before = self.snapshot()
                self.cli("--apply", success=False)
                self.assertEqual(before, self.snapshot())

    def test_same_name_unknown_or_modified_skill(self):
        put(self.skill, b"somebody else's")
        self.cli("--apply", success=False)
        self.assertEqual(self.skill.read_bytes(), b"somebody else's")
        self.skill.unlink()
        self.execute()
        self.skill.write_bytes(self.skill.read_bytes() + b"edited\n")
        before = self.snapshot()
        for action in ("install", "uninstall"):
            self.cli("--action", action, "--apply", success=False)
            self.assertEqual(before, self.snapshot())

    def test_missing_source_and_invalid_header_fail_before_write(self):
        tmp = self.base / "package"
        put(tmp / "short.md", b"rules\n")
        put(self.skill, b"keep\n")
        before = self.snapshot()
        with patch.object(w, "HERE", tmp):
            with self.assertRaises(OSError):
                w.plan(self.layout)
            put(tmp / w.NAME / "SKILL.md", b"bad\n")
            with self.assertRaises(ValueError):
                w.plan(self.layout)
        self.assertEqual(before, self.snapshot())

    def test_backup_restores_files_and_refuses_later_edits(self):
        put(self.agents, b"user\r\n")
        backup = self.execute()
        self.assertIn(backup, self.cli("--action", "restore"))
        self.cli("--action", "restore", "--apply", success=False)
        data = self.gemini.read_bytes()
        self.gemini.write_bytes(data + b"later\n")
        before = self.snapshot()
        self.cli("--action", "restore", "--backup-id", backup, "--apply", success=False)
        self.assertEqual(before, self.snapshot())
        self.gemini.write_bytes(data)
        self.cli("--action", "restore", "--backup-id", backup, "--apply")
        self.assertEqual(self.agents.read_bytes(), b"user\r\n")
        self.assertFalse(self.gemini.exists() or self.skill.exists())
        self.assertEqual(len(storage.backups(self.layout)), 2)

    def test_damaged_backup_and_path_change(self):
        backup = self.execute()
        with self.assertRaises(ValueError):
            storage.restore_plan(w.Layout(self.home, True, "codex"), backup)
        path = self.home / ("." + w.NAME) / "backups" / (backup + ".json")
        record = json.loads(path.read_bytes())
        record["action"] = "uninstall"
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, backup)

    def test_newer_release_and_corrupt_record(self):
        self.execute()
        record = self.skill.with_name(w.RECORD)
        data = json.loads(record.read_bytes())
        data["version"] = "99.0.0"
        for raw in (json.dumps(data).encode(), b"{}"):
            record.write_bytes(raw)
            before = self.snapshot()
            self.cli("--apply", success=False)
            self.assertEqual(before, self.snapshot())

    def test_symbolic_link_rejected(self):
        target = self.base / "outside"
        put(target, b"mine")
        self.gemini.parent.mkdir(parents=True)
        try:
            self.gemini.symlink_to(target)
        except OSError:
            self.skipTest("Creating symlinks is not permitted")
        self.cli("--apply", success=False)
        self.assertEqual(target.read_bytes(), b"mine")
        self.assertFalse(self.skill.exists())

    def test_existing_antigravity_cli_priority_path(self):
        alias = self.layout.aliases[0]
        put(alias, b"other")
        self.assertIn(str(alias), self.cli("--target", "antigravity", "--dry-run"))
        self.assertEqual(alias.read_bytes(), b"other")

    def test_modified_file_between_preview_and_apply(self):
        plan = w.plan(self.layout)
        put(self.gemini, b"just edited")
        with self.assertRaises(ValueError):
            storage.apply(self.layout, plan.changes, "install")
        self.assertFalse(self.skill.exists())
        self.assertEqual(storage.backups(self.layout), [])

    def test_override_appears_after_preview(self):
        plan = w.plan(self.layout)
        put(self.override, b"new instructions")
        with self.assertRaises(ValueError):
            storage.apply(self.layout, plan.changes, "install")
        self.assertFalse(self.agents.exists() or self.skill.exists())

    def test_source_edit_is_applied_but_personal_edits_are_protected(self):
        self.execute()
        first = storage.backups(self.layout)
        local = self.base / "source"
        src = w.sources()
        put(local / w.NAME / "SKILL.md", src["SKILL.md"] + b"new release\n")
        put(local / "short.md", src["short.md"] + b"new rule\n")
        with patch.object(w, "HERE", local):
            self.execute()
            self.assertTrue(self.skill.read_bytes().endswith(b"new release\n"))
            self.assertIn(b"new rule", self.agents.read_bytes())
            self.assertTrue(self.copilot_skill.read_bytes().endswith(b"new release\n"))
            self.assertIn(b"new rule", self.copilot.read_bytes())
            self.assertTrue(set(first) < set(storage.backups(self.layout)))
            self.agents.write_bytes(self.agents.read_bytes().replace(b"new rule", b"user rule"))
            self.assertTrue(w.plan(self.layout).errors)
            self.assertTrue(w.plan(self.layout, "uninstall").errors)

    def test_restore_rejects_a_path_outside_the_current_layout(self):
        backup = self.execute()
        path = self.home / ("." + w.NAME) / "backups" / (backup + ".json")
        record = json.loads(path.read_bytes())
        record.pop("sha256")
        outside = self.base / "outside"
        record["files"][str(outside)] = record["files"][str(self.skill)]
        record["sha256"] = storage._checksum(record)
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaises(ValueError):
            storage.restore_plan(self.layout, backup)
        self.assertFalse(outside.exists())

    def test_rollback_after_partial_write(self):
        put(self.agents, b"original")
        original = storage.apply_change

        def fail_at_claude(change):
            if change.path == self.claude:
                raise OSError("test failure")
            original(change)

        with patch.object(storage, "apply_change", fail_at_claude):
            with self.assertRaises(RuntimeError):
                self.execute()
        self.assertEqual(self.agents.read_bytes(), b"original")
        self.assertFalse(self.skill.exists() or self.claude.exists())
        self.assertEqual(len(storage.backups(self.layout)), 1)

    def test_report_writer_contains_one_identical_skill(self):
        archive = ROOT.parent / "report-writer" / (w.NAME + ".zip")
        with ZipFile(archive) as z:
            self.assertEqual(z.namelist(), ["SKILL.md"])
            self.assertEqual(z.read("SKILL.md"), (ROOT / w.NAME / "SKILL.md").read_bytes())

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "Needs Unix Bash")
    def test_bash_launcher(self):
        self.assertNotIn(b"\r", (ROOT / "install.sh").read_bytes())
        self.cli("--target", "codex", "--apply", runner=["bash", str(ROOT / "install.sh")])
        self.assertTrue(self.agents.exists())
        self.assertFalse(self.claude.exists())

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"), "Needs PowerShell")
    def test_powershell_launcher(self):
        cmd = [shutil.which("pwsh") or shutil.which("powershell"), "-NoLogo", "-NoProfile",
               "-File", str(ROOT / "install.ps1")]
        self.cli("--target", "claude", "--apply", runner=cmd)
        self.assertTrue(self.claude.exists())
        self.assertFalse(self.gemini.exists())


if __name__ == "__main__":
    unittest.main()
