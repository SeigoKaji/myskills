"""Sol Max -> Astra xhigh migration against actual v2.4.1 output, isolated homes only."""
import contextlib
import hashlib
import io
import json
import re
import unittest
from pathlib import Path
import tomllib
import test_installer as base
from expected_xhigh import OLD_SOL, ASTRA_XHIGH, current_name, assert_role_upgrade, expected_config_bytes

ROOT, m, quiet_execute = base.ROOT, base.m, base.quiet_execute

class XhighUpgradeTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot
    assert_new = base.InstallerTests.assert_new

    def fixture(self, state=True, crlf=False):
        data=json.loads((ROOT/'tests/fixtures/installed-v2.4.1.json').read_text())
        for rel, text in data.items():
            if state or not rel.endswith('.state.json'):
                self.put(rel, '\ufeff'+text.replace('\n','\r\n') if crlf else text)
        return data

    def role(self, name):
        return self.layout.codex/'agents'/f'{name}.toml'

    def config_path(self):
        return self.layout.codex/'config.toml'

    def assert_xhigh(self):
        self.assert_new()
        cfg=tomllib.loads(self.config_path().read_text(encoding='utf-8-sig'))
        self.assertEqual(cfg['model'],'gpt-6.3-astra')
        self.assertEqual(cfg['model_reasoning_effort'],'ultra')
        self.assertEqual(cfg['agents']['default_subagent_model'],'gpt-6.3-astra')
        self.assertEqual(cfg['agents']['default_subagent_reasoning_effort'],'xhigh')
        for name in ASTRA_XHIGH:
            role=tomllib.loads(self.role(name).read_text())
            self.assertEqual((role['model'],role['model_reasoning_effort']),('gpt-6.3-astra','xhigh'))
            self.assertFalse(role['agents']['enabled'])
        for name in OLD_SOL:
            self.assertFalse(self.role(name).exists())

    def test_actual_241_fixture_and_state_signatures(self):
        self.fixture()
        state=json.loads(self.layout.state.read_text())
        self.assertEqual((state['name'],state['version']),(m.NAME,'2.4.1'))
        for rel,sig in state['managed'].items():
            self.assertEqual(m.signature(m.snapshot(self.home/rel)),sig)

    def test_fresh_install_xhigh_and_eight_cap(self):
        quiet_execute(m.plan_install(self.layout));self.assert_xhigh()
        self.assertEqual(tomllib.loads(self.config_path().read_text())['agents'][m.CAP_KEY[-1]],8)

    def test_241_upgrade_updates_models_and_child_effort(self):
        self.fixture();old=self.config_path().read_bytes()
        quiet_execute(m.plan_install(self.layout));self.assert_xhigh()
        self.assertEqual(self.config_path().read_bytes(),expected_config_bytes(old))

    def test_all_role_semantics_preserved_except_intended_delta(self):
        data=self.fixture()
        quiet_execute(m.plan_install(self.layout))
        for name in OLD_SOL+('astra_ultra_specialist',):
            old = tomllib.loads(data[f'.codex/agents/{name}.toml'])
            actual = tomllib.loads(self.role(current_name(name)).read_text())
            assert_role_upgrade(self, old, actual)

    def test_astra_preserves_runtime_contract_while_updating_model_and_prompt(self):
        self.fixture();old=tomllib.loads(self.role('astra_ultra_specialist').read_text())
        quiet_execute(m.plan_install(self.layout))
        actual = tomllib.loads(self.role('astra_ultra_specialist').read_text())
        assert_role_upgrade(self, old, actual)

    def test_backup_keeps_all_four_original_roles_and_config(self):
        self.fixture();old={name:self.role(name).read_bytes() for name in OLD_SOL}
        cfg=self.config_path().read_bytes();ident=quiet_execute(m.plan_install(self.layout))
        journal=json.loads((self.layout.backups/ident/'journal.json').read_text())
        entries={e['path']:e for e in journal['entries']}
        self.assertEqual(m.contents(entries['.codex/config.toml']['before']),cfg)
        for name in OLD_SOL:
            e=entries[f'.codex/agents/{name}.toml']
            self.assertEqual(m.contents(e['before']),old[name]);self.assertEqual(e['after']['kind'],'absent')

    def test_dry_run_has_zero_filesystem_mutations(self):
        self.fixture();before=m.snapshot(self.home)
        quiet_execute(m.plan_install(self.layout),dry_run=True)
        self.assertEqual(m.snapshot(self.home),before)

    def test_repeat_is_noop_and_stays_xhigh(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));before=m.snapshot(self.home)
        for _ in range(3):self.assertEqual(m.plan_install(self.layout).changes,[])
        self.assertEqual(before,m.snapshot(self.home));self.assert_xhigh()

    def test_241_without_state_recognized_by_release_hashes(self):
        self.fixture(state=False);quiet_execute(m.plan_install(self.layout));self.assert_xhigh()

    def test_241_crlf_bom_without_state_upgrades(self):
        self.fixture(state=False,crlf=True);quiet_execute(m.plan_install(self.layout));self.assert_xhigh()
        cfg=self.config_path().read_bytes()
        self.assertTrue(cfg.startswith(b'\xef\xbb\xbf'))
        self.assertNotIn(b'\n',cfg.replace(b'\r\n',b''))

    def test_lower_cap_auth_windows_and_mcp_untouched(self):
        self.fixture();p=self.config_path()
        text=m.edit_config(p.read_text(),{m.CAP_KEY:3})
        text+='\n[windows]\nsandbox="elevated"\n[mcp_servers.private]\ncommand="keep"\n'
        p.write_text(text);self.put('.codex/auth.json','{"sample":"untouched"}')
        before=p.read_bytes();auth=(self.layout.codex/'auth.json').read_bytes()
        quiet_execute(m.plan_install(self.layout))
        self.assertEqual(p.read_bytes(),expected_config_bytes(before))
        self.assertEqual((self.layout.codex/'auth.json').read_bytes(),auth)

    def test_changed_each_old_role_stops_without_mutation(self):
        self.fixture()
        for name in OLD_SOL:
            with self.subTest(name=name):
                p=self.role(name);old=p.read_bytes();p.write_bytes(old+b'\n# personal\n');before=m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):m.plan_install(self.layout)
                self.assertEqual(before,m.snapshot(self.home));p.write_bytes(old)

    def test_explicit_replace_is_backed_up_and_restorable(self):
        self.fixture();p=self.role('sol_max_worker');p.write_bytes(p.read_bytes()+b'\n# personal\n')
        before=self.active_snapshot();ident=quiet_execute(m.plan_install(self.layout,True));self.assert_xhigh()
        quiet_execute(m.plan_restore(self.layout,ident));self.assertEqual(before,self.active_snapshot())

    def test_old_manual_config_registration_is_not_overwritten(self):
        self.fixture();p=self.config_path();p.write_text(p.read_text()+'\n[agents.sol_max_worker]\nconfig_file="private.toml"\n')
        before=m.snapshot(self.home)
        with self.assertRaisesRegex(m.SafetyError,'Manual role registration'):m.plan_install(self.layout,True)
        self.assertEqual(before,m.snapshot(self.home))

    def test_old_role_name_in_project_path_is_preserved_not_blocked(self):
        self.fixture();p=self.config_path()
        text="\n[projects.'C:\\Users\\test.user\\Downloads\\sol_max_worker']\ntrust_level='trusted'\n"
        p.write_text(p.read_text()+text);before=p.read_bytes()
        quiet_execute(m.plan_install(self.layout));self.assertEqual(p.read_bytes(),expected_config_bytes(before))

    def test_old_role_in_unmanaged_instruction_blocks_with_key_only(self):
        self.fixture();p=self.config_path()
        p.write_text('developer_instructions="SECRET_STRING use sol_max_worker"\n'+p.read_text())
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError) as caught:m.plan_install(self.layout)
        self.assertIn('developer_instructions',str(caught.exception));self.assertNotIn('SECRET_STRING',str(caught.exception))
        self.assertEqual(before,m.snapshot(self.home))

    def test_restore_returns_exact_241_active_state(self):
        self.fixture();before=self.active_snapshot();ident=quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_restore(self.layout,ident));self.assertEqual(before,self.active_snapshot())
        self.assertEqual(json.loads(self.layout.state.read_text())['version'],'2.4.1')

    def test_rollback_at_every_apply_step(self):
        self.fixture();before=self.active_snapshot()
        for step in range(1,len(m.plan_install(self.layout).changes)+1):
            with self.subTest(step=step):
                with self.assertRaises(m.SafetyError):quiet_execute(m.plan_install(self.layout),fail_after=step)
                self.assertEqual(before,self.active_snapshot())

    def test_uninstall_does_not_reactivate_max_roles(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));quiet_execute(m.plan_uninstall(self.layout))
        for name in OLD_SOL+ASTRA_XHIGH+('astra_ultra_specialist',):self.assertFalse(self.role(name).exists())
        self.assertFalse(self.layout.skill.exists())

    def test_uninstall_preserves_later_user_effort_edit(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));p=self.config_path()
        p.write_text(m.edit_config(p.read_text(),{('agents','default_subagent_reasoning_effort'):'max'}))
        quiet_execute(m.plan_uninstall(self.layout))
        self.assertEqual(tomllib.loads(p.read_text())['agents']['default_subagent_reasoning_effort'],'max')

    def test_new_uninstaller_can_remove_recorded_241_before_upgrade(self):
        self.fixture();quiet_execute(m.plan_uninstall(self.layout))
        for name in OLD_SOL+('astra_ultra_specialist',):self.assertFalse(self.role(name).exists())
        self.assertFalse(self.layout.state.exists())

    def test_status_all_four_xhigh_and_astra_ultra(self):
        self.fixture();quiet_execute(m.plan_install(self.layout));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(m.status(self.layout),0)
        for name in ASTRA_XHIGH:self.assertIn(f'ROLE {name}: gpt-6.3-astra / xhigh',out.getvalue())
        self.assertIn('ROLE astra_ultra_specialist: gpt-6.3-astra / ultra',out.getvalue())

    def test_live_payload_has_no_max_effort_or_role_names(self):
        for p in (ROOT/'payload').rglob('*'):
            if not p.is_file():continue
            text=p.read_text()
            for name in OLD_SOL:self.assertNotIn(name,text)
            self.assertNotRegex(text,r'(?i)\bSol Max\b|推論設定はmax|Solのmax')
            self.assertNotIn('model_reasoning_effort = "max"',text)
            self.assertNotIn('default_subagent_reasoning_effort = "max"',text)
            self.assertNotIn('luna',text.lower())

    def test_references_resolve_and_readonly_stays_readonly(self):
        m.load_package()
        for p in (ROOT/'payload').rglob('*'):
            if p.is_file():
                for name in re.findall(r'\bastra_xhigh_[a-z_]+\b',p.read_text()):self.assertIn(name,ASTRA_XHIGH)
        role=tomllib.loads((ROOT/'payload/agents/astra_xhigh_verifier.toml').read_text())
        self.assertEqual(role['sandbox_mode'],'read-only')

    def test_readme_contains_install_and_removal_prompts(self):
        text=(ROOT/'README.md').read_text()
        self.assertIn('Codexへ貼り付ける導入プロンプト',text)
        self.assertIn('Codexへ貼り付ける撤去・復元プロンプト',text)
        self.assertIn('Astra Ultra',text);self.assertIn('xhigh',text)

if __name__=='__main__':unittest.main()
