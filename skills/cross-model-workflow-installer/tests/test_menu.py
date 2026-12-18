"""Exercise the public commands and menu only under a temporary home."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class MenuTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="workflow menu ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "隔離 home"
        self.skill = self.home / ".agents/skills/cross-model-workflow/SKILL.md"

    def cli(self, *flags, answers="", error=False, launcher=False):
        cmd = [sys.executable, "-I", "-B", str(ROOT / "install.py"), "--home", str(self.home), *flags]
        env = os.environ.copy()
        if launcher:
            folder = self.home.parent / "管理 tool & files"
            shutil.copytree(ROOT, folder, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            cmd = f'cmd.exe /d /s /c ""{folder / "install.cmd"}" --home "{self.home}""'
            env["PATH"] = str(Path(sys.executable).parent)
        result = subprocess.run(
            cmd, input=answers.encode(), env=env,
            cwd=self.home.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30,
        )
        out = result.stdout.decode("utf-8")
        self.assertNotIn("Traceback", out)
        self.assertEqual(result.returncode != 0, error, out)
        return out

    def test_status_and_noninteractive_preview_never_write(self):
        for flags in ([], ["--dry-run"], ["--action", "status"]):
            out = self.cli(*flags, answers="1\ny\n")
            self.assertIn("Codex", out)
            self.assertIn("Claude Code", out)
            self.assertIn("Antigravity", out)
            self.assertEqual(out.count("未インストール"), 3)
            self.assertIn("CREATE", out)
            self.assertNotIn("操作を選んで", out)
            self.assertFalse(self.home.exists())

    def test_details_cancel_and_eof(self):
        out = self.cli("--menu", answers="9\n3\n4\n1\n\n1\n")
        self.assertIn("バックアップはありません", out)
        self.assertIn("SKILL.md", out)
        self.assertIn("中止", out)
        self.assertFalse(self.home.exists())

    def test_first_append_is_not_reported_as_an_installed_version(self):
        rules = self.home / ".codex/AGENTS.md"
        rules.parent.mkdir(parents=True)
        rules.write_bytes(b"personal\n")
        out = self.cli("--action", "status")
        self.assertEqual(out.count("未インストール"), 3)
        self.assertIn("初めて追記", out)
        self.assertEqual(rules.read_bytes(), b"personal\n")

    def test_install_uninstall_and_restore_in_menu(self):
        out = self.cli("--menu", answers="1\ny\n2\ny\n4\n1\ny\n0\n")
        self.assertIn("インストール済み", out)
        self.assertIn("DELETE", out)
        self.assertIn("アンインストール前", out)
        self.assertIn("復元が完了", out)
        self.assertEqual(self.skill.read_bytes(), (ROOT / "cross-model-workflow/SKILL.md").read_bytes())
        self.assertIn("UNCHANGED", self.cli("--action", "status"))

    def test_preserve_manual_changes_unless_both_prompts_confirmed(self):
        self.cli("--apply")
        data = self.skill.read_bytes() + b"\ncustom\n"
        self.skill.write_bytes(data)
        self.cli("--action", "uninstall", "--apply", error=True)
        out = self.cli("--menu", answers="2\nn\n1\ny\nn\n0\n")
        self.assertIn("手動", out)
        self.assertEqual(self.skill.read_bytes(), data)
        self.cli("--menu", answers="1\ny\ny\n0\n")
        self.assertNotIn(b"custom", self.skill.read_bytes())

    def test_cli_restore_and_preview(self):
        self.cli("--apply")
        self.assertIn("DELETE", self.cli("--action", "uninstall"))
        self.assertTrue(self.skill.is_file())
        out = self.cli("--action", "uninstall", "--apply")
        backup_id = out.split("バックアップ ID")[1].split()[0]
        self.assertIn(backup_id, self.cli("--action", "restore"))
        flags = ["--action", "restore", "--backup-id", backup_id]
        self.assertIn("CREATE", self.cli(*flags))
        self.assertFalse(self.skill.exists())
        self.cli(*flags, "--apply")
        self.assertTrue(self.skill.is_file())

    def test_broken_backup_does_not_hide_valid_choices(self):
        self.cli("--apply")
        backups = self.home / ".cross-model-workflow/backups"
        (backups / "20991231T235959123456Z-1234abcd.json").write_text("{}", encoding="ascii")
        out = self.cli("--menu", answers="4\n2\ny\n0\n")
        self.assertIn("記録を読み取れません", out)
        self.assertIn("復元が完了", out)
        self.assertFalse(self.skill.exists())

    def test_reject_ambiguous_options(self):
        for flags in (["--menu", "--apply"], ["--apply", "--dry-run"],
                      ["--action", "status", "--apply"], ["--action", "restore", "--apply"],
                      ["--backup-id", "abc", "--apply"], ["--action", "restore", "--replace-modified"]):
            with self.subTest(flags=flags):
                self.cli(*flags, error=True)
                self.assertFalse(self.home.exists())

    @unittest.skipUnless(os.name == "nt", "Windows launcher")
    def test_cmd_from_different_directory(self):
        out = self.cli(answers="1\ny\n0\n", launcher=True)
        self.assertIn("インストール済み", out)
        self.assertTrue(self.skill.is_file())
