"""8-child scheduling configuration and real-v2.0.0-payload upgrade tests.

These are offline installer tests, not live Codex/subagent benchmarks.
"""
from __future__ import annotations
import contextlib
import io
import json
import sys
import shutil
import unittest
from unittest.mock import patch
import tomllib

import test_installer as base
from expected_xhigh import assert_role_upgrade
ROOT, m, quiet_execute = base.ROOT, base.m, base.quiet_execute


class ParallelUpgradeTests(unittest.TestCase):
    setUp = base.InstallerTests.setUp
    tearDown = base.InstallerTests.tearDown
    put = base.InstallerTests.put
    active_snapshot = base.InstallerTests.active_snapshot
    fixture_v1 = base.InstallerTests.fixture

    def fixture_v2(self, with_state=True):
        files = json.loads((ROOT/'tests/fixtures/installed-v2.0.0.json').read_text(encoding='utf-8'))
        for rel, text in files.items():
            if with_state or not rel.endswith('.state.json'):
                self.put(rel, text)

    def config(self):
        return tomllib.loads((self.layout.codex/'config.toml').read_text(encoding='utf-8-sig'))

    def cap(self):
        return self.config()['agents'][m.CAP_KEY[-1]]

    def set_cap(self, n):
        p=self.layout.codex/'config.toml'
        p.write_text(m.edit_config(p.read_text(encoding='utf-8'), {m.CAP_KEY:n}), encoding='utf-8')

    def install(self, **kwargs):
        return quiet_execute(m.plan_install(self.layout, **kwargs))

    def test_new_default_is_eight(self):
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertEqual(json.loads(self.layout.state.read_text())['version'],m.VERSION)

    def test_actual_v2_default_upgrades_to_eight(self):
        self.fixture_v2()
        self.assertEqual(self.cap(),4)
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertEqual(self.config()['model'],'gpt-6.3-astra')
        self.assertEqual(self.config()['model_reasoning_effort'],'ultra')
        self.assertEqual(self.config()['agents']['default_subagent_model'],'gpt-6.3-astra')
        self.assertEqual(self.config()['agents']['default_subagent_reasoning_effort'],'xhigh')

    def test_v2_dry_run_includes_upgrade_but_writes_nothing(self):
        self.fixture_v2()
        before=m.snapshot(self.home)
        plan=m.plan_install(self.layout)
        self.assertTrue(any('4 -> 8' in w for w in plan.warnings))
        quiet_execute(plan,dry_run=True)
        self.assertEqual(m.snapshot(self.home),before)

    def test_repeat_upgrade_does_not_reinsert_four(self):
        self.fixture_v2()
        self.install()
        before=m.snapshot(self.home)
        for _ in range(3):
            self.assertEqual(m.plan_install(self.layout).changes,[])
            self.install()
            self.assertEqual(self.cap(),8)
        self.assertEqual(m.snapshot(self.home),before)

    def test_v1_0_packaged_four_becomes_eight(self):
        self.fixture_v1('1.0.0')
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertFalse(self.layout.old_skill.exists())

    def test_v1_1_packaged_four_becomes_eight(self):
        self.fixture_v1('1.1.0')
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertFalse((self.layout.codex/'agents/terra_max_coder.toml').exists())

    def test_v2_later_lower_personal_caps_are_preserved(self):
        for n in (1,2,3,5,6,7):
            with self.subTest(cap=n):
                # Each historical-version scenario starts in its own clean home.
                shutil.rmtree(self.home)
                self.home.mkdir(mode=0o700)
                self.fixture_v2()
                self.set_cap(n)
                plan=m.plan_install(self.layout)
                self.assertTrue(any('lower child-thread cap' in w for w in plan.warnings))
                quiet_execute(plan)
                self.assertEqual(self.cap(),n)

    def test_no_package_existing_personal_four_is_preserved(self):
        self.put('.codex/config.toml','[agents]\nmax_concurrent_threads_per_session=4\n')
        self.install()
        self.assertEqual(self.cap(),4)

    def test_no_package_existing_personal_seven_is_preserved(self):
        self.put('.codex/config.toml','[agents]\nmax_concurrent_threads_per_session=7\n')
        self.install()
        self.assertEqual(self.cap(),7)

    def test_v2_already_eight_is_preserved(self):
        self.fixture_v2()
        self.set_cap(8)
        self.install()
        self.assertEqual(self.cap(),8)

    def test_above_eight_is_capped_at_eight(self):
        self.put('.codex/config.toml','[agents]\nmax_concurrent_threads_per_session=12\n')
        self.install()
        self.assertEqual(self.cap(),8)

    def test_explicit_eight_can_raise_a_preserved_personal_limit(self):
        self.put('.codex/config.toml','[agents]\nmax_concurrent_threads_per_session=2\n')
        self.install(max_parallel=8)
        self.assertEqual(self.cap(),8)

    def test_explicit_four_during_upgrade_stays_four_on_repeat(self):
        self.fixture_v2()
        self.install(max_parallel=4)
        self.assertEqual(self.cap(),4)
        self.assertEqual(m.plan_install(self.layout).changes,[])
        self.install()
        self.assertEqual(self.cap(),4)

    def test_new_install_explicit_cap_is_persistent(self):
        self.install(max_parallel=6)
        self.assertEqual(self.cap(),6)
        self.assertEqual(m.plan_install(self.layout).changes,[])

    def test_invalid_explicit_cap_refused_without_writes(self):
        for value in (True,False,0,-1,9,3.5,'8'):
            with self.subTest(value=value):
                before=m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):
                    m.plan_install(self.layout,max_parallel=value)
                self.assertEqual(m.snapshot(self.home),before)

    def test_invalid_existing_cap_not_overridden_even_explicitly(self):
        for text in ('true','false','0','-2','3.5','"8"'):
            with self.subTest(value=text):
                self.put('.codex/config.toml',f'[agents]\nmax_concurrent_threads_per_session={text}\n')
                before=m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):
                    m.plan_install(self.layout,max_parallel=8)
                self.assertEqual(m.snapshot(self.home),before)

    def test_unmodified_v2_without_state_can_be_upgraded(self):
        self.fixture_v2(with_state=False)
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertTrue(self.layout.state.is_file())

    def test_v2_hand_modified_skill_requires_confirmation(self):
        self.fixture_v2()
        p=self.layout.previous_skill/'SKILL.md'
        p.write_text(p.read_text(encoding='utf-8')+'\nPersonal note.\n',encoding='utf-8')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout,max_parallel=8)
        self.assertEqual(m.snapshot(self.home),before)
        self.install(replace_modified=True)
        self.assertEqual(self.cap(),8)

    def test_default_four_alias_is_migrated_and_removed(self):
        self.fixture_v2()
        p=self.layout.codex/'config.toml'
        p.write_text(p.read_text().replace('max_concurrent_threads_per_session','max_threads'))
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertNotIn('max_threads',self.config()['agents'])

    def test_matching_aliases_upgrade_to_single_eight(self):
        self.fixture_v2()
        p=self.layout.codex/'config.toml'
        p.write_text(p.read_text()+'agents.max_threads = 4\n')
        self.install()
        self.assertEqual(self.cap(),8)
        self.assertNotIn('max_threads',self.config()['agents'])

    def test_conflicting_aliases_still_refused_with_explicit_cap(self):
        self.fixture_v2()
        p=self.layout.codex/'config.toml'
        p.write_text(p.read_text()+'agents.max_threads = 2\n')
        before=m.snapshot(self.home)
        with self.assertRaises(m.SafetyError):m.plan_install(self.layout,max_parallel=8)
        self.assertEqual(m.snapshot(self.home),before)

    def test_invalid_alias_type_cannot_hide_behind_a_valid_primary_key(self):
        for value in ('true','false','0','-1','"1"','1.0'):
            with self.subTest(value=value):
                self.put('.codex/config.toml',
                         f'[agents]\nmax_concurrent_threads_per_session=1\nmax_threads={value}\n')
                before=m.snapshot(self.home)
                with self.assertRaises(m.SafetyError):m.plan_install(self.layout,max_parallel=8)
                self.assertEqual(m.snapshot(self.home),before)

    def test_restore_reinstates_complete_v2_before_upgrade(self):
        self.fixture_v2()
        before=self.active_snapshot()
        ident=self.install()
        quiet_execute(m.plan_restore(self.layout,ident))
        self.assertEqual(self.active_snapshot(),before)
        self.assertEqual(self.cap(),4)

    def test_v2_upgrade_rollback_at_each_change(self):
        self.fixture_v2()
        before=self.active_snapshot()
        count=len(m.plan_install(self.layout).changes)
        for fail_at in range(1,count+1):
            with self.subTest(fail_at=fail_at):
                with self.assertRaises(m.SafetyError):
                    quiet_execute(m.plan_install(self.layout),fail_after=fail_at)
                self.assertEqual(self.active_snapshot(),before)
                self.assertEqual(self.cap(),4)

    def test_uninstall_after_v2_upgrade_does_not_restore_old_four(self):
        self.fixture_v2()
        self.install()
        quiet_execute(m.plan_uninstall(self.layout))
        p=self.layout.codex/'config.toml'
        cfg=tomllib.loads(p.read_text()) if p.exists() else {}
        self.assertNotIn(m.CAP_KEY[-1],cfg.get('agents',{}))
        self.assertFalse(self.layout.skill.exists())

    def test_later_personal_cap_survives_uninstall(self):
        self.install()
        self.set_cap(3)
        quiet_execute(m.plan_uninstall(self.layout))
        self.assertEqual(self.cap(),3)

    def test_new_status_reports_old_installed_version(self):
        self.fixture_v2()
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=m.status(self.layout)
        self.assertEqual(code,1)
        self.assertIn('installed version is not '+m.VERSION,out.getvalue())

    def test_new_status_accepts_eight_and_lower_personal_caps(self):
        self.install()
        for n in (8,3):
            with self.subTest(cap=n):
                self.set_cap(n)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(m.status(self.layout),0)

    def test_cli_passes_explicit_cap_through(self):
        with patch.object(sys,'argv',['install.py','--dry-run','--max-parallel','6']), \
             patch.object(m,'real_layout',return_value=self.layout), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(),0)
        self.assertFalse(self.layout.state.exists())

    def test_cli_rejects_cap_on_other_actions(self):
        with patch.object(sys,'argv',['install.py','--action','status','--max-parallel','8']), \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:m.main()
        self.assertEqual(cm.exception.code,2)

    def test_payload_and_runtime_caps_agree(self):
        snippet=tomllib.loads((ROOT/'payload/config-snippet.toml').read_text(encoding='utf-8'))
        self.assertEqual(snippet['agents'][m.CAP_KEY[-1]],8)
        self.assertEqual(m.BASE_SETTINGS[m.CAP_KEY],8)
        m.load_package()
        skill=(ROOT/'payload/skill/astra-sol-orchestrator/SKILL.md').read_text(encoding='utf-8')
        block = (ROOT/'payload/AGENTS.block.md').read_text(encoding='utf-8')
        for prompt in (skill, block):
            self.assertRegex(prompt, r'1\s*[〜～–−-]\s*4')
            self.assertRegex(prompt, r'(?:最大|上限|up to)\s*8')

    def test_astra_specialist_permissions_and_effort_are_retained(self):
        fixture=json.loads((ROOT/'tests/fixtures/installed-v2.0.0.json').read_text(encoding='utf-8'))
        old=tomllib.loads(fixture['.codex/agents/astra_ultra_specialist.toml'])
        new=tomllib.loads((ROOT/'payload/agents/astra_ultra_specialist.toml').read_text(encoding='utf-8'))
        assert_role_upgrade(self, old, new)


if __name__ == '__main__':
    unittest.main(verbosity=2)
