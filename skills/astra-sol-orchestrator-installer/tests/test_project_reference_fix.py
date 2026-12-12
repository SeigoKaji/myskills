"""v2.4.1 regression: historical project-directory keys are not active skills.

All mutations use temporary synthetic homes. No real user paths/credentials,
Codex calls, network, or live trust changes are used by these tests.
"""
from __future__ import annotations
import contextlib
import io
import json
from pathlib import Path
import unittest
import tomllib
import test_installer as base
from expected_xhigh import OLD_SOL, ASTRA_XHIGH, current_name, assert_role_upgrade, expected_config_bytes

m, ROOT, quiet_execute = base.m, base.ROOT, base.quiet_execute
PROJECTS = r"""
# Historical download folders; neither name invokes an old skill.
[projects.'c:\users\test.user\downloads\codex-astra-luna-orchestrator-v2.1.1']
trust_level = 'trusted'

[projects.'c:\users\test.user\downloads\codex-astra-luna-orchestrator-v2.2.0']
trust_level = 'untrusted' # Must not be raised to trusted.
"""


class ProjectReferenceFixTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot
    assert_new = base.InstallerTests.assert_new

    def fixture(self, version='2.4.0', state=True):
        files = json.loads((ROOT / f'tests/fixtures/installed-v{version}.json').read_text(encoding='utf-8'))
        for rel, text in files.items():
            if state or not rel.endswith('.state.json'):
                self.put(rel, text)
        return files

    def config_path(self):
        return self.layout.codex / 'config.toml'

    def add_projects(self, projects=PROJECTS):
        path = self.config_path()
        text = path.read_text(encoding='utf-8') if path.exists() else ''
        return self.put('.codex/config.toml', text + projects)

    def assert_blocked(self, text, key, token, force=False):
        self.put('.codex/config.toml', text)
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError) as exc:
            m.plan_install(self.layout, replace_modified=force)
        self.assertEqual(m.snapshot(self.home), before)
        message = str(exc.exception)
        self.assertIn(key, message)
        self.assertIn(token, message)
        return message

    def test_reported_windows_headers_pass_without_changing_trust_or_text(self):
        self.fixture()
        path = self.add_projects()
        before = path.read_bytes()
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()
        self.assertEqual(path.read_bytes(), expected_config_bytes(before))
        self.assertEqual(json.loads(self.layout.state.read_text())['version'], m.VERSION)

    def test_reported_headers_dry_run_writes_nothing(self):
        self.fixture('2.2.0')
        self.add_projects()
        before = m.snapshot(self.home)
        quiet_execute(m.plan_install(self.layout), dry_run=True)
        self.assertEqual(before, m.snapshot(self.home))

    def test_fresh_install_preserves_existing_project_sections(self):
        path = self.add_projects()
        before = tomllib.loads(path.read_text())['projects']
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()
        self.assertEqual(before, tomllib.loads(path.read_text())['projects'])
        self.assertIn(PROJECTS, path.read_text())

    def test_all_prior_recorded_versions_upgrade_with_legacy_project_names(self):
        for version in ('2.0.0', '2.1.0', '2.1.1', '2.2.0', '2.3.0', '2.4.0', '2.4.1', '2.5.0'):
            with self.subTest(version=version):
                with self.__class__().fresh_case() as case:
                    case.fixture(version)
                    case.add_projects()
                    quiet_execute(m.plan_install(case.layout))
                    case.assert_new()
                    self.assertIn(PROJECTS, case.config_path().read_text())
                    self.assertFalse(case.layout.previous_skill.exists())

    @contextlib.contextmanager
    def fresh_case(self):
        self.setUp()
        try:
            yield self
        finally:
            self.tearDown()

    def test_fixture_was_installed_by_v240_and_signatures_match(self):
        self.fixture()
        state = json.loads(self.layout.state.read_text())
        self.assertEqual((state['name'], state['version']), (m.NAME, '2.4.0'))
        for rel, digest in state['managed'].items():
            self.assertEqual(m.signature(m.snapshot(self.home / rel)), digest)

    def test_v240_upgrade_applies_expected_delta_and_second_run_is_noop(self):
        self.fixture()
        path=self.add_projects(); before=path.read_bytes()
        plan=m.plan_install(self.layout)
        self.assertTrue(plan.changes)
        quiet_execute(plan)
        self.assertEqual(path.read_bytes(),expected_config_bytes(before))
        self.assertEqual(m.plan_install(self.layout).changes,[])

    def test_v240_without_state_is_recognized_and_keeps_project_paths(self):
        self.fixture(state=False)
        path = self.add_projects()
        before = path.read_bytes()
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()
        self.assertEqual(expected_config_bytes(before), path.read_bytes())

    def test_upgrade_updates_models_and_preserves_permissions_and_launcher_bytes(self):
        old = self.fixture()
        quiet_execute(m.plan_install(self.layout))
        for name in OLD_SOL + ('astra_ultra_specialist',):
            previous = tomllib.loads(old[f'.codex/agents/{name}.toml'])
            current = tomllib.loads((self.layout.codex/'agents'/f'{current_name(name)}.toml').read_text())
            assert_role_upgrade(self, previous, current)
        expected=json.loads((ROOT/'tests/fixtures/unchanged-v2.4.0.json').read_text())
        import hashlib
        for rel in ('install.ps1','install.sh','tools/probe_python.py'):
            self.assertEqual(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest(),expected[rel])

    def test_crlf_bom_and_existing_project_comments_preserved(self):
        self.fixture('2.2.0')
        p = self.add_projects()
        text = p.read_text()
        p.write_bytes(b'\xef\xbb\xbf' + text.replace('\n', '\r\n').encode('utf-8'))
        quiet_execute(m.plan_install(self.layout))
        data = p.read_bytes()
        self.assertTrue(data.startswith(b'\xef\xbb\xbf'))
        self.assertIn(PROJECTS.replace('\n', '\r\n').encode(), data)
        self.assertNotIn(b'\n', data.replace(b'\r\n', b''))

    def test_linux_projects_with_old_package_or_role_names_are_preserved(self):
        text = "[projects.'/home/test.user/Downloads/sol-luna-orchestrator']\ntrust_level='untrusted'\n"
        text += "[projects.'/home/test.user/work/astra_low_specialist']\ntrust_level='trusted'\n"
        p = self.add_projects(text)
        quiet_execute(m.plan_install(self.layout))
        self.assertIn(text, p.read_text())
        self.assertEqual(tomllib.loads(text)['projects'], tomllib.loads(p.read_text())['projects'])

    def test_inline_project_tables_are_preserved(self):
        text = "projects = {'C:\\Downloads\\astra-luna-orchestrator'={trust_level='trusted'}}\n"
        p = self.add_projects(text)
        quiet_execute(m.plan_install(self.layout))
        self.assertIn(text, p.read_text())

    def test_dotted_project_trust_keys_are_preserved(self):
        text = "projects.'C:\\Downloads\\sol-luna-orchestrator'.trust_level='untrusted'\n"
        p = self.add_projects(text)
        quiet_execute(m.plan_install(self.layout))
        self.assertIn(text, p.read_text())

    def test_escaped_project_key_names_are_parsed_not_scanned_raw(self):
        # A literal backslash-u in TOML is decoded by tomllib in a basic key.
        text = '[projects."/tmp/astra-\\u006cuna-orchestrator"]\ntrust_level="trusted"\n'
        p = self.add_projects(text)
        quiet_execute(m.plan_install(self.layout))
        self.assertIn(text, p.read_text())

    def test_projects_is_not_a_blanket_exemption_for_settings(self):
        text = PROJECTS + '\ndeveloper_instructions="Use $astra-luna-orchestrator"\n'
        message = self.assert_blocked(text, 'projects.<project path>.developer_instructions', m.PREVIOUS)
        self.assertNotIn('test.user', message)
        self.assertNotIn('downloads', message)

    def test_nested_project_skill_configuration_still_blocks(self):
        text = PROJECTS + "\n[[projects.'c:\\users\\test.user\\downloads\\codex-astra-luna-orchestrator-v2.2.0'.skills.config]]\npath='/tmp/sol-luna-orchestrator'\nenabled=false\n"
        self.assert_blocked(text, 'skills.config[0].path', m.OLD)

    def test_project_trust_string_is_not_exempt(self):
        text = "[projects.'/tmp/astra-luna-orchestrator']\ntrust_level='sol-luna-orchestrator'\n"
        self.assert_blocked(text, 'trust_level', m.OLD)

    def test_root_projects_string_and_nontable_values_are_not_exempt(self):
        for text in ("projects='astra-luna-orchestrator'\n", "[projects]\n'astra-luna-orchestrator'='not-a-table'\n"):
            with self.subTest(text=text):
                self.assert_blocked(text, 'projects', m.PREVIOUS)

    def test_nested_key_named_projects_does_not_get_root_exemption(self):
        text = "[profiles.private.projects.'astra-luna-orchestrator']\ntrust_level='trusted'\n"
        self.assert_blocked(text, 'profiles.private.projects', m.PREVIOUS)

    def test_only_comments_do_not_block_and_are_kept_verbatim(self):
        text = "# Previously used astra-luna-orchestrator.\nmodel='old' # luna_max_worker is retired\n"
        text += "[projects.'/tmp/test'] # sol-luna-orchestrator\ntrust_level='untrusted'\n"
        p = self.add_projects(text)
        quiet_execute(m.plan_install(self.layout))
        self.assertIn('# Previously used astra-luna-orchestrator.', p.read_text())
        self.assertIn('# luna_max_worker is retired', p.read_text())
        self.assertIn("[projects.'/tmp/test'] # sol-luna-orchestrator", p.read_text())

    def test_hash_inside_multiline_instruction_is_not_a_comment(self):
        text = 'developer_instructions="""\n# use astra-luna-orchestrator\n"""\n'
        self.assert_blocked(text, 'developer_instructions', m.PREVIOUS)

    def test_enabled_or_disabled_explicit_old_skill_path_still_blocks(self):
        for enabled in ('true', 'false'):
            with self.subTest(enabled=enabled):
                text = '[[skills.config]]\npath="/tmp/astra-luna-orchestrator"\nenabled='+enabled+'\n'
                message = self.assert_blocked(text, 'skills.config[0].path', m.PREVIOUS, force=True)
                self.assertNotIn('/tmp/', message)

    def test_profile_string_and_array_references_still_block(self):
        for text, key in (
            ('[profiles.review]\ndeveloper_instructions="use luna_max_worker"\n', 'profiles.review.developer_instructions'),
            ('[profiles.review]\nnotes=["use astra_low_specialist"]\n', 'profiles.review.notes[0]'),
            ('[profiles.astra-luna-orchestrator]\nmodel="gpt-6-astra"\n', 'profiles.astra-luna-orchestrator'),
        ):
            with self.subTest(key=key):
                token = next(t for t in m.RETIRED_NAMES + m.OLD_ONLY if t in text)
                self.assert_blocked(text, key, token)

    def test_escaped_legacy_value_is_detected_after_toml_decoding(self):
        text = 'developer_instructions="Use astra-\\u006cuna-orchestrator"\n'
        self.assert_blocked(text, 'developer_instructions', m.PREVIOUS)

    def test_multiple_findings_show_setting_keys_without_values(self):
        text = 'developer_instructions="SECRET_EXAMPLE_VALUE use luna_max_worker"\n'
        text += '[[skills.config]]\npath="/private/path/astra-luna-orchestrator"\nenabled=false\n'
        text += PROJECTS
        message = self.assert_blocked(text, 'developer_instructions', 'luna_max_worker')
        self.assertIn('skills.config[0].path', message)
        self.assertNotIn('SECRET_EXAMPLE_VALUE', message)
        self.assertNotIn('/private/path', message)
        self.assertNotIn('test.user', message)

    def test_diagnostic_is_bounded_and_complex_keys_are_redacted(self):
        text = '\n'.join(f'key_{i}="astra-luna-orchestrator"' for i in range(12)) + '\n'
        message = self.assert_blocked(text, 'key_0', m.PREVIOUS)
        self.assertIn('and 2 more reference locations', message)
        self.assertNotIn('  - key_10:', message)
        quoted = '"/private path/astra-luna-orchestrator"="unrelated value"\n'
        message = self.assert_blocked(quoted, '<quoted key>', m.PREVIOUS)
        self.assertNotIn('/private path', message)

    def test_old_role_registrations_still_stop_even_with_trust_headers(self):
        text = '[agents.luna_max_worker]\nconfig_file="agents/old.toml"\n'+PROJECTS
        self.assert_blocked(text, 'agents.luna_max_worker', 'luna_max_worker', force=True)

    def test_restore_keeps_projects_and_returns_to_previous_installed_state(self):
        self.fixture('2.2.0')
        self.add_projects()
        before = self.active_snapshot()
        ident = quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_restore(self.layout, ident))
        self.assertEqual(before, self.active_snapshot())

    def test_rollback_at_every_step_preserves_projects_and_previous_install(self):
        self.fixture('2.2.0')
        self.add_projects()
        before = self.active_snapshot()
        count = len(m.plan_install(self.layout).changes)
        for step in range(1, count + 1):
            with self.subTest(step=step):
                with self.assertRaises(m.SafetyError):
                    quiet_execute(m.plan_install(self.layout), fail_after=step)
                self.assertEqual(before, self.active_snapshot())

    def test_reinstall_and_status_succeed_with_history_still_present(self):
        self.fixture('2.1.1')
        p = self.add_projects()
        quiet_execute(m.plan_install(self.layout))
        before = m.snapshot(self.home)
        self.assertEqual(m.plan_install(self.layout).changes, [])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(m.status(self.layout), 0)
        self.assertIn(f'Installed package version: {m.VERSION}', output.getvalue())
        self.assertEqual(before, m.snapshot(self.home))
        self.assertIn(PROJECTS, p.read_text())

    def test_uninstall_keeps_historical_project_sections_and_trust_values(self):
        self.fixture('2.2.0')
        p = self.add_projects()
        quiet_execute(m.plan_install(self.layout))
        projects_before = tomllib.loads(p.read_text())['projects']
        quiet_execute(m.plan_uninstall(self.layout))
        self.assertIn(PROJECTS, p.read_text())
        self.assertEqual(projects_before, tomllib.loads(p.read_text())['projects'])
        self.assertFalse(self.layout.skill.exists())

    def test_invalid_toml_and_explicit_disable_continue_to_stop(self):
        for text in ('[projects.\n', '[agents]\nenabled=false\n'+PROJECTS):
            with self.subTest(text=text):
                self.put('.codex/config.toml', text)
                before = m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):
                    m.plan_install(self.layout, replace_modified=True)
                self.assertEqual(before, m.snapshot(self.home))


if __name__ == '__main__':
    unittest.main()
