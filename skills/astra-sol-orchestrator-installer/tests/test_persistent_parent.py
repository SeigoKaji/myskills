"""Parent-only Persistent settings and v2.7.0 ownership across repeat installs."""
import contextlib
import io
import json
import tomllib
import unittest

import test_installer as base
from test_astra63_upgrade import MODEL, ROLES

m, ROOT, apply = base.m, base.ROOT, base.quiet_execute
PAIR = {'model': MODEL, 'model_reasoning_effort': 'persistent'}


class PersistentParentTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot

    @property
    def config(self):
        return self.layout.codex / 'config.toml'

    def settings(self):
        return json.loads(self.layout.state.read_bytes())['settings']

    def fixture(self, *, state=True):
        original = json.loads((ROOT / 'tests/fixtures/installed-v2.7.0.json').read_bytes())
        for name, text in original.items():
            if state or not name.endswith('.state.json'):
                self.put(name, text)
        return original

    def select_persistent(self):
        self.config.write_bytes(self.config.read_bytes().replace(b'"ultra"', b'"persistent"'))

    def status(self, expected=0):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            self.assertEqual(m.status(self.layout), expected, stream.getvalue())
        return stream.getvalue()

    def install_persistent(self, *, supplied_model=False):
        before = m.snapshot(self.home)
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            m.execute(m.plan_install(self.layout), dry_run=True)
        self.assertIn(MODEL + ' / persistent main', stream.getvalue())
        self.assertNotIn('/ ultra main', stream.getvalue())
        self.assertEqual(before, m.snapshot(self.home))
        backup = apply(m.plan_install(self.layout))
        settings = self.settings()
        self.assertNotIn('model_reasoning_effort', settings)
        self.assertEqual('model' in settings, supplied_model)
        cfg = tomllib.loads(self.config.read_text(encoding='utf-8-sig'))
        for key, value in PAIR.items():
            self.assertEqual(cfg[key], value)
        self.assertEqual(cfg['agents']['default_subagent_reasoning_effort'], 'xhigh')
        report = self.status()
        self.assertIn("OK    model_reasoning_effort = 'persistent'", report)
        for name, effort in ROLES.items():
            self.assertIn(f'ROLE {name}: {MODEL} / {effort}', report)
        self.assertEqual(m.plan_install(self.layout).changes, [])
        self.assertIsNone(apply(m.plan_install(self.layout)))
        return backup

    def test_original_270_signatures_upgrade_repeat_restore(self):
        self.fixture()
        state = json.loads(self.layout.state.read_bytes())
        self.assertEqual(state['version'], '2.7.0')
        self.assertEqual(state['settings']['model_reasoning_effort'], 'ultra')
        for name, digest in state['managed'].items():
            self.assertEqual(m.signature(m.snapshot(self.home / name)), digest)
        self.assertIn('Installed package version: 2.7.0', self.status(1))
        before = self.active_snapshot()
        backup = apply(m.plan_install(self.layout))
        self.assertEqual(self.settings(), state['settings'])
        self.assertIn('Installed package version: 2.8.0', self.status())
        self.assertFalse(m.plan_install(self.layout).changes)
        apply(m.plan_restore(self.layout, backup))
        self.assertEqual(self.active_snapshot(), before)

    def test_270_changed_effort_survives_upgrade_repeat_and_uninstall(self):
        self.fixture()
        self.select_persistent()
        before = self.active_snapshot()
        upgrade = self.install_persistent()
        # Check what a v2.7.0 user actually loads, including the always-on instructions.
        skill = (self.layout.skill / 'SKILL.md').read_text(encoding='utf-8')
        guidance = (self.layout.codex / 'AGENTS.md').read_text(encoding='utf-8')
        for text in (guidance, skill):
            self.assertIn('persistent', text)
            self.assertIn('astra_xhigh_worker', text)
            self.assertRegex(text, r'着手時[^。]*独立した作業')
            self.assertIn('並行作業を依頼', text)
        self.assertIn('独立レビューは省かない', skill)
        removal = apply(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(self.config.read_text(encoding='utf-8')), PAIR)
        apply(m.plan_restore(self.layout, removal))
        self.status()
        apply(m.plan_restore(self.layout, upgrade))
        self.assertEqual(self.active_snapshot(), before)

    def test_direct_uninstall_of_270_preserves_changed_pair(self):
        self.fixture()
        self.select_persistent()
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(self.config.read_text(encoding='utf-8')), PAIR)

    def test_stateless_270_preserves_personal_pair_and_encoding(self):
        self.fixture(state=False)
        self.select_persistent()
        original = b'\xef\xbb\xbf' + self.config.read_bytes().replace(b'\n', b'\r\n')
        self.config.write_bytes(original)
        self.install_persistent()
        self.assertEqual(self.config.read_bytes(), original)
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(self.config.read_text(encoding='utf-8-sig')), PAIR)

    def test_stateless_270_modified_skill_still_blocks_update(self):
        self.fixture(state=False)
        self.select_persistent()
        skill = self.layout.skill / 'SKILL.md'
        skill.write_bytes(skill.read_bytes() + b'\nmy own rules\n')
        before = m.snapshot(self.home)
        with self.assertRaisesRegex(m.SafetyError, 'Modified or conflicting'):
            m.plan_install(self.layout)
        self.assertEqual(m.snapshot(self.home), before)

    def test_fresh_personal_pair_preserves_comments_and_profile(self):
        original = (b"model = 'gpt-6.3-astra' # mine\n"
                    b"'model_reasoning_effort' = 'persistent' # selected\n"
                    b"[profiles.work]\nmodel_reasoning_effort = 'ultra'\n")
        self.put('.codex/config.toml', original)
        self.install_persistent()
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(self.config.read_bytes(), original)

    def test_persistent_without_model_removes_only_supplied_model(self):
        original = b'model_reasoning_effort = "persistent"\n'
        self.put('.codex/config.toml', original)
        self.install_persistent(supplied_model=True)
        plan = m.plan_uninstall(self.layout)
        self.assertTrue(any('No top-level model' in w for w in plan.warnings))
        apply(plan)
        self.assertEqual(self.config.read_bytes(), original)

    def test_persistent_with_other_model_uninstall_and_restore(self):
        original = b'model = "other"\nmodel_reasoning_effort = "persistent"\n'
        self.put('.codex/config.toml', original)
        upgrade = self.install_persistent(supplied_model=True)
        removal = apply(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(self.config.read_text(encoding='utf-8')), {'model_reasoning_effort': 'persistent'})
        apply(m.plan_restore(self.layout, removal))
        apply(m.plan_restore(self.layout, upgrade))
        self.assertEqual(self.config.read_bytes(), original)

    def test_personal_choice_after_current_install_is_valid_before_repeat(self):
        apply(m.plan_install(self.layout))
        self.select_persistent()
        self.status()
        self.install_persistent()
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(self.config.read_text(encoding='utf-8')), PAIR)

    def test_profile_alone_does_not_select_persistent(self):
        profile = b'[profiles.work]\nmodel_reasoning_effort = "persistent"\n'
        self.put('.codex/config.toml', profile)
        apply(m.plan_install(self.layout))
        self.assertEqual(self.settings()['model_reasoning_effort'], 'ultra')
        self.assertIn("OK    model_reasoning_effort = 'ultra'", self.status())
        apply(m.plan_uninstall(self.layout))
        self.assertEqual(self.config.read_bytes(), profile)

    def test_return_to_ultra_restores_normal_management(self):
        self.put('.codex/config.toml', b'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "persistent"\n')
        self.install_persistent()
        self.config.write_bytes(self.config.read_bytes().replace(b'"persistent"', b'"ultra"'))
        apply(m.plan_install(self.layout))
        self.assertEqual(self.settings()['model'], MODEL)
        self.assertEqual(self.settings()['model_reasoning_effort'], 'ultra')
        self.assertFalse(m.plan_install(self.layout).changes)
        self.status()
        apply(m.plan_uninstall(self.layout))
        self.assertFalse(self.config.exists())

    def test_persistent_status_still_requires_the_parent_model(self):
        apply(m.plan_install(self.layout))
        self.select_persistent()
        original = self.config.read_bytes()
        for replacement in (b'', b'model = "other"\n'):
            with self.subTest(replacement=replacement):
                self.config.write_bytes(original.replace(b'model = "gpt-6.3-astra"\n', replacement, 1))
                report = self.status(1)
                self.assertIn('CHECK model = ', report)
                self.assertIn("OK    model_reasoning_effort = 'persistent'", report)

    def test_only_parent_can_use_persistent(self):
        apply(m.plan_install(self.layout))
        self.select_persistent()
        original = self.config.read_bytes()
        self.config.write_bytes(original.replace(b'"xhigh"', b'"persistent"'))
        self.assertIn('CHECK agents.default_subagent_reasoning_effort', self.status(1))
        self.config.write_bytes(original.replace(b'"persistent"', b'"unknown"'))
        self.assertIn('CHECK model_reasoning_effort', self.status(1))
        self.config.write_bytes(original)
        for name, effort in ROLES.items():
            with self.subTest(name=name):
                path = self.layout.codex / 'agents' / (name + '.toml')
                path.write_bytes(path.read_bytes().replace(f'"{effort}"'.encode(), b'"persistent"'))
                state = json.loads(self.layout.state.read_bytes())
                state['managed'][self.layout.relative(path)] = m.signature(m.snapshot(path))
                self.layout.state.write_bytes(m.encode_json(state))
                self.assertIn('unexpected model or reasoning effort for ' + name, self.status(1))
                apply(m.plan_install(self.layout))
        self.status()
