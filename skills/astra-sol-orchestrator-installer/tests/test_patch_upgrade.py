"""Upgrade using files produced by the actual v2.1.0 installer."""
import contextlib
import io
import json
import unittest
import tomllib
import test_installer as base
ROOT,m,quiet_execute=base.ROOT,base.m,base.quiet_execute

class PatchUpgradeTests(unittest.TestCase):
    setUp=base.InstallerTests.setUp
    tearDown=base.InstallerTests.tearDown
    put=base.InstallerTests.put
    active_snapshot=base.InstallerTests.active_snapshot

    def fixture(self):
        data=json.loads((ROOT/'tests/fixtures/installed-v2.1.0.json').read_text(encoding='utf-8'))
        for rel,text in data.items():self.put(rel,text)

    def test_previous_210_upgrades_roles_to_current_models(self):
        self.fixture()
        before_config=tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8'))
        before_skill=m.snapshot(self.layout.skill)
        quiet_execute(m.plan_install(self.layout))
        after_config=tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8'))
        before_config['model']='gpt-6.3-astra'
        before_config['agents']['default_subagent_model']='gpt-6.3-astra';before_config['agents']['default_subagent_reasoning_effort']='xhigh'
        self.assertEqual(before_config,after_config)
        files={f.stem for f in (self.layout.codex/'agents').glob('*.toml')}
        self.assertEqual(files,set(m.NEW_AGENTS))
        for name in m.NEW_AGENTS:
            data=tomllib.loads((self.layout.codex/'agents'/f'{name}.toml').read_text(encoding='utf-8'))
            expected=('gpt-6.3-astra','ultra') if name=='astra_ultra_specialist' else ('gpt-6.3-astra','xhigh')
            self.assertEqual((data['model'],data['model_reasoning_effort']),expected)
        self.assertNotEqual(before_skill,m.snapshot(self.layout.skill))
        self.assertEqual(json.loads(self.layout.state.read_text())['version'],m.VERSION)
        self.assertEqual(m.plan_install(self.layout).changes,[])

    def test_dry_run_of_patch_has_no_mutations(self):
        self.fixture();before=m.snapshot(self.home)
        quiet_execute(m.plan_install(self.layout),dry_run=True)
        self.assertEqual(before,m.snapshot(self.home))

    def test_restore_returns_to_actual_210(self):
        self.fixture();before=self.active_snapshot()
        ident=quiet_execute(m.plan_install(self.layout))
        quiet_execute(m.plan_restore(self.layout,ident))
        self.assertEqual(before,self.active_snapshot())
        self.assertEqual(json.loads(self.layout.previous_state.read_text())['version'],'2.1.0')

    def test_status_rejects_old_and_accepts_patch(self):
        self.fixture()
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(m.status(self.layout),1)
        quiet_execute(m.plan_install(self.layout))
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(m.status(self.layout),0)
