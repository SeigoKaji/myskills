"""Check the prompts installed for each client, without starting paid models."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "cross-model-workflow"


class RoutingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="routing ")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.profiles = (ROOT / NAME / "references/profiles.md").read_text(encoding="utf-8")

    def install(self, *flags):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "install.py"), "--home", str(self.home), *flags],
            env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        return proc.stdout.decode("utf-8")

    def test_upgrade_removes_legacy_model_from_both_managed_blocks(self):
        paths = [self.home / ".codex/AGENTS.md", self.home / ".claude/CLAUDE.md"]
        for p in paths:
            p.parent.mkdir()
            p.write_bytes(b"personal\n<!-- cross-model-workflow:begin -->\nGPT-6.2 Sol\n"
                          b"<!-- cross-model-workflow:end -->\nkeep\n")
        self.install("--apply")
        for p in paths:
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("personal\n"))
            self.assertTrue(text.endswith("\nkeep\n"))
            self.assertNotIn("6.2", text)
            self.assertIn("GPT-6.3 Astra / `xhigh`", text)
        self.assertNotRegex(self.install(), r"CREATE|UPDATE")

    def test_both_clients_receive_read_only_review_instructions(self):
        self.install("--apply")
        for client, rules in ((".agents", ".codex/AGENTS.md"), (".claude", ".claude/CLAUDE.md")):
            with self.subTest(client=client):
                skill = self.home / client / "skills" / NAME
                instructions = (self.home / rules).read_text(encoding="utf-8")
                guide = (skill / "SKILL.md").read_text(encoding="utf-8")
                profiles = (skill / "references/profiles.md").read_text(encoding="utf-8")
                prompts = (skill / "references/prompting.md").read_text(encoding="utf-8")
                opus = prompts.split("## Claude Opus 5.5", 1)[1].split("\n## ", 1)[0]
                review = opus.partition("**独立レビュー例**")[2]
                for text in (instructions, review):
                    self.assertIn("読み取り専用", text)
                    self.assertRegex(text, r"実装の許可[^。]*求め(?:ず|ない)")
                    self.assertRegex(text, r"未確認事項[^。]*最終応答[^。]*親[^。]*終了")
                for text in (instructions, guide, review):
                    for tool in ("ExitPlanMode", "AskUserQuestion"):
                        self.assertRegex(text, rf"{tool}[^。]*呼ばない")
                self.assertIn("強制中断しない", guide)
                self.assertRegex(guide, r"中止[^。]*権限外[^。]*止める")
                self.assertRegex(guide, r"作業の完否[^。]*セッションの終了状態[^。]*分け")
                self.assertIn("interrupt: false", profiles)
                self.assertRegex(profiles, r"ede_diagnostic[^。]*判断できない")

    def test_profiles_for_both_entry_points(self):
        for parent in ("Codex", "Claude Code"):
            rows = [line.split("|") for line in self.profiles.splitlines() if line.startswith("| " + parent + " |")]
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertIn("GPT-6.3 Astra / `xhigh`", row[3])
            self.assertIn("Opus 5.5 / `high`", row[4])
            self.assertIn("Gemini 4 Neon / `high`", row[5])
            if parent == "Codex":
                self.assertIn("GPT-6.3 Astra / `ultra`", row[2])
                self.assertIn("Opus 5.5 / `high`", row[5])
            else:
                self.assertIn("Opus 5.5 / `high`", row[2])
                self.assertIn("GPT-6.3 Astra / `max`", row[5])

    def test_reviewers_are_from_a_different_family(self):
        self.assertIn("| GPT-6.3 Astra | Opus 5.5 / `high` | Opus 5.5 / `high` |", self.profiles)
        self.assertIn("| Opus 5.5 | GPT-6.3 Astra / `xhigh` | GPT-6.3 Astra / `max` |", self.profiles)
        self.assertIn("別系列の独立レビューに数えない", (ROOT / NAME / "SKILL.md").read_text(encoding="utf-8"))

    def test_no_legacy_routes_in_installed_files_and_no_broken_references(self):
        self.install("--apply")
        for path in self.home.rglob("*.md"):
            text = path.read_text(encoding="utf-8").replace("astra-sol-orchestrator", "")
            self.assertNotRegex(text, r"(?i)\bsol\b|sol_xhigh_|gpt-6\.2|gpt-6\.1")
            for ref in re.findall(r"\]\(([^)]+)\)", text):
                if ref.startswith(("https://", "#")):
                    continue
                self.assertTrue((path.parent / ref.split("#", 1)[0]).is_file(), ref)
        for client in (".agents", ".claude"):
            skill = self.home / client / "skills" / NAME
            examples = (skill / "references/prompting.md").read_text(encoding="utf-8")
            for heading in ("GPT-6.3 Astra", "Claude Opus 5.5", "Gemini 4 Neon"):
                self.assertIn("## " + heading, examples)

    def test_paseo_and_direct_cli_agree_on_target(self):
        for field in ("provider/model", "settings.thinkingOptionId", "initialPrompt",
                      "workspaceId", "list_profiles", "list_models", "inspect_provider",
                      "gpt-6.3-astra", 'model_reasoning_effort="xhigh"'):
            self.assertIn(field, self.profiles)
