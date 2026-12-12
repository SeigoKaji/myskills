"""End-to-end checks using the original v2.6.0 installer output."""
import contextlib
import io
import json
import tomllib
import unittest
import test_installer as base

m, ROOT, apply = base.m, base.ROOT, base.quiet_execute
MODEL = "gpt-6.3-astra"
XHIGH = ("worker", "verifier", "implementation_specialist", "design_specialist")
OLD = {"sol_xhigh_" + suffix for suffix in XHIGH}
ROLES = {"astra_xhigh_" + suffix: "xhigh" for suffix in XHIGH}
ROLES["astra_ultra_specialist"] = "ultra"


class Astra63Tests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot

    def fixture(self, state=True, windows=False):
        files = json.loads((ROOT / "tests/fixtures/installed-v2.6.0.json").read_text(encoding="utf-8"))
        for path, text in files.items():
            if state or not path.endswith(".state.json"):
                self.put(path, ("\ufeff" + text.replace("\n", "\r\n")) if windows else text)
        return files

    def status(self, expected):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(m.status(self.layout), expected, out.getvalue())
        return out.getvalue()

    def assert_astra(self):
        self.assertEqual(m.VERSION, "2.7.0")
        cfg = tomllib.loads((self.layout.codex / "config.toml").read_text(encoding="utf-8-sig"))
        self.assertEqual((cfg["model"], cfg["model_reasoning_effort"]), (MODEL, "ultra"))
        self.assertEqual(cfg["agents"]["default_subagent_model"], MODEL)
        self.assertEqual(cfg["agents"]["default_subagent_reasoning_effort"], "xhigh")
        agents = self.layout.codex / "agents"
        self.assertEqual({p.stem for p in agents.glob("*.toml")}, set(ROLES))
        for name, effort in ROLES.items():
            data = tomllib.loads((agents / (name + ".toml")).read_text(encoding="utf-8"))
            self.assertEqual((data["name"], data["model"], data["model_reasoning_effort"]),
                             (name, MODEL, effort))
            self.assertIs(data["agents"]["enabled"], False)
        self.assertFalse(m.plan_install(self.layout).changes)
        self.status(0)

    def test_original_260_config_and_signatures(self):
        self.fixture()
        state = json.loads(self.layout.state.read_text(encoding="utf-8"))
        self.assertEqual(state["version"], "2.6.0")
        self.assertEqual(state["settings"]["model"], "gpt-6.2-astra")
        self.assertEqual(state["settings"]["agents.default_subagent_model"], "gpt-6.2-sol")
        for rel, digest in state["managed"].items():
            self.assertEqual(m.signature(m.snapshot(self.home / rel)), digest)
        self.status(1)

    def test_preview_apply_repeat_restore(self):
        self.fixture()
        start = m.snapshot(self.home)
        before = self.active_snapshot()
        apply(m.plan_install(self.layout), dry_run=True)
        self.assertEqual(start, m.snapshot(self.home))
        backup = apply(m.plan_install(self.layout))
        self.assert_astra()
        self.assertIsNone(apply(m.plan_install(self.layout)))
        apply(m.plan_restore(self.layout, backup))
        self.assertEqual(before, self.active_snapshot())

    def test_stateless_windows_260_preserves_encoding(self):
        self.fixture(state=False, windows=True)
        apply(m.plan_install(self.layout))
        self.assert_astra()
        cfg = (self.layout.codex / "config.toml").read_bytes()
        self.assertTrue(cfg.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", cfg.replace(b"\r\n", b""))

    def test_260_personal_settings_and_project_path_preserved(self):
        self.fixture()
        cfg = self.layout.codex / "config.toml"
        updated = m.edit_config(cfg.read_text(encoding="utf-8"), {m.CAP_KEY: 2})
        additions = ('\n[profiles.mine]\nmodel="gpt-6.2-sol"\n'
                     '[projects."/tmp/sol_xhigh_worker"]\ntrust_level="trusted"\n')
        cfg.write_bytes((updated + additions).encode())
        apply(m.plan_install(self.layout))
        self.assert_astra()
        self.assertTrue(cfg.read_bytes().endswith(additions.encode()))
        self.assertEqual(tomllib.loads(cfg.read_text(encoding="utf-8"))["agents"][m.CAP_KEY[-1]], 2)

    def test_each_modified_old_role_is_protected(self):
        self.fixture()
        for name in sorted(OLD):
            p = self.layout.codex / "agents" / (name + ".toml")
            original = p.read_bytes()
            p.write_bytes(original + b"\n# edited by user\n")
            before = m.snapshot(self.home)
            with self.assertRaises(m.SafetyError):
                m.plan_install(self.layout)
            self.assertEqual(before, m.snapshot(self.home))
            p.write_bytes(original)

    def test_all_260_steps_roll_back(self):
        self.fixture()
        before = self.active_snapshot()
        for step in range(1, len(m.plan_install(self.layout).changes) + 1):
            with self.subTest(step=step), self.assertRaises(m.SafetyError):
                apply(m.plan_install(self.layout), fail_after=step)
            self.assertEqual(before, self.active_snapshot())

    def test_uninstall_260_directly(self):
        self.fixture()
        apply(m.plan_uninstall(self.layout))
        self.assertFalse(self.layout.skill.exists())
        self.assertFalse(list((self.layout.codex / "agents").glob("*.toml")))
        self.assertFalse(self.layout.state.exists())

    def test_references_to_legacy_roles_do_not_get_silently_broken(self):
        self.fixture()
        cfg = self.layout.codex / "config.toml"
        cfg.write_bytes(b'developer_instructions = "use sol_xhigh_worker"\n' + cfg.read_bytes())
        before = m.snapshot(self.home)
        with self.assertRaisesRegex(m.SafetyError, "sol_xhigh_worker"):
            m.plan_install(self.layout)
        self.assertEqual(before, m.snapshot(self.home))

    def test_status_rejects_outdated_routing_despite_correct_config(self):
        old_block = self.fixture()[".codex/AGENTS.md"]
        apply(m.plan_install(self.layout))
        self.put(".codex/AGENTS.md", old_block)
        self.assertIn("outdated", self.status(1))

    def test_reject_wrong_model_even_if_state_is_updated(self):
        apply(m.plan_install(self.layout))
        for name in ROLES:
            p = self.layout.codex / "agents" / (name + ".toml")
            p.write_bytes(p.read_bytes().replace(MODEL.encode(), b"gpt-6.2-sol"))
            state = json.loads(self.layout.state.read_text(encoding="utf-8"))
            state["managed"][self.layout.relative(p)] = m.signature(m.snapshot(p))
            self.layout.state.write_bytes(m.encode_json(state))
            self.assertIn("unexpected model or reasoning effort for " + name, self.status(1))
            apply(m.plan_install(self.layout))
        self.assert_astra()

    def test_payload_only_routes_to_astra63(self):
        snippet = tomllib.loads((ROOT / "payload/config-snippet.toml").read_text(encoding="utf-8"))
        self.assertEqual(snippet["model"], MODEL)
        self.assertEqual(snippet["agents"]["default_subagent_model"], MODEL)
        for path in (ROOT / "payload").rglob("*"):
            if path.is_file():
                active = path.read_text(encoding="utf-8").replace("astra-sol-orchestrator", "")
                self.assertNotRegex(active, r"(?i)\bsol\b|sol_xhigh_|gpt-6\.2|gpt-6\.1")
