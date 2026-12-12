"""Rename-only release tests, using files installed by the actual v2.3.0 package.

Temporary homes only. No network/model calls, no real account configuration.
"""
from __future__ import annotations
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch
import tomllib
import test_installer as base
from expected_xhigh import OLD_SOL, ASTRA_XHIGH, current_name, assert_role_upgrade, expected_config_bytes

m, ROOT, quiet_execute = base.m, base.ROOT, base.quiet_execute

class NamespaceUpgradeTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot
    assert_new = base.InstallerTests.assert_new

    def fixture(self, state=True):
        data = json.loads((ROOT/'tests/fixtures/installed-v2.3.0.json').read_text(encoding='utf-8'))
        for rel, text in data.items():
            if state or not rel.endswith('.state.json'):
                self.put(rel, text)
        return data

    def config(self):
        return self.layout.codex/'config.toml'

    def assert_renamed(self):
        self.assert_new()
        self.assertEqual(m.NAME, 'astra-sol-orchestrator')
        self.assertFalse(self.layout.previous_skill.exists())
        self.assertFalse(self.layout.previous_state.exists())
        state=json.loads(self.layout.state.read_text(encoding='utf-8'))
        self.assertEqual(state['name'], m.NAME)
        self.assertEqual(state['version'], m.VERSION)
        self.assertNotIn('luna', json.dumps(state).lower())
        self.assertEqual(self.layout.backups.name, m.NAME)
        for path in (self.layout.skill, self.layout.codex/'agents'):
            for p in path.rglob('*'):
                if p.is_file():
                    self.assertNotIn('luna', p.name.lower())
                    self.assertNotIn('luna', p.read_text(encoding='utf-8').lower())
        for p in (self.layout.codex/'AGENTS.md', self.layout.codex/'AGENTS.override.md'):
            if p.exists():self.assertNotIn('luna',p.read_text(encoding='utf-8').lower())
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(m.status(self.layout),0)

    def test_fresh_install_all_active_names_are_new(self):
        quiet_execute(m.plan_install(self.layout));self.assert_renamed()
        self.assertEqual({p.name for p in self.layout.skill.parent.iterdir()},{m.NAME})

    def test_fixture_is_real_v230_and_state_matches_files(self):
        self.fixture()
        state=json.loads(self.layout.previous_state.read_text())
        self.assertEqual(state['name'],m.PREVIOUS)
        self.assertEqual(state['version'],'2.3.0')
        for rel,digest in state['managed'].items():
            self.assertEqual(m.signature(m.snapshot(self.home/rel)),digest)

    def test_v230_upgrade_keeps_unrelated_fields_and_applies_xhigh_delta(self):
        self.fixture()
        config_before = self.config().read_bytes()
        old = {n: tomllib.loads((self.layout.codex/'agents'/f'{n}.toml').read_text()) for n in OLD_SOL + ('astra_ultra_specialist',)}
        quiet_execute(m.plan_install(self.layout)); self.assert_renamed()
        self.assertEqual(self.config().read_bytes(), expected_config_bytes(config_before))
        for old_name, cfg in old.items():
            target = self.layout.codex/'agents'/f'{current_name(old_name)}.toml'
            assert_role_upgrade(self, cfg, tomllib.loads(target.read_text()))
        for n in OLD_SOL:
            self.assertFalse((self.layout.codex/'agents'/f'{n}.toml').exists())

    def test_dryrun_includes_name_move_but_makes_no_changes(self):
        self.fixture();before=m.snapshot(self.home)
        plan=m.plan_install(self.layout)
        changes={c.path:c for c in plan.changes}
        for p in (self.layout.previous_skill,self.layout.previous_state):
            self.assertEqual(changes[p].after['kind'],'absent')
        for p in (self.layout.skill,self.layout.state):
            self.assertEqual(changes[p].before['kind'],'absent')
        quiet_execute(plan,dry_run=True)
        self.assertEqual(before,m.snapshot(self.home))

    def test_missing_state_unmodified_v230_is_recognized_by_hashes(self):
        self.fixture(state=False);quiet_execute(m.plan_install(self.layout));self.assert_renamed()

    def test_crlf_and_bom_v230_recognized_without_state(self):
        data=self.fixture(state=False)
        for rel,text in data.items():
            if not rel.endswith('.state.json'):
                self.put(rel,'\ufeff'+text.replace('\n','\r\n'))
        quiet_execute(m.plan_install(self.layout));self.assert_renamed()

    def test_new_state_and_previous_state_coexistence_stops(self):
        self.fixture()
        self.put(self.layout.relative(self.layout.state),self.layout.previous_state.read_bytes())
        before=m.snapshot(self.home)
        for force in (False,True):
            with self.assertRaises(m.SafetyError):m.plan_install(self.layout,force)
        self.assertEqual(before,m.snapshot(self.home))

    def test_previous_state_wrong_name_stops(self):
        self.fixture();d=json.loads(self.layout.previous_state.read_text());d['name']='another-package'
        self.layout.previous_state.write_text(json.dumps(d),encoding='utf-8')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
        self.assertEqual(before,m.snapshot(self.home))

    def test_previous_state_wrong_codex_home_stops(self):
        self.fixture();d=json.loads(self.layout.previous_state.read_text());d['codex_home_relative']='other-home'
        self.layout.previous_state.write_text(json.dumps(d),encoding='utf-8')
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)

    def test_user_cap_and_other_settings_preserved_exactly(self):
        self.fixture()
        s=m.edit_config(self.config().read_text(),{m.CAP_KEY:3})
        s+='\n[windows]\nsandbox="elevated"\n[mcp_servers.local]\ncommand="keep"\n'
        self.config().write_text(s,encoding='utf-8');before=self.config().read_bytes()
        quiet_execute(m.plan_install(self.layout));self.assert_renamed()
        self.assertEqual(expected_config_bytes(before),self.config().read_bytes())

    def test_repeat_rename_is_noop(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));before=m.snapshot(self.home)
        for _ in range(3):self.assertEqual(m.plan_install(self.layout).changes,[])
        self.assertEqual(before,m.snapshot(self.home))

    def test_personal_notes_in_old_skill_stop_without_partial_changes(self):
        self.fixture();self.put(self.layout.relative(self.layout.previous_skill/'notes.txt'),'private notes')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
        self.assertEqual(before,m.snapshot(self.home))

    def test_explicit_replace_of_old_skill_can_restore_notes(self):
        self.fixture();self.put(self.layout.relative(self.layout.previous_skill/'notes.txt'),'private notes')
        before=self.active_snapshot()
        ident=quiet_execute(m.plan_install(self.layout,True));self.assert_renamed()
        quiet_execute(m.plan_restore(self.layout,ident));self.assertEqual(before,self.active_snapshot())

    def test_unrelated_new_name_collision_is_not_force_overwritten(self):
        self.fixture();self.put(self.layout.relative(self.layout.skill/'SKILL.md'),'---\nname: unrelated\n---\n')
        for force in (False,True):
            with self.assertRaises(m.SafetyError):m.plan_install(self.layout,force)

    def test_old_manual_skill_path_stops_instead_of_silent_global_replacement(self):
        self.fixture();self.config().write_text(self.config().read_text()+'\n[[skills.config]]\npath="/tmp/'+m.PREVIOUS+'"\nenabled=false\n')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
        self.assertEqual(before,m.snapshot(self.home))

    def test_old_guidance_outside_block_stops(self):
        self.fixture();p=self.layout.codex/'AGENTS.md'
        p.write_text(p.read_text()+'\nAlways use $'+m.PREVIOUS+'\n')
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout)

    def test_old_blocks_removed_from_both_guidance_files(self):
        self.fixture();p=self.layout.codex/'AGENTS.md';text=p.read_text()
        p.write_text('Keep regular guidance.\n\n'+text)
        q=self.put('.codex/AGENTS.override.md','Keep override.\n\n'+text)
        quiet_execute(m.plan_install(self.layout));self.assert_renamed()
        self.assertIn('Keep regular guidance.',p.read_text());self.assertIn('Keep override.',q.read_text())
        self.assertNotIn('managed block',p.read_text());self.assertIn('$'+m.NAME,q.read_text())

    def test_rollback_after_every_name_migration_change(self):
        self.fixture();before=self.active_snapshot();count=len(m.plan_install(self.layout).changes)
        for step in range(1,count+1):
            with self.subTest(step=step):
                with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout),fail_after=step)
                self.assertEqual(before,self.active_snapshot())
                for name in (m.NAME,m.PREVIOUS):self.assertFalse((self.layout.codex/f'.{name}.install.lock').exists())

    def test_restore_rename_transaction_returns_exact_previous_name_and_config(self):
        self.fixture();before=self.active_snapshot()
        ident=quiet_execute(m.plan_install(self.layout));self.assert_renamed()
        journal=json.loads((self.layout.backups/ident/'journal.json').read_text())
        self.assertEqual(journal['name'],m.NAME)
        quiet_execute(m.plan_restore(self.layout,ident))
        self.assertEqual(before,self.active_snapshot())
        self.assertFalse(self.layout.state.exists());self.assertFalse(self.layout.skill.exists())
        self.assertTrue(self.layout.previous_state.exists())
        quiet_execute(m.plan_install(self.layout));self.assert_renamed()

    def test_uninstall_does_not_reactivate_previous_name(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));quiet_execute(m.plan_uninstall(self.layout))
        for p in (self.layout.state,self.layout.skill,self.layout.previous_skill,self.layout.previous_state):
            self.assertFalse(p.exists())
        for name in m.ALL_AGENTS:self.assertFalse((self.layout.codex/'agents'/f'{name}.toml').exists())
        self.assertTrue(self.layout.backups.exists())

    def test_old_archives_untouched_and_new_journal_only_under_new_name(self):
        self.fixture()
        archive=self.put(f'.codex/backups/{m.PREVIOUS}/saved.txt','do not rename or rewrite')
        ident=quiet_execute(m.plan_install(self.layout))
        self.assertEqual(archive.read_text(),'do not rename or rewrite')
        self.assertTrue((self.layout.backups/ident/'journal.json').is_file())
        self.assertEqual({p.name for p in archive.parent.iterdir()},{'saved.txt'})

    def test_previous_lock_prevents_migration_and_is_not_deleted(self):
        self.fixture();lock=self.layout.codex/f'.{m.PREVIOUS}.install.lock';lock.mkdir(mode=0o700)
        before=self.active_snapshot()
        with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout))
        self.assertEqual(before,self.active_snapshot());self.assertTrue(lock.exists())
        self.assertFalse((self.layout.codex/f'.{m.NAME}.install.lock').exists())

    def test_second_lock_failure_releases_only_our_new_lock(self):
        self.fixture();previous=self.layout.codex/f'.{m.PREVIOUS}.install.lock';real=Path.mkdir
        def injected(path,*args,**kwargs):
            if path==previous:raise FileExistsError('simulated other installer')
            return real(path,*args,**kwargs)
        before=self.active_snapshot()
        with patch.object(Path,'mkdir',injected):
            with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout))
        self.assertEqual(before,self.active_snapshot())
        self.assertFalse((self.layout.codex/f'.{m.NAME}.install.lock').exists())

    def test_status_rejects_previous_name_then_shows_only_new_active_name(self):
        self.fixture();out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(m.status(self.layout),1)
        self.assertIn('2.3.0 (previous namespace)',out.getvalue())
        quiet_execute(m.plan_install(self.layout));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(m.status(self.layout),0)
        self.assertNotIn('luna',out.getvalue().lower());self.assertIn(m.NAME,out.getvalue())

    def test_active_payload_paths_and_text_contain_no_luna(self):
        for p in (ROOT/'payload').rglob('*'):
            self.assertNotIn('luna',p.relative_to(ROOT/'payload').as_posix().lower())
            if p.is_file():self.assertNotIn('luna',p.read_text(encoding='utf-8').lower())
        text=(ROOT/'payload/skill'/m.NAME/'SKILL.md').read_text()
        self.assertRegex(text, r'(?m)^name: astra-sol-orchestrator$')
        text=(ROOT/'payload/skill'/m.NAME/'agents/openai.yaml').read_text()
        self.assertIn('$'+m.NAME,text)

    def test_role_changes_from_v230_preserve_permissions_and_child_settings(self):
        data=json.loads((ROOT/'tests/fixtures/installed-v2.3.0.json').read_text())
        for name in OLD_SOL + ('astra_ultra_specialist',):
            old=tomllib.loads(data[f'.codex/agents/{name}.toml'])
            current = tomllib.loads((ROOT/f'payload/agents/{current_name(name)}.toml').read_text())
            assert_role_upgrade(self, old, current)

    def test_old_archive_cannot_be_overlaid_on_new_active_namespace(self):
        self.fixture();ident='20260930T000000000000Z-12345678'
        self.put(f'.codex/backups/{m.PREVIOUS}/{ident}/journal.json','{}')
        quiet_execute(m.plan_install(self.layout));before=self.active_snapshot()
        with self.assertRaisesRegex(m.SafetyError,'pre-rename archive'):m.plan_restore(self.layout,ident)
        self.assertEqual(before,self.active_snapshot())

    def test_old_archive_lookup_works_when_old_namespace_is_active(self):
        self.fixture();ident='20260930T000000000000Z-12345678'
        journal={'schema':1,'name':m.PREVIOUS,'version':'2.3.0','home':str(self.home),
                 'codex_home_relative':self.layout.relative(self.layout.codex),'status':'rolled_back'}
        self.put(f'.codex/backups/{m.PREVIOUS}/{ident}/journal.json',json.dumps(journal))
        self.assertEqual(m.plan_restore(self.layout,ident).changes,[])

    def test_ambiguous_backup_id_rejected(self):
        self.fixture();ident='20260930T000000000000Z-12345678'
        for name in (m.NAME,m.PREVIOUS):self.put(f'.codex/backups/{name}/{ident}/journal.json','{}')
        with self.assertRaisesRegex(m.SafetyError,'ambiguous'):m.plan_restore(self.layout,ident)

if __name__=='__main__':unittest.main(verbosity=2)
