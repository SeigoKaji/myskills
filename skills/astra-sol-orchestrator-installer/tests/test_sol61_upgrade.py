"""Migration from older execution roles to Astra. Fixtures are actual previous installs.

Offline tests only: no Codex/model calls and no edits to the real user home.
"""
from __future__ import annotations
import contextlib
import hashlib
import io
import json
import re
import unittest
from unittest.mock import patch
import tomllib
import test_installer as base
from expected_xhigh import assert_role_upgrade

ROOT, m, quiet_execute = base.ROOT, base.m, base.quiet_execute
RETIRED = ('luna_max_worker', 'luna_max_verifier', 'astra_low_specialist', 'astra_max_specialist')
ASTRA_XHIGH = ('astra_xhigh_worker', 'astra_xhigh_verifier', 'astra_xhigh_implementation_specialist', 'astra_xhigh_design_specialist')

class Sol61UpgradeTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot
    assert_new = base.InstallerTests.assert_new

    def fixture(self, version='2.2.0', state=True):
        data = json.loads((ROOT/f'tests/fixtures/installed-v{version}.json').read_text(encoding='utf-8'))
        for rel, text in data.items():
            if state or not rel.endswith('.state.json'):
                self.put(rel, text)
        return data

    def role(self, name):
        return self.layout.codex/'agents'/f'{name}.toml'

    def config(self):
        return tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8-sig'))

    def assert_astra(self):
        self.assert_new()
        self.assertEqual(self.config()['model'],'gpt-6.3-astra')
        self.assertEqual(self.config()['model_reasoning_effort'],'ultra')
        self.assertEqual(self.config()['agents']['default_subagent_model'],'gpt-6.3-astra')
        self.assertEqual(self.config()['agents']['default_subagent_reasoning_effort'],'xhigh')
        self.assertEqual(set(m.NEW_AGENTS),set(ASTRA_XHIGH)|{'astra_ultra_specialist'})
        for name in ASTRA_XHIGH:
            cfg = tomllib.loads(self.role(name).read_text(encoding='utf-8'))
            self.assertEqual(cfg['model'],'gpt-6.3-astra')
            self.assertEqual(cfg['model_reasoning_effort'],'xhigh')
            self.assertFalse(cfg['agents']['enabled'])
        for name in RETIRED:
            self.assertFalse(self.role(name).exists())
        self.assertEqual(json.loads(self.layout.state.read_text(encoding='utf-8'))['version'],m.VERSION)

    def test_fresh_install_has_five_roles_and_astra_default(self):
        quiet_execute(m.plan_install(self.layout));self.assert_astra()
        self.assertEqual(self.config()['agents'][m.CAP_KEY[-1]],8)

    def test_v220_upgrade_changes_only_managed_model_and_effort_settings(self):
        self.fixture(); before=self.config()
        quiet_execute(m.plan_install(self.layout)); self.assert_astra()
        expected = before
        expected['model'] = 'gpt-6.3-astra'
        expected['agents']['default_subagent_model'] = 'gpt-6.3-astra'
        expected['agents']['default_subagent_reasoning_effort'] = 'xhigh'
        self.assertEqual(expected,self.config())

    def test_astra_specialist_upgrades_model_and_prompt_preserving_permissions(self):
        self.fixture()
        old=tomllib.loads(self.role('astra_ultra_specialist').read_text(encoding='utf-8'))
        quiet_execute(m.plan_install(self.layout))
        new=tomllib.loads(self.role('astra_ultra_specialist').read_text(encoding='utf-8'))
        assert_role_upgrade(self, old, new)

    def test_four_retired_roles_are_backed_up_before_removal(self):
        self.fixture(); old={n:self.role(n).read_bytes() for n in RETIRED}
        ident=quiet_execute(m.plan_install(self.layout))
        journal=json.loads((self.layout.backups/ident/'journal.json').read_text(encoding='utf-8'))
        entries={e['path']:e for e in journal['entries']}
        for name in RETIRED:
            ent=entries[f'.codex/agents/{name}.toml']
            self.assertEqual(ent['after']['kind'],'absent')
            self.assertEqual(m.contents(ent['before']),old[name])
        for name in ASTRA_XHIGH:
            self.assertEqual(entries[f'.codex/agents/{name}.toml']['before']['kind'],'absent')

    def test_upgrade_dry_run_creates_nothing(self):
        self.fixture(); before=m.snapshot(self.home)
        plan=m.plan_install(self.layout)
        for name in RETIRED:
            self.assertTrue(any(c.path==self.role(name) and c.after['kind']=='absent' for c in plan.changes))
        for name in ASTRA_XHIGH:
            self.assertTrue(any(c.path==self.role(name) and c.before['kind']=='absent' for c in plan.changes))
        quiet_execute(plan,dry_run=True); self.assertEqual(before,m.snapshot(self.home))

    def test_repeat_upgrade_is_noop(self):
        self.fixture(); quiet_execute(m.plan_install(self.layout)); before=m.snapshot(self.home)
        for _ in range(3):
            self.assertEqual(m.plan_install(self.layout).changes,[])
            quiet_execute(m.plan_install(self.layout))
        self.assertEqual(before,m.snapshot(self.home))

    def test_v220_without_state_recognized_by_release_hashes(self):
        self.fixture(state=False);quiet_execute(m.plan_install(self.layout));self.assert_astra()

    def test_v211_without_state_still_recognized_and_terra_removed(self):
        self.fixture('2.1.1',state=False);quiet_execute(m.plan_install(self.layout));self.assert_astra()
        self.assertFalse(self.role('terra_ultra_specialist').exists())

    def test_v220_missing_state_personal_four_preserved(self):
        self.fixture(state=False);p=self.layout.codex/'config.toml'
        p.write_text(m.edit_config(p.read_text(),{m.CAP_KEY:4}),encoding='utf-8')
        quiet_execute(m.plan_install(self.layout));self.assertEqual(self.config()['agents'][m.CAP_KEY[-1]],4)

    def test_existing_personal_cap_and_other_settings_unchanged(self):
        self.fixture(); p=self.layout.codex/'config.toml'
        s=m.edit_config(p.read_text(),{m.CAP_KEY:3})
        s+='\n[windows]\nsandbox="elevated"\n[mcp_servers.private]\ncommand="keep-me"\n'
        p.write_text(s,encoding='utf-8');expected=self.config()
        expected['model']='gpt-6.3-astra'
        expected['agents']['default_subagent_model']='gpt-6.3-astra';expected['agents']['default_subagent_reasoning_effort']='xhigh'
        quiet_execute(m.plan_install(self.layout));self.assertEqual(expected,self.config())

    def test_other_personal_luna_terra_and_astra_agents_untouched(self):
        self.fixture()
        paths=[self.put(f'.codex/agents/my_{name}.toml',f'name="my_{name}"\nmodel="{model}"\n')
               for name,model in [('luna','gpt-5.6-luna'),('terra','gpt-5.6-terra'),('astra','gpt-6-astra')]]
        old={p:p.read_bytes() for p in paths}
        quiet_execute(m.plan_install(self.layout))
        for p,b in old.items(): self.assertEqual(b,p.read_bytes())

    def test_modified_each_retired_role_stops_before_writes(self):
        self.fixture()
        for name in RETIRED:
            with self.subTest(role=name):
                p=self.role(name);old=p.read_bytes();p.write_bytes(old+b'\n# personal\n')
                before=m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
                self.assertEqual(before,m.snapshot(self.home));p.write_bytes(old)

    def test_modified_retired_role_explicit_replace_is_restorable(self):
        self.fixture();p=self.role('astra_low_specialist')
        p.write_bytes(p.read_bytes()+b'\n# personal note\n');before=self.active_snapshot()
        ident=quiet_execute(m.plan_install(self.layout,replace_modified=True));self.assert_astra()
        quiet_execute(m.plan_restore(self.layout,ident));self.assertEqual(before,self.active_snapshot())

    def test_unrelated_new_role_collision_never_force_overwritten(self):
        self.fixture();self.put('.codex/agents/astra_xhigh_worker.toml','name="unrelated"\n')
        before=m.snapshot(self.home)
        for force in (False,True):
            with self.assertRaises(m.SafetyError):m.plan_install(self.layout,force)
        self.assertEqual(before,m.snapshot(self.home))

    def test_unrelated_retired_role_collision_never_force_deleted(self):
        self.put('.codex/agents/astra_low_specialist.toml','name="unrelated"\n')
        for force in (False,True):
            with self.assertRaises(m.SafetyError):m.plan_install(self.layout,force)

    def test_old_manual_role_registration_stops_before_writes(self):
        self.fixture();p=self.layout.codex/'config.toml'
        p.write_text(p.read_text()+'\n[agents.luna_max_worker]\nconfig_file="custom.toml"\n',encoding='utf-8')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout,True)
        self.assertEqual(before,m.snapshot(self.home))

    def test_unmanaged_old_routing_stops_before_writes(self):
        self.fixture();p=self.layout.codex/'AGENTS.md'
        p.write_text('Use astra_max_specialist for everything.\n'+p.read_text(),encoding='utf-8')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout,True)
        self.assertEqual(before,m.snapshot(self.home))

    def test_active_override_updates_and_unrelated_guidance_remains(self):
        self.fixture();p=self.layout.codex/'AGENTS.md';old=p.read_text()
        self.put('.codex/AGENTS.override.md','my override\n\n'+old)
        p.write_text('my regular guidance\n\n'+old,encoding='utf-8')
        quiet_execute(m.plan_install(self.layout))
        self.assertIn('my regular guidance',p.read_text())
        text=(self.layout.codex/'AGENTS.override.md').read_text()
        self.assertIn('my override',text);self.assertIn('astra_xhigh_worker',text)
        for name in RETIRED:self.assertNotIn(name,text)

    def test_status_reports_all_actual_model_roles(self):
        self.fixture()
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(m.status(self.layout),1)
        quiet_execute(m.plan_install(self.layout));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(m.status(self.layout),0)
        for name in ASTRA_XHIGH:self.assertIn(f'ROLE {name}: gpt-6.3-astra / xhigh',out.getvalue())
        self.assertIn('ROLE astra_ultra_specialist: gpt-6.3-astra / ultra',out.getvalue())
        self.assertIn(f'Installed package version: {m.VERSION}',out.getvalue())

    def test_rollback_after_every_migration_change(self):
        self.fixture();before=self.active_snapshot()
        count=len(m.plan_install(self.layout).changes)
        for step in range(1,count+1):
            with self.subTest(step=step):
                with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout),fail_after=step)
                self.assertEqual(before,self.active_snapshot())

    def test_partial_new_specialist_write_rolls_back_all_roles(self):
        self.fixture();before=self.active_snapshot();real=m.apply_snapshot
        def fail(path,snap,layout,created):
            real(path,snap,layout,created)
            if path==self.role('astra_xhigh_implementation_specialist') and snap['kind']=='file':
                raise OSError('injected partial role write')
        with patch.object(m,'apply_snapshot',side_effect=fail):
            with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout))
        self.assertEqual(before,self.active_snapshot())

    def test_explicit_restore_returns_to_exact_220_state(self):
        self.fixture();before=self.active_snapshot()
        ident=quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_restore(self.layout,ident));self.assertEqual(before,self.active_snapshot())
        self.assertEqual(json.loads(self.layout.previous_state.read_text())['version'],'2.2.0')

    def test_uninstall_after_upgrade_does_not_resurrect_retired_roles(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));quiet_execute(m.plan_uninstall(self.layout))
        for name in m.ALL_AGENTS:self.assertFalse(self.role(name).exists())
        self.assertFalse(self.layout.state.exists());self.assertTrue(self.layout.backups.exists())

    def test_new_uninstaller_can_remove_old_state_owned_roles_before_upgrade(self):
        self.fixture();quiet_execute(m.plan_uninstall(self.layout))
        for name in RETIRED+('astra_ultra_specialist',):self.assertFalse(self.role(name).exists())
        self.assertFalse(self.layout.state.exists())

    def test_new_uninstaller_still_handles_211_terra_before_upgrade(self):
        self.fixture('2.1.1');quiet_execute(m.plan_uninstall(self.layout))
        self.assertFalse(self.role('terra_ultra_specialist').exists())
        self.assertFalse(self.layout.state.exists())

    def test_uninstall_protects_later_manual_edit(self):
        self.fixture();p=self.role('luna_max_worker');p.write_bytes(p.read_bytes()+b'\n# note\n')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_uninstall(self.layout)
        self.assertEqual(before,m.snapshot(self.home))

    def test_orphan_new_role_without_state_is_not_silently_uninstalled(self):
        self.put('.codex/agents/astra_xhigh_worker.toml',(ROOT/'payload/agents/astra_xhigh_worker.toml').read_bytes())
        with self.assertRaises(m.SafetyError):m.plan_uninstall(self.layout)

    def test_active_payload_has_no_retired_model_or_role_calls(self):
        for p in (ROOT/'payload').rglob('*'):
            if p.is_file():
                text=p.read_text(encoding='utf-8')
                with self.subTest(path=p.name):
                    for term in RETIRED+('gpt-5.6-', 'gpt-6-luna', 'gpt-6-sol', 'terra_ultra_specialist'):
                        self.assertNotIn(term,text)
        self.assertEqual(set(m.OLD_ONLY)&set(m.NEW_AGENTS),set())

    def test_all_active_role_references_resolve(self):
        pattern=r'\b(?:sol|astra|luna|terra)_(?:max|ultra|low|xhigh)_(?:[a-z]+_)*(?:worker|verifier|specialist)\b'
        for p in (ROOT/'payload').rglob('*'):
            if p.is_file():
                for name in re.findall(pattern,p.read_text(encoding='utf-8')):
                    self.assertIn(name,m.NEW_AGENTS)

    def test_windows_and_wsl_launchers_and_probe_are_byte_identical(self):
        hashes=json.loads((ROOT/'tests/fixtures/unchanged-v2.2.0-launchers.sha256.json').read_text())
        for rel,digest in hashes.items():
            self.assertEqual(hashlib.sha256((ROOT/rel).read_bytes()).hexdigest(),digest)

    def test_fixture_really_contains_v220_and_original_models(self):
        data=json.loads((ROOT/'tests/fixtures/installed-v2.2.0.json').read_text())
        self.assertEqual(json.loads(data['.codex/astra-luna-orchestrator.state.json'])['version'],'2.2.0')
        self.assertEqual(tomllib.loads(data['.codex/agents/astra_low_specialist.toml'])['model_reasoning_effort'],'low')
        self.assertEqual(tomllib.loads(data['.codex/agents/luna_max_worker.toml'])['model'],'gpt-5.6-luna')

    def test_role_prompts_are_distinct_and_verifier_keeps_readonly(self):
        roles={n:tomllib.loads((ROOT/f'payload/agents/{n}.toml').read_text()) for n in ASTRA_XHIGH}
        self.assertEqual(len({d['developer_instructions'] for d in roles.values()}),4)
        for name,cfg in roles.items():
            self.assertNotIn('approval_policy',cfg)
            if name=='astra_xhigh_verifier':self.assertEqual(cfg['sandbox_mode'],'read-only')
            else:self.assertNotIn('sandbox_mode',cfg)

    def test_model_guard_rejects_drift_even_with_rehashed_payload(self):
        # Mock only the parsed agent model; real files and manifests remain untouched.
        real=m.tomllib.loads
        def altered(text,*args,**kwargs):
            obj=real(text,*args,**kwargs)
            if obj.get('name')=='astra_xhigh_worker':obj['model']='gpt-6-sol'
            return obj
        before=m.snapshot(self.home)
        with patch.object(m.tomllib,'loads',side_effect=altered):
            with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
        self.assertEqual(before,m.snapshot(self.home))

    def test_all_roles_are_routable_from_skill(self):
        skill = (ROOT/'payload/skill/astra-sol-orchestrator/SKILL.md').read_text()
        for name in (*ASTRA_XHIGH, 'astra_ultra_specialist'):
            self.assertIn(name, skill)

if __name__=='__main__':unittest.main(verbosity=2)
