"""Exercise v2.7.0 using the unedited output of a real v2.5.0 installation."""
import contextlib
import io
import json
import tomllib
import unittest

import test_installer as base
from expected_xhigh import ASTRA_XHIGH, assert_role_upgrade, expected_config_bytes

m = base.m
ROLES = ('astra_ultra_specialist', *ASTRA_XHIGH)


class ModelUpgradeTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot

    def fixture(self, with_state=True):
        path = base.ROOT / 'tests/fixtures/installed-v2.5.0.json'
        files = json.loads(path.read_text(encoding='utf-8'))
        for rel, content in files.items():
            if with_state or not rel.endswith('.state.json'):
                self.put(rel, content)
        return files

    def role_path(self, name):
        return self.layout.codex / 'agents' / (name + '.toml')

    def test_fixture_preserves_250_file_signatures_and_original_models(self):
        self.fixture()
        state = json.loads(self.layout.state.read_text(encoding='utf-8'))
        self.assertEqual(state['version'], '2.5.0')
        self.assertEqual(state['settings']['model'], 'gpt-6-astra')
        self.assertEqual(state['settings']['agents.default_subagent_model'], 'gpt-6.1-sol')
        for path, digest in state['managed'].items():
            with self.subTest(path=path):
                self.assertEqual(m.signature(m.snapshot(self.home / path)), digest)

    def test_upgrade_changes_only_two_global_models_preserving_profiles_and_lower_cap(self):
        self.fixture()
        config = self.layout.codex / 'config.toml'
        text = config.read_text(encoding='utf-8').replace('threads_per_session = 8', 'threads_per_session = 3')
        text += '\n[profiles.saved]\nmodel = "gpt-6-astra" # personal override\n'
        text += '\n[profiles.other]\nmodel = "gpt-6.1-sol"\n'
        config.write_bytes(b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode('utf-8'))
        original = config.read_bytes()
        base.quiet_execute(m.plan_install(self.layout))
        self.assertEqual(config.read_bytes(), expected_config_bytes(original))
        parsed = tomllib.loads(config.read_text(encoding='utf-8-sig'))
        self.assertEqual((parsed['model'], parsed['model_reasoning_effort']), ('gpt-6.3-astra', 'ultra'))
        children = parsed['agents']
        self.assertEqual((children['default_subagent_model'], children['default_subagent_reasoning_effort']),
                         ('gpt-6.3-astra', 'xhigh'))
        self.assertEqual(children['max_concurrent_threads_per_session'], 3)

    def test_all_five_roles_upgrade_with_rewritten_instructions(self):
        files = self.fixture()
        base.quiet_execute(m.plan_install(self.layout))
        self.assertEqual({p.stem for p in (self.layout.codex / 'agents').glob('*.toml')}, set(ROLES))
        for name in ROLES:
            with self.subTest(name=name):
                old_name = name.replace('astra_xhigh_', 'sol_xhigh_')
                old = tomllib.loads(files[f'.codex/agents/{old_name}.toml'])
                current = tomllib.loads(self.role_path(name).read_text(encoding='utf-8'))
                assert_role_upgrade(self, old, current)
        for rel in ('.codex/AGENTS.md', '.agents/skills/astra-sol-orchestrator/SKILL.md',
                    '.agents/skills/astra-sol-orchestrator/references/orchestration-playbook.md'):
            self.assertNotEqual((self.home / rel).read_text(encoding='utf-8'), files[rel])

    def test_no_previous_models_in_active_payload(self):
        for path in (base.ROOT / 'payload').rglob('*'):
            if path.is_file():
                with self.subTest(path=path):
                    text = path.read_text(encoding='utf-8').lower()
                    for retired in ('gpt-6.2-astra', 'gpt-6.2-sol', 'sol_xhigh_', 'gpt-6-astra', 'gpt-6.1-sol', 'gpt-6.1 sol'):
                        self.assertNotIn(retired, text)

    def test_stateless_250_upgrades_using_release_fingerprints(self):
        self.fixture(with_state=False)
        base.quiet_execute(m.plan_install(self.layout))
        self.assertEqual(json.loads(self.layout.state.read_text(encoding='utf-8'))['version'], '2.7.0')
        self.assertEqual(m.plan_install(self.layout).changes, [])

    def test_dry_run_then_apply_then_reapply_is_idempotent(self):
        self.fixture()
        before = m.snapshot(self.home)
        plan = m.plan_install(self.layout)
        self.assertTrue(plan.changes)
        base.quiet_execute(plan, dry_run=True)
        self.assertEqual(before, m.snapshot(self.home))
        base.quiet_execute(m.plan_install(self.layout))
        after = m.snapshot(self.home)
        self.assertFalse(m.plan_install(self.layout).changes)
        base.quiet_execute(m.plan_install(self.layout))
        self.assertEqual(after, m.snapshot(self.home))

    def test_modified_retired_role_is_protected_and_can_be_restored(self):
        self.fixture()
        role = self.role_path('sol_xhigh_verifier')
        role.write_bytes(role.read_bytes() + b'\n# user-edited review instructions\n')
        before = self.active_snapshot()
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        self.assertEqual(before, self.active_snapshot())
        backup = base.quiet_execute(m.plan_install(self.layout, replace_modified=True))
        base.quiet_execute(m.plan_restore(self.layout, backup))
        self.assertEqual(before, self.active_snapshot())

    def test_other_agents_in_same_location_are_not_claimed_without_state(self):
        self.fixture(with_state=False)
        self.put('.codex/agents/astra_xhigh_worker.toml', 'name = "unrelated"\n')
        before = m.snapshot(self.home)
        for allow_modified in (False, True):
            with self.subTest(allow_modified=allow_modified), self.assertRaises(m.SafetyError):
                m.plan_install(self.layout, replace_modified=allow_modified)
        self.assertEqual(before, m.snapshot(self.home))

    def test_interrupted_upgrade_rolls_back_and_can_be_retried(self):
        self.fixture()
        before = self.active_snapshot()
        for step in range(1, len(m.plan_install(self.layout).changes) + 1):
            with self.subTest(failure_after=step):
                with self.assertRaises(m.SafetyError):
                    base.quiet_execute(m.plan_install(self.layout), fail_after=step)
                self.assertEqual(before, self.active_snapshot())
        backup = base.quiet_execute(m.plan_install(self.layout))
        base.quiet_execute(m.plan_restore(self.layout, backup))
        self.assertEqual(before, self.active_snapshot())

    def test_status_recognizes_generation_change_for_existing_role_names(self):
        self.fixture()
        before = io.StringIO()
        with contextlib.redirect_stdout(before):
            self.assertEqual(m.status(self.layout), 1)
        self.assertIn('Installed package version: 2.5.0', before.getvalue())
        base.quiet_execute(m.plan_install(self.layout))
        after = io.StringIO()
        with contextlib.redirect_stdout(after):
            self.assertEqual(m.status(self.layout), 0)
        self.assertIn('Installed package version: 2.7.0', after.getvalue())
        for name in ROLES:
            setting = 'gpt-6.3-astra / ultra' if name == 'astra_ultra_specialist' else 'gpt-6.3-astra / xhigh'
            self.assertIn(f'ROLE {name}: {setting}', after.getvalue())

    def test_status_checks_each_role_independently_of_recorded_signatures(self):
        self.fixture()
        base.quiet_execute(m.plan_install(self.layout))
        role = self.role_path('astra_xhigh_worker')
        state = json.loads(self.layout.state.read_text(encoding='utf-8'))
        rel = role.relative_to(self.home).as_posix()
        role.write_bytes(role.read_bytes().replace(b'gpt-6.3-astra', b'gpt-6.1-sol'))
        state['managed'][rel] = m.signature(m.snapshot(role))
        self.layout.state.write_bytes(m.encode_json(state))
        wrong_model = io.StringIO()
        with contextlib.redirect_stdout(wrong_model):
            self.assertEqual(m.status(self.layout), 1)
        self.assertIn('unexpected model or reasoning effort for astra_xhigh_worker', wrong_model.getvalue())
        role.unlink()
        del state['managed'][rel]
        self.layout.state.write_bytes(m.encode_json(state))
        missing = io.StringIO()
        with contextlib.redirect_stdout(missing):
            self.assertEqual(m.status(self.layout), 1)
        self.assertIn('missing role: astra_xhigh_worker', missing.getvalue())
