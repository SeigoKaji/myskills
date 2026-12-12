"""Offline tests in isolated, temporary homes. No live Codex/API calls."""
from __future__ import annotations
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import tomllib

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('astra_installer', ROOT / 'install.py')
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def quiet_execute(plan, **kwargs):
    with contextlib.redirect_stdout(io.StringIO()):
        return m.execute(plan, **kwargs)


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='astra-install-test-')
        self.home = Path(self.temp.name) / 'My User 日本語'
        self.home.mkdir(mode=0o700)
        self.layout = m.Layout(self.home, self.home / '.codex')

    def tearDown(self):
        self.temp.cleanup()

    def put(self, rel, text, mode=0o600):
        p = self.home / rel
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        p.write_bytes(text if isinstance(text, bytes) else text.encode('utf-8'))
        p.chmod(mode)
        return p

    def fixture(self, ver='1.0.0', override=False, crlf=False):
        data = json.loads((ROOT / 'tests/fixtures' / f'legacy-v{ver}.json').read_text(encoding='utf-8'))
        for rel, text in data.items():
            if rel.startswith('skill/'):
                dest = '.agents/skills/' + rel.removeprefix('skill/')
            elif rel.startswith('agents/'):
                dest = '.codex/' + rel
            elif rel == 'AGENTS.block.md':
                dest = '.codex/AGENTS.override.md' if override else '.codex/AGENTS.md'
            elif rel == 'config-snippet.toml':
                dest = '.codex/sol-luna-orchestrator.config-snippet.toml'
                self.put('.codex/config.toml', text + '\n[windows]\nsandbox = "elevated"\n')
            else:
                continue
            if crlf:
                text = '\ufeff' + text.replace('\n', '\r\n')
            self.put(dest, text)

    def active_snapshot(self):
        return {str(p.relative_to(self.home)): m.snapshot(p) for p in self.layout.allowed()}

    def assert_new(self):
        config = tomllib.loads((self.layout.codex / 'config.toml').read_text(encoding='utf-8-sig'))
        self.assertEqual(config['model'], 'gpt-6.3-astra')
        self.assertEqual(config['model_reasoning_effort'], 'ultra')
        self.assertEqual(config['agents']['default_subagent_model'], 'gpt-6.3-astra')
        self.assertFalse(self.layout.old_skill.exists())
        self.assertTrue((self.layout.skill / 'SKILL.md').is_file())
        for name in m.OLD_ONLY:
            self.assertFalse((self.layout.codex / 'agents' / (name + '.toml')).exists())
        self.assertFalse((self.layout.codex / 'sol-luna-orchestrator.config-snippet.toml').exists())
        for name in m.NEW_AGENTS:
            data = tomllib.loads((self.layout.codex / 'agents' / (name + '.toml')).read_text(encoding='utf-8'))
            expected = 'gpt-6.3-astra'
            self.assertEqual(data['model'], expected)
            self.assertFalse(data['agents']['enabled'])
        for path in [self.layout.skill, self.layout.codex / 'agents']:
            for file in path.rglob('*'):
                if file.is_file():
                    self.assertNotIn('gpt-5.6-sol', file.read_text(encoding='utf-8'))
                    self.assertNotIn('terra', file.read_text(encoding='utf-8').lower())

    def test_fresh_install(self):
        backup = quiet_execute(m.plan_install(self.layout))
        self.assertIsNotNone(backup)
        self.assert_new()
        self.assertEqual(m.status(self.layout), 0)

    def test_fresh_dry_run_creates_nothing(self):
        before = list(self.home.rglob('*'))
        quiet_execute(m.plan_install(self.layout), dry_run=True)
        self.assertEqual(list(self.home.rglob('*')), before)

    def test_v1_0_migration(self):
        self.fixture()
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()
        config = tomllib.loads((self.layout.codex / 'config.toml').read_text(encoding='utf-8'))
        self.assertEqual(config['windows']['sandbox'], 'elevated')

    def test_v1_1_migration_uses_current_models(self):
        self.fixture('1.1.0')
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()

    def test_v1_dry_run_no_changes(self):
        self.fixture()
        before = m.snapshot(self.home)
        quiet_execute(m.plan_install(self.layout), dry_run=True)
        self.assertEqual(m.snapshot(self.home), before)

    def test_reinstall_is_noop(self):
        quiet_execute(m.plan_install(self.layout))
        state = m.snapshot(self.home)
        plan = m.plan_install(self.layout)
        self.assertEqual(plan.changes, [])
        quiet_execute(plan)
        self.assertEqual(state, m.snapshot(self.home))

    def test_preserves_unrelated_files_and_config(self):
        text = '''# user's config\nmodel = 'old' # original model\napproval_policy = "on-request"\nmodel_context_window = 250000\n[windows]\nsandbox = "elevated"\n[mcp_servers.sample]\ncommand = "some-tool"\n[agents]\nmax_concurrent_threads_per_session = 2\ninterrupt_message = false\n[agents.custom]\ndescription = "preserve this"\nconfig_file = "agents/custom.toml"\n'''
        self.put('.codex/config.toml', text)
        unrelated = self.put('.codex/agents/custom.toml', 'name="custom"\n')
        auth = self.put('.codex/auth.json', '{"secret":"DO_NOT_TOUCH"}')
        other = self.put('.agents/skills/other/SKILL.md', 'Other custom skill')
        guidance = self.put('.codex/AGENTS.md', 'Keep my requirements.\n')
        quiet_execute(m.plan_install(self.layout))
        result = (self.layout.codex/'config.toml').read_text(encoding='utf-8')
        for piece in ['# original model','approval_policy = "on-request"','model_context_window = 250000',
                      '[windows]\nsandbox = "elevated"','[mcp_servers.sample]\ncommand = "some-tool"']:
            self.assertIn(piece, result)
        parsed = tomllib.loads(result)
        self.assertEqual(parsed['agents']['max_concurrent_threads_per_session'], 2)
        self.assertFalse(parsed['agents']['interrupt_message'])
        self.assertIn('Keep my requirements.', guidance.read_text(encoding='utf-8'))
        self.assertEqual(auth.read_text(encoding='utf-8'), '{"secret":"DO_NOT_TOUCH"}')
        self.assertEqual(other.read_text(encoding='utf-8'), 'Other custom skill')
        self.assertEqual(unrelated.read_text(encoding='utf-8'), 'name="custom"\n')

    def test_override_file_selected_and_both_old_blocks_cleaned(self):
        self.fixture(override=True)
        old = json.loads((ROOT/'tests/fixtures/legacy-v1.0.0.json').read_text(encoding='utf-8'))['AGENTS.block.md']
        self.put('.codex/AGENTS.md', 'normal custom\n\n' + old)
        quiet_execute(m.plan_install(self.layout))
        self.assertNotIn(m.OLD, (self.layout.codex/'AGENTS.md').read_text(encoding='utf-8'))
        self.assertIn(m.NAME, (self.layout.codex/'AGENTS.override.md').read_text(encoding='utf-8'))
        self.assertIn('normal custom', (self.layout.codex/'AGENTS.md').read_text(encoding='utf-8'))

    def test_empty_override_uses_agents(self):
        self.put('.codex/AGENTS.override.md', '')
        quiet_execute(m.plan_install(self.layout))
        self.assertIn(m.NAME, (self.layout.codex/'AGENTS.md').read_text(encoding='utf-8'))
        self.assertEqual((self.layout.codex/'AGENTS.override.md').read_text(encoding='utf-8'), '')

    def test_bom_crlf_migration(self):
        self.fixture(crlf=True)
        self.put('.codex/config.toml', '\ufeffmodel = "gpt-5.6-sol"\r\n[windows]\r\nsandbox="elevated"\r\n')
        quiet_execute(m.plan_install(self.layout))
        raw = (self.layout.codex/'config.toml').read_bytes()
        self.assertTrue(raw.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\n', raw.replace(b'\r\n',b''))
        self.assert_new()

    def test_modified_legacy_refused_without_writes(self):
        self.fixture()
        p = self.layout.old_skill/'SKILL.md'
        p.write_text(p.read_text(encoding='utf-8')+'\nPersonal edit.\n', encoding='utf-8')
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        self.assertEqual(before, m.snapshot(self.home))

    def test_modified_recognizable_legacy_can_be_replaced(self):
        self.fixture()
        p = self.layout.old_skill/'SKILL.md'
        p.write_text(p.read_text(encoding='utf-8')+'\nPersonal edit.\n', encoding='utf-8')
        old = self.active_snapshot()
        ident = quiet_execute(m.plan_install(self.layout, replace_modified=True))
        self.assert_new()
        quiet_execute(m.plan_restore(self.layout, ident))
        self.assertEqual(old, self.active_snapshot())

    def test_unrecognized_collision_never_force_deleted(self):
        self.put('.codex/agents/luna_max_worker.toml', 'name = "unrelated"\n')
        for force in [False, True]:
            with self.assertRaises(m.SafetyError):
                m.plan_install(self.layout, force)

    def test_old_extra_file_requires_replace_modified(self):
        self.fixture()
        self.put('.agents/skills/sol-luna-orchestrator/my-notes.txt','notes')
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        quiet_execute(m.plan_install(self.layout, True))
        self.assert_new()

    def test_unbalanced_markers_abort_before_writes(self):
        self.fixture()
        self.put('.codex/AGENTS.md', '<!-- BEGIN sol-luna-orchestrator managed block -->\n')
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        self.assertEqual(before, m.snapshot(self.home))

    def test_unmanaged_legacy_instruction_aborts(self):
        self.put('.codex/AGENTS.md', 'Always use $sol-luna-orchestrator outside its managed block.')
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)

    def test_disabled_agents_not_enabled(self):
        self.put('.codex/config.toml', '[agents]\nenabled=false\n')
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        self.assertEqual(before, m.snapshot(self.home))

    def test_manual_role_registration_not_overwritten(self):
        self.put('.codex/config.toml', '[agents.sol_max_specialist]\nconfig_file="custom.toml"\n')
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)

    def test_invalid_config_aborts_before_old_deleted(self):
        self.fixture()
        self.put('.codex/config.toml', 'not valid toml = [')
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)
        self.assertEqual(before, m.snapshot(self.home))

    def test_uninstall_retains_other_data(self):
        self.fixture()
        self.put('.codex/AGENTS.md', 'my unrelated preference\n')
        quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_uninstall(self.layout))
        self.assertFalse(self.layout.skill.exists())
        self.assertFalse(self.layout.old_skill.exists())
        for n in m.ALL_AGENTS:
            self.assertFalse((self.layout.codex/'agents'/(n+'.toml')).exists())
        self.assertFalse(self.layout.state.exists())
        self.assertIn('my unrelated preference', (self.layout.codex/'AGENTS.md').read_text(encoding='utf-8'))
        cfg = tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8'))
        self.assertNotIn('model', cfg)
        self.assertEqual(cfg['windows']['sandbox'], 'elevated')
        self.assertTrue(self.layout.backups.is_dir())

    def test_uninstall_respects_later_settings(self):
        quiet_execute(m.plan_install(self.layout))
        p = self.layout.codex/'config.toml'
        p.write_text(p.read_text(encoding='utf-8').replace('gpt-6.3-astra','my-new-choice'))
        quiet_execute(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(p.read_text(encoding='utf-8'))['model'],'my-new-choice')

    def test_uninstall_modified_owned_file_needs_explicit_flag(self):
        quiet_execute(m.plan_install(self.layout))
        p = self.layout.skill/'SKILL.md'
        p.write_text(p.read_text(encoding='utf-8')+'\nEdited.\n', encoding='utf-8')
        with self.assertRaises(m.SafetyError):
            m.plan_uninstall(self.layout)
        quiet_execute(m.plan_uninstall(self.layout, True))
        self.assertFalse(self.layout.skill.exists())

    def test_uninstall_without_install_noop(self):
        self.assertEqual(m.plan_uninstall(self.layout).changes, [])

    def test_restore_original_before_migration(self):
        self.fixture()
        before = self.active_snapshot()
        ident = quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_restore(self.layout, ident))
        self.assertEqual(before, self.active_snapshot())

    def test_restore_refuses_later_edits(self):
        ident = quiet_execute(m.plan_install(self.layout))
        p = self.layout.codex/'config.toml'
        p.write_text(p.read_text(encoding='utf-8')+'\n# later user edit\n')
        before = m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):
            m.plan_restore(self.layout, ident)
        self.assertEqual(before,m.snapshot(self.home))

    def test_restore_disallows_traversal_ids(self):
        for bad in ['../anything','/tmp/journal','../../x','']:
            with self.assertRaises(m.SafetyError):
                m.plan_restore(self.layout,bad)

    def test_restore_tampered_journal_disallows_other_targets(self):
        ident = quiet_execute(m.plan_install(self.layout))
        p = self.layout.backups/ident/'journal.json'
        j = json.loads(p.read_text(encoding='utf-8')); j['entries'][0]['path']='.codex/auth.json'
        p.write_text(json.dumps(j))
        with self.assertRaises(m.SafetyError):
            m.plan_restore(self.layout,ident)

    def test_automatic_rollback_at_each_operation(self):
        self.fixture()
        before = self.active_snapshot()
        count = len(m.plan_install(self.layout).changes)
        for fail_at in range(1, count+1):
            with self.subTest(fail_at=fail_at):
                with self.assertRaises(m.SafetyError):
                    quiet_execute(m.plan_install(self.layout), fail_after=fail_at)
                self.assertEqual(before, self.active_snapshot())
                self.assertFalse((self.layout.codex/f'.{m.NAME}.install.lock').exists())

    def test_concurrent_edits_between_plan_and_apply_refused(self):
        plan = m.plan_install(self.layout)
        self.put('.codex/config.toml','# concurrent edit\n')
        with self.assertRaises(m.SafetyError):
            quiet_execute(plan)
        self.assertFalse(self.layout.skill.exists())

    def test_lock_refuses_second_installer(self):
        lock=self.layout.codex/f'.{m.NAME}.install.lock'
        lock.mkdir(parents=True, mode=0o700)
        with self.assertRaises(m.SafetyError):
            quiet_execute(m.plan_install(self.layout))
        self.assertTrue(lock.is_dir())
        self.assertFalse(self.layout.skill.exists())

    def test_custom_codex_home_inside_user(self):
        self.layout = m.Layout(self.home,self.home/'.codex-work')
        quiet_execute(m.plan_install(self.layout))
        self.assert_new()
        self.assertFalse((self.home/'.codex').exists())

    def test_outside_home_rejected(self):
        with self.assertRaises(m.SafetyError):
            m.Layout(self.home, Path(self.temp.name)/'other-user' / '.codex')

    def test_codex_home_inside_repository_rejected(self):
        repo=self.home/'shared-repo'; (repo/'.git').mkdir(parents=True)
        with self.assertRaises(m.SafetyError):
            m.Layout(self.home,repo/'.codex')

    def test_overlap_of_skill_home_and_codex_home_rejected(self):
        with self.assertRaises(m.SafetyError):
            m.Layout(self.home,self.home/'.agents')

    @unittest.skipIf(os.name=='nt','POSIX symlinks in the test environment')
    def test_symlink_codex_home_rejected(self):
        other=Path(self.temp.name)/'other';other.mkdir()
        (self.home/'.codex').symlink_to(other, target_is_directory=True)
        with self.assertRaises(m.SafetyError):
            m.Layout(self.home,self.home/'.codex')

    @unittest.skipIf(os.name=='nt','POSIX symlinks in the test environment')
    def test_symlink_inside_legacy_not_followed_or_deleted(self):
        self.fixture()
        outside=self.put('not-managed.txt','keep')
        (self.layout.old_skill/'shortcut').symlink_to(outside)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout,True)
        self.assertEqual(outside.read_text(encoding='utf-8'),'keep')

    @unittest.skipIf(os.name=='nt','POSIX permissions')
    def test_group_writable_home_rejected(self):
        self.home.chmod(0o770)
        try:
            with self.assertRaises(m.SafetyError):
                m.Layout(self.home,self.home/'.codex')
        finally:
            self.home.chmod(0o700)

    def test_hardlink_rejected(self):
        p=self.put('not-managed.txt','keep')
        target=self.home/'.codex/config.toml';target.parent.mkdir()
        os.link(p,target)
        with self.assertRaises(m.SafetyError):
            m.plan_install(self.layout)

    def test_readonly_target_rejected(self):
        p=self.put('.codex/config.toml','model="old"\n',0o400)
        try:
            with self.assertRaises(m.SafetyError):
                m.plan_install(self.layout)
        finally:
            p.chmod(0o600)

    def test_cap_alias_migrates_without_increasing_it(self):
        self.put('.codex/config.toml','[agents]\nmax_threads=2\n')
        quiet_execute(m.plan_install(self.layout))
        cfg=tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8'))
        self.assertEqual(cfg['agents']['max_concurrent_threads_per_session'],2)
        self.assertNotIn('max_threads',cfg['agents'])

    def test_conflicting_cap_alias_refused(self):
        self.put('.codex/config.toml','[agents]\nmax_threads=2\nmax_concurrent_threads_per_session=4\n')
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)

    def test_profiles_are_preserved_and_warned(self):
        self.put('.codex/config.toml','profile="my-profile"\n[profiles.my-profile]\nmodel="gpt-5.6-sol"\n')
        plan=m.plan_install(self.layout)
        self.assertTrue(any('Profiles' in x for x in plan.warnings))
        quiet_execute(plan)
        cfg=tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8'))
        self.assertEqual(cfg['profiles']['my-profile']['model'],'gpt-5.6-sol')

    def test_agent_configuration_has_exact_models_efforts(self):
        for name in m.NEW_AGENTS:
            cfg=tomllib.loads((ROOT/'payload/agents'/(name+'.toml')).read_text(encoding='utf-8'))
            self.assertEqual(cfg['model_reasoning_effort'],'ultra' if name == 'astra_ultra_specialist' else 'xhigh')
            self.assertFalse(cfg['agents']['enabled'])
            self.assertNotIn('approval_policy',cfg)
            if name=='astra_xhigh_verifier':self.assertEqual(cfg['sandbox_mode'],'read-only')
            else:self.assertNotIn('sandbox_mode',cfg)

    def test_skill_links_resolve_in_installed_folder(self):
        import re
        text=(ROOT/'payload/skill/astra-sol-orchestrator/SKILL.md').read_text(encoding='utf-8')
        for ref in re.findall(r'\]\(([^)]+)\)',text):
            if ref.startswith(('https://', '#')):
                continue
            self.assertTrue((ROOT/'payload/skill/astra-sol-orchestrator'/ref.split('#', 1)[0]).is_file(), ref)


class ConfigTests(unittest.TestCase):
    def check(self, source):
        updated=m.edit_config(source,m.BASE_SETTINGS)
        self.assertEqual(m.edit_config(updated,m.BASE_SETTINGS),updated)
        expected=tomllib.loads(source)
        for path,val in m.BASE_SETTINGS.items():m.walk_set(expected,path,val)
        self.assertEqual(tomllib.loads(updated),expected)
        return updated

    def test_no_trailing_newline(self):
        self.check('model = "old"')

    def test_quoted_key_and_table(self):
        self.check('"model"="old"\n["agents"]\n"enabled"=true\n')

    def test_dotted_agents(self):
        self.check('agents.enabled=true\n[windows]\nsandbox="elevated"\n')

    def test_nested_agents_no_parent_header(self):
        self.check('[agents.custom]\ndescription="keep"\n')

    def test_multiline_string_fake_assignments_untouched(self):
        source='developer_instructions = """\nmodel = "not-a-model-setting"\n[agents]\nenabled = false\n"""\n'
        result=self.check(source)
        self.assertEqual(tomllib.loads(result)['developer_instructions'],tomllib.loads(source)['developer_instructions'])

    def test_multiline_literal_string_fake_assignments_untouched(self):
        source="developer_instructions = '''\nmodel = 'not-a-model-setting'\n[agents]\nenabled = false\n'''\n"
        self.check(source)

    def test_multiline_arrays_and_inline_tables_untouched(self):
        self.check('list = [\n"[agents]",\n"model = old",\n]\n[foo]\nbar = { a="x", b=[1,2] }\n')

    def test_array_table_context_not_confused(self):
        source='[[skills.config]]\npath="my-skill"\nenabled=false\n'
        self.check(source)

    def test_agent_inline_table_refused(self):
        with self.assertRaises(m.SafetyError):self.check('agents={enabled=true}\n')

    def test_duplicate_top_value_refused(self):
        with self.assertRaises(m.SafetyError):self.check('model="a"\nmodel="b"\n')

    def test_comments_with_hash_inside_quotes(self):
        result=self.check('model="with#hash" # outside\n')
        self.assertIn('# outside',result)
        self.assertNotIn('with#hash',result)

    def test_empty_document(self):
        self.check('')

    def test_managed_value_multiline_valid_scalar(self):
        self.check('model = """old"""\n[agents]\nenabled=true')

    def test_quoted_key_containing_equals_not_mistaken(self):
        self.check('"custom=key" = "some=value"\n')

    def test_unicode_and_escaped_strings(self):
        self.check('developer_instructions="説明: \\"quoted\\""\n'.replace('\\"','\\"'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
