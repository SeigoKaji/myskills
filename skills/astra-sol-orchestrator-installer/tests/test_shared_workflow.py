"""Install the two independent packages together in a disposable home."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
import test_installer as base

m, ROOT, apply = base.m, base.ROOT, base.quiet_execute
CROSS = ROOT.parent / "cross-model-workflow-installer" / "install.py"
PREVIOUS_CROSS = ("<!-- cross-model-workflow:begin -->\n"
                  "Use GPT-6.2 Sol for normal implementation.\n"
                  "<!-- cross-model-workflow:end -->\n")


@unittest.skipUnless(CROSS.is_file(), "Run from the repository to test both installers")
class CoexistenceTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put

    def cross(self, *, preview=False):
        cmd = [sys.executable, str(CROSS), "--home", str(self.home)]
        if not preview:
            cmd.append("--apply")
        result = subprocess.run(cmd, env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout.decode("utf-8")

    def status(self, expected=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(m.status(self.layout), expected, out.getvalue())
        return out.getvalue()

    def together(self, target="AGENTS.md"):
        rules = (self.layout.codex / target).read_text(encoding="utf-8-sig")
        for tag in ("<!-- BEGIN astra-sol-orchestrator managed block -->",
                    "<!-- cross-model-workflow:begin -->"):
            self.assertEqual(rules.count(tag), 1)
        self.assertNotIn("gpt-6.2", rules.lower())
        self.assertNotIn("sol_xhigh_", rules)
        self.assertIn("astra_xhigh_worker", rules)
        self.assertIn("Opus 5.6 / `high`", rules)
        claude = (self.home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("GPT-6.3 Astra", claude)
        self.assertNotIn("BEGIN astra-sol-orchestrator", claude)
        before = m.snapshot(self.home)
        self.assertFalse(m.plan_install(self.layout).changes)
        self.assertNotRegex(self.cross(preview=True), "CREATE|UPDATE")
        self.assertEqual(before, m.snapshot(self.home))
        self.status()

    def test_astra_first_then_cross_without_reordering(self):
        apply(m.plan_install(self.layout))
        self.cross()
        self.together()

    def test_cross_first_then_astra_then_remove_astra(self):
        self.cross()
        path = self.layout.codex / "AGENTS.md"
        cross = path.read_bytes()
        apply(m.plan_install(self.layout))
        self.together()
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(path.read_bytes().strip(), cross.strip())
        self.assertTrue((self.home / ".agents/skills/cross-model-workflow/SKILL.md").is_file())

    def test_previous_cross_is_reported_until_updated(self):
        self.put(".codex/AGENTS.md", PREVIOUS_CROSS)
        plan = m.plan_install(self.layout)
        self.assertTrue(any("cross-model-workflow" in warning for warning in plan.warnings))
        apply(plan)
        self.assertIn(PREVIOUS_CROSS, (self.layout.codex / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertIn("outdated cross-model-workflow", self.status(1))
        self.cross()
        self.together()

    def test_260_upgrade_with_adjacent_blocks_and_rollback(self):
        files = json.loads((ROOT / "tests/fixtures/installed-v2.6.0.json").read_text(encoding="utf-8"))
        for path, content in files.items():
            self.put(path, content)
        p = self.layout.codex / "AGENTS.md"
        p.write_bytes(b"private rules\n" + p.read_bytes() + PREVIOUS_CROSS.encode() + b"more rules\n")
        self.cross()
        before = p.read_bytes()
        backup = apply(m.plan_install(self.layout))
        self.together()
        self.assertIn(b"private rules", p.read_bytes())
        self.assertIn(b"more rules", p.read_bytes())
        apply(m.plan_restore(self.layout, backup))
        self.assertEqual(p.read_bytes(), before)

    def test_override_keeps_bom_and_windows_endings(self):
        ordinary = self.put(".codex/AGENTS.md", b"keep")
        override = self.put(".codex/AGENTS.override.md", b"\xef\xbb\xbfkeep\r\n")
        self.cross()
        apply(m.plan_install(self.layout))
        self.together("AGENTS.override.md")
        self.assertTrue(override.read_bytes().startswith(b"\xef\xbb\xbfkeep\r\n"))
        self.assertNotIn(b"\n", override.read_bytes().replace(b"\r\n", b""))
        self.assertEqual(ordinary.read_bytes(), b"keep")

    def test_blank_override_is_not_activated(self):
        override = self.put(".codex/AGENTS.override.md", b" \t\n")
        self.cross()
        apply(m.plan_install(self.layout))
        self.together()
        self.assertEqual(override.read_bytes(), b" \t\n")
