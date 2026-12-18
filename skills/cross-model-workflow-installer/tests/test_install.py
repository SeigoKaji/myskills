import codecs
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PACKAGE = Path(__file__).resolve().parents[1]
NAME = "cross-model-workflow"
BEGIN = b"<!-- cross-model-workflow:begin -->"
END = b"<!-- cross-model-workflow:end -->"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="cross model test ")
        self.addCleanup(temporary.cleanup)
        self.target_home = Path(temporary.name)

    def run_installer(self, *options, expect_success=True):
        result = subprocess.run(
            [sys.executable, str(PACKAGE / "install.py"), "--home", str(self.target_home), *options],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        )
        self.assertEqual(result.returncode == 0, expect_success, result.stdout)
        return result.stdout

    def put(self, relative, data):
        path = self.target_home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_preview_and_install_all_clients(self):
        self.run_installer()
        self.assertEqual(list(self.target_home.iterdir()), [])
        self.run_installer("--apply")
        for client in [".agents", ".claude", ".gemini/config"]:
            installed = self.target_home / client / "skills" / NAME
            for source in (PACKAGE / NAME).rglob("*.md"):
                target = installed / source.relative_to(PACKAGE / NAME)
                self.assertEqual(target.read_bytes(), source.read_bytes())
        for rules in [".codex/AGENTS.md", ".claude/CLAUDE.md", ".gemini/GEMINI.md"]:
            data = (self.target_home / rules).read_bytes()
            self.assertEqual(data.count(BEGIN), 1)
            self.assertEqual(data.count(END), 1)

    def test_upgrade_preserves_adjacent_rules_and_codex_override(self):
        prefix = codecs.BOM_UTF8 + b"<!-- BEGIN astra-sol-orchestrator managed block -->\r\n"
        prefix += b"old routing\r\n<!-- END astra-sol-orchestrator managed block -->\r\n\r\n"
        suffix = b"\r\n# Personal notes\r\nkeep trailing spaces  "
        rules = self.put(".codex/AGENTS.override.md", prefix + BEGIN + b"\r\nstale\r\n" + END + suffix)
        fallback = self.put(".codex/AGENTS.md", b"fallback")
        self.run_installer("--apply")
        first = rules.read_bytes()
        self.assertTrue(first.startswith(prefix + BEGIN))
        self.assertTrue(first.endswith(END + suffix))
        self.assertNotIn(b"stale", first)
        self.assertNotIn(b"\n", first.replace(b"\r\n", b""))
        self.assertEqual(fallback.read_bytes(), b"fallback")
        self.run_installer("--apply")
        self.assertEqual(rules.read_bytes(), first)

    def test_blank_override_keeps_existing_codex_rules_active(self):
        blank = b" \t\r\n\r\n"
        override = self.put(".codex/AGENTS.override.md", blank)
        active = self.put(".codex/AGENTS.md", b"Existing Codex instructions\n")
        self.run_installer("--apply")
        self.assertEqual(override.read_bytes(), blank)
        self.assertIn(BEGIN, active.read_bytes())
        self.assertTrue(active.read_bytes().startswith(b"Existing Codex instructions\n"))

    def test_antigravity_cli_alternate_skills_are_reported_and_left_alone(self):
        aliases = [self.put(f".gemini/{folder}/{NAME}/SKILL.md", b"personal")
                   for folder in ("antigravity-cli/skills", "skills")]
        preview = self.run_installer("--dry-run").decode("utf-8")
        for path in aliases:
            self.assertIn(str(path), preview)
        self.run_installer("--apply")
        self.run_installer("--action", "uninstall", "--apply")
        for path in aliases:
            self.assertEqual(path.read_bytes(), b"personal")

    def test_conflicts_leave_other_targets_untouched(self):
        cases = [
            (".claude/CLAUDE.md", b"user text\n" + BEGIN + b"\n"),
            (".codex/AGENTS.md", b"\x82\xa0\r\n"),
            (f".claude/skills/{NAME}/SKILL.md", b"unrelated skill\n"),
            (".gemini/GEMINI.md", b"user text\n" + END + b"\n"),
            (f".gemini/config/skills/{NAME}/SKILL.md", b"unrelated skill\n"),
        ]
        for relative, data in cases:
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as isolated:
                self.target_home = Path(isolated)
                original = self.put(relative, data)
                self.run_installer("--apply", expect_success=False)
                self.assertEqual(original.read_bytes(), data)
                files = [path for path in self.target_home.rglob("*") if path.is_file()]
                self.assertEqual(files, [original])


if __name__ == "__main__":
    unittest.main()
