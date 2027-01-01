"""Check the prompts installed for each client, without starting paid models."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NAME = "cross-model-workflow"
OPUS = "Opus 5.6"
OPUS_HIGH = OPUS + " / `high`"
LEGACY_OPUS = r"(?i)opus 5\.5|claude-opus-5-5"
CLIENTS = (
    (".agents", ".codex/AGENTS.md"),
    (".claude", ".claude/CLAUDE.md"),
    (".gemini/config", ".gemini/GEMINI.md"),
)


class RoutingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="routing ")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.profiles = (ROOT / NAME / "references/profiles.md").read_text(encoding="utf-8")

    def install(self, *flags):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "install.py"), "--home", str(self.home), *flags],
            env=dict(os.environ, PYTHONIOENCODING="utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        return proc.stdout.decode("utf-8")

    def test_upgrade_removes_legacy_model_from_all_managed_blocks(self):
        paths = [self.home / rules for _, rules in CLIENTS]
        for p in paths:
            p.parent.mkdir()
            p.write_bytes(b"personal\n<!-- cross-model-workflow:begin -->\nGPT-6.2 Sol\n"
                          b"Opus 5.5 / `high` (claude/claude-opus-5-5)\n"
                          b"<!-- cross-model-workflow:end -->\nkeep\n")
        self.install("--apply")
        for p in paths:
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("personal\n"))
            self.assertTrue(text.endswith("\nkeep\n"))
            self.assertNotIn("6.2", text)
            self.assertIn("GPT-6.3 Astra / `xhigh`", text)
            self.assertNotRegex(text, LEGACY_OPUS, p)
            self.assertIn(OPUS_HIGH, text, p)
        self.assertNotRegex(self.install(), r"CREATE|UPDATE")

    def test_all_clients_receive_read_only_review_instructions(self):
        self.install("--apply")
        for client, rules in CLIENTS:
            with self.subTest(client=client):
                skill = self.home / client / "skills" / NAME
                instructions = (self.home / rules).read_text(encoding="utf-8")
                guide = (skill / "SKILL.md").read_text(encoding="utf-8")
                profiles = (skill / "references/profiles.md").read_text(encoding="utf-8")
                prompts = (skill / "references/prompting.md").read_text(encoding="utf-8")
                opus = prompts.partition("## Claude " + OPUS)[2].partition("\n## ")[0]
                review = opus.partition("**独立レビュー例**")[2]
                for text in (instructions, review):
                    self.assertIn("読み取り専用", text)
                    self.assertRegex(text, r"実装の許可[^。]*求め(?:ず|ない)")
                    self.assertRegex(text, r"未確認事項[^。]*最終応答[^。]*親[^。]*終了")
                for text in (instructions, guide, review):
                    for tool in ("ExitPlanMode", "AskUserQuestion"):
                        self.assertRegex(text, rf"{tool}[^。]*呼ばない")
                self.assertIn("強制中断しない", guide)
                self.assertRegex(guide, r"中止[^。]*権限外[^。]*止める")
                self.assertRegex(guide, r"作業の完否[^。]*セッションの終了状態[^。]*分け")
                self.assertIn("interrupt: false", profiles)
                self.assertRegex(profiles, r"ede_diagnostic[^。]*判断できない")

    def test_all_clients_require_human_approval_and_parent_execution(self):
        self.install("--apply")
        for client, rules in CLIENTS:
            with self.subTest(client=client):
                skill = self.home / client / "skills" / NAME
                instructions = (self.home / rules).read_text(encoding="utf-8")
                guide = (skill / "SKILL.md").read_text(encoding="utf-8")
                self.assertRegex(instructions, r"「人によるマージ」[^。]*最終判断")
                for text in (instructions, guide):
                    self.assertRegex(text, r"人が[^。]*明示的に承認[^。]*親がマージ")
                    self.assertIn("子はマージしない", text)
                    self.assertIn("結果を確認して報告", text)
                    self.assertIn("再度の承認は求めない", text)
                    self.assertRegex(text, r"実装前にマージ[^。]*対象と取り込み先[^。]*差分[^。]*承認")
                    self.assertRegex(text, r"未確定だった SHA だけ[^。]*レビュー完了時")
                    self.assertRegex(text, r"作業ブランチにはレビュー済みの SHA[^。]*取り込み先[^。]*先端 SHA")
                    self.assertRegex(text, r"人に SHA の入力[^。]*実行を求めない")
                    self.assertRegex(text, r"承認後[^。]*変わ[^。]*止め[^。]*再承認")
                    self.assertRegex(text, r"マージ、`push`、PR・MR の作成[^。]*個別")
                    self.assertIn("--ff-only", text)
                    self.assertRegex(text, r"作業ブランチを更新[^。]*テストとレビュー[^。]*再承認")
                    self.assertNotRegex(text, r"人が(?:マージする|別々に統合|統合先のブランチで)|マージは人が行う")
                self.assertIn("git merge --ff-only <レビュー済みのSHA>", guide)
                self.assertRegex(guide, r"実行直前に[^。]*レビュー済みの SHA[^。]*先端 SHA[^。]*照合")

    def test_installed_rules_restrict_parents_and_delegate_to_codex(self):
        self.install("--apply")
        for client, rules in CLIENTS:
            with self.subTest(client=client):
                skill = self.home / client / "skills" / NAME
                instructions = (self.home / rules).read_text(encoding="utf-8")
                guide = (skill / "SKILL.md").read_text(encoding="utf-8")
                # Only Carbon requires a specific effort to act as the parent.
                existing = f"Codex の GPT-6.3 Astra、Claude Code の {OPUS}、"
                self.assertIn("description: " + existing, guide)
                self.assertRegex(guide, r"description: .*Antigravity の Gemini 4 Carbon / high.*親")
                for text in (instructions, guide):
                    parents = text.partition("新しい案件")[2].split("。", 1)[0]
                    self.assertIn(existing + "Antigravity の Gemini 4 Carbon / `high`", parents)
                    self.assertNotIn("Neon", parents)
                    self.assertIn("ほかのモデルを自動で親にしない", text)
                    self.assertRegex(text, r"Gemini 4 Neon[^。]*相談だけ")
                    self.assertRegex(text, r"通常のコード変更[^。]*別の Codex[^。]*Astra / `xhigh`[^。]*直接")
                    self.assertIn(OPUS_HIGH, text)
                self.assertIn("再委譲しない", instructions)
                self.assertIn("他の担当を起動せず", guide)
                self.assertEqual((skill / "references/profiles.md").read_text(encoding="utf-8"), self.profiles)

    def test_persistent_parent_preserves_routing_and_client_settings(self):
        config = self.home / ".codex/config.toml"
        config.parent.mkdir()
        settings = b'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "ultra"\n'
        config.write_bytes(settings)
        self.install("--apply")
        for client, rules in CLIENTS:
            with self.subTest(client=client):
                skill = self.home / client / "skills" / NAME
                instructions = (self.home / rules).read_text(encoding="utf-8")
                guide = (skill / "SKILL.md").read_text(encoding="utf-8")
                prompts = (skill / "references/prompting.md").read_text(encoding="utf-8")
                for text in (instructions, guide):
                    self.assertIn("`ultra`", text)
                    self.assertIn("`persistent`", text)
                    self.assertRegex(text, r"親は[^。]*明示的に(?:指示|依頼)")
                    self.assertIn("停止条件", text)
                self.assertRegex(guide, r"Astra の親[^。]*着手時[^。]*独立した作業[^。]*分担を見直す")
                self.assertRegex(guide, r"増員を見送っても[^。]*書き手[^。]*独立レビューは省かない")
                self.assertRegex(guide, r"実行中[^。]*応答を確認できない[^。]*同じ依頼を重ねない")
                self.assertRegex(guide, r"テストに合格[^。]*独立レビュー[^。]*指摘を解消[^。]*完了")
                self.assertRegex(guide, r"レビュー中[^。]*コミットを追加しない")
                self.assertRegex(guide, r"新しい SHA[^。]*テスト[^。]*別系列の新規セッション[^。]*独立レビュー")
                self.assertRegex(prompts, r"親への依頼例（`persistent`）[^\n]*別の Astra / `xhigh`")
        self.assertRegex(self.profiles, r"`/goal` を単独で[^。]*次のメッセージ[^。]*Persistent を有効")
        self.assertNotRegex(self.install("--apply"), "CREATE|UPDATE|DELETE")
        self.assertEqual(config.read_bytes(), settings)

        personal = b'model = "gpt-6.3-astra"\r\nmodel_reasoning_effort = "persistent"  # personal\r\n'
        config.write_bytes(personal)
        self.assertNotRegex(self.install("--apply"), "CREATE|UPDATE|DELETE")
        self.assertEqual(config.read_bytes(), personal)

    def profile_rows(self, heading):
        table = self.profiles.partition(f"| {heading} |")[2].partition("\n\n")[0]
        return [[cell.strip() for cell in row.strip("|").split("|")] for row in table.splitlines()[2:]]

    def test_profiles_for_all_entry_points(self):
        astra = "GPT-6.3 Astra / `max`"
        neon = "Gemini 4 Neon / `high`"
        expected = {
            "Codex": ("GPT-6.3 Astra / `ultra`（既定）または `persistent`", [OPUS_HIGH, neon]),
            "Claude Code": (OPUS_HIGH, [astra, neon]),
            "Antigravity": ("Gemini 4 Carbon / `high`", [astra, OPUS_HIGH]),
        }
        rows = self.profile_rows("入口")
        self.assertCountEqual([row[0] for row in rows], expected.keys())
        for client, parent, normal, ui, advisors in rows:
            with self.subTest(client=client):
                self.assertEqual(parent, expected[client][0])
                self.assertEqual(normal, "別の GPT-6.3 Astra / `xhigh`")
                self.assertIn("別の " + OPUS_HIGH, ui)
                self.assertEqual("親自身" in ui, client == "Claude Code")
                self.assertNotRegex(ui, "Carbon|Neon")
                self.assertCountEqual(advisors.split("、"), expected[client][1])

    def test_reviewers_are_from_a_different_family(self):
        self.assertCountEqual(self.profile_rows("書き手"), [
            ["GPT-6.3 Astra", OPUS_HIGH, OPUS_HIGH],
            [OPUS, "GPT-6.3 Astra / `xhigh`", "GPT-6.3 Astra / `max`"],
        ])
        self.assertIn("別系列の独立レビューに数えない", (ROOT / NAME / "SKILL.md").read_text(encoding="utf-8"))

    def test_no_legacy_routes_in_installed_files_and_no_broken_references(self):
        self.install("--apply")
        for path in self.home.rglob("*.md"):
            text = path.read_text(encoding="utf-8").replace("astra-sol-orchestrator", "")
            self.assertNotRegex(text, r"(?i)\bsol\b|sol_xhigh_|gpt-6\.2|gpt-6\.1")
            self.assertNotRegex(text, LEGACY_OPUS, path)
            self.assertNotIn("notifyOnFinish", text, path)
            for ref in re.findall(r"\]\(([^)]+)\)", text):
                if ref.startswith(("https://", "#")):
                    continue
                self.assertTrue((path.parent / ref.split("#", 1)[0]).is_file(), ref)
        for client, _ in CLIENTS:
            skill = self.home / client / "skills" / NAME
            examples = (skill / "references/prompting.md").read_text(encoding="utf-8")
            for heading in ("GPT-6.3 Astra", "Claude " + OPUS, "Gemini 4 Neon"):
                self.assertIn("## " + heading, examples)

    def test_paseo_subscriptions_for_new_and_existing_agents(self):
        for field in ("create_agent", "detached: false", "subscribe: true", "subscribe: false",
                      "subscribed: false", "unsubscribe_agent", "get_agent_status", "get_agent_activity"):
            self.assertIn(f"`{field}`", self.profiles)
        self.assertRegex(self.profiles, r"(?s)`list_agent_subscriptions\(\{\}\)`.*`serverId`.*`agentId`"
                                        r".*未購読[^。]*`subscribe_agent`.*`send_agent_prompt`.*`subscribed`")

    def paseo_steps(self, heading):
        return self.profiles.partition(f"### {heading}\n")[2].partition("\n##")[0]

    def assert_same_sentence(self, steps, *terms):
        self.assertTrue(any(all(term in sentence for term in terms)
                            for sentence in steps.split("。")), terms)

    def test_paseo_mode_selection_and_execution_evidence(self):
        start = self.paseo_steps("新しい担当を起動する")
        self.assert_same_sentence(start, "同一ホスト", "同じ", "継承")
        self.assert_same_sentence(start, "異な", "狭め", "`settings.modeId`", "明示")
        self.assertRegex(start, r"モード[がの]ない[^。]*省略")
        self.assert_same_sentence(start, "Codex", "`settings.features.sandbox_mode`", "`read-only`")
        self.assert_same_sentence(start, "`turn_context`", "`sandbox_policy.type`", "`read-only`")
        self.assertIn("`snapshot.currentModeId`", start)
        self.assert_same_sentence(start, "`snapshot.model`", "設定値")
        self.assert_same_sentence(start, "`snapshot.effectiveThinkingOptionId`",
                                  "`runtimeInfo.thinkingOptionId`", "設定")
        self.assert_same_sentence(start, "`runtimeInfo`", "設定")
        self.assert_same_sentence(start, "実行記録", "未確認")

    def test_paseo_queued_prompt_requires_its_own_result(self):
        send = self.paseo_steps("既存の担当に追加で依頼する")
        self.assertIn('`activeTurnBehavior: "queue"`', send)
        self.assertRegex(send, r'`deliveryStatus: "queued"`[^。]*完了[^。]*ない')
        self.assert_same_sentence(send, "`guidance`", "`held`", "本文", "重ねず", "許可範囲内", "新規指示", "再開")
        self.assert_same_sentence(send, "中止", "不明", "再開しない")
        collect = self.paseo_steps("結果を回収する")
        self.assert_same_sentence(collect, "`snapshot.status`", "`idle`", "`nextTurnPending`",
                                  "`activeTurn`", "`pendingPermissions`")
        self.assertRegex(collect, r"`idle`[^。]*完了[^。]*ない")
        self.assert_same_sentence(collect, "`snapshot.waitingOn`", "0")
        self.assert_same_sentence(collect, "`localWaitingOn`", "自ホスト")
        self.assert_same_sentence(collect, "今回の依頼", "最終応答")

    def test_paseo_keeps_parent_subscription_and_denies_write_requests(self):
        collect = self.paseo_steps("結果を回収する")
        self.assert_same_sentence(collect, "`boundToParent`", "`true`", "残す")
        self.assert_same_sentence(collect, "一時", "だけ", "`unsubscribe_agent`")
        permissions = self.paseo_steps("権限の要求や異常に対処する")
        self.assert_same_sentence(permissions, "`agentId`", "`requestId`", "拒否")
        self.assert_same_sentence(permissions, "`response`", '`behavior: "deny"`', "`interrupt: false`")

    def test_paseo_and_direct_cli_agree_on_target(self):
        self.assertRegex(self.profiles, r"`provider`[^。\n]*`claude/claude-opus-5-6`"
                                        r"[^。\n]*`settings\.thinkingOptionId`[^。\n]*`high`")
        self.assertRegex(self.profiles, r"親の `provider` に `antigravity/gemini-4-carbon`、"
                                        r"`settings\.thinkingOptionId` に `high`")
        for field in ("provider/model", "settings.thinkingOptionId", "initialPrompt",
                      "workspaceId", "list_profiles", "list_models", "inspect_provider",
                      "codex/gpt-6.3-astra", "snapshot.effectiveThinkingOptionId", "/persistent",
                      "gpt-6.3-astra", "--effort xhigh", 'model_reasoning_effort="xhigh"'):
            self.assertIn(field, self.profiles)
