# myskills

各スキルの使い方と、利用先に登録する指示文をまとめている。

| スキル | 利用先 | できること |
|---|---|---|
| [報告書作成エージェント](skills/report-writer/README.md) | Microsoft 365 Copilot Chat の Agent Builder | 添付資料やOneDrive・SharePointから選んだ資料をもとに、Word・Excelの報告書に記入する。 |
| [実験報告書と納品用ファイルの作成](skills/report-writer/README.md#github-copilot-で実験報告書と納品用ファイルを作る) | GitHub Copilot | 実験記録から図入りのExcel報告書を作る。採用した実験の再現に必要なファイルだけを別のフォルダーにコピーできる。 |
| [日本語の技術文書と連絡文の作成・推敲](skills/writing-technical-japanese-installer/README.md) | Codex、Claude Code、Antigravity、GitHub Copilot | 複数のプロジェクトで同じ作文ルールを使う。数値や条件を原文と照合し、事実と推測を分けて書く。 |
| [Codex、Claude Code、Antigravity の作業分担](skills/cross-model-workflow-installer/README.md) | Codex、Claude Code、Antigravity | GPT-6.3 Astra、Claude Opus 5.6、Gemini 4 Carbon / `high` のどれが親でも、通常の実装は別の Codex セッション（Astra / `xhigh`）に直接任せる。 |
| [Paseo の一時プロジェクトの整理](skills/paseo-cleanup/README.md) | Paseo 上の Codex、Claude Code、Antigravity | 終了済みの作業を確認し、承認されたワークツリー、ブランチ、一時プロジェクトの登録を整理する。 |
| [Astra Orchestrator v2.8.0](skills/astra-sol-orchestrator-installer/README.md) | Codex | 親と子に GPT-6.3 Astra を使う。親は `ultra` が既定で、対応環境では `persistent` も選べる。旧版からの移行・復元に対応する。 |

**GitHub Copilot用の報告書ZIP**（`github-copilot-experiment-report.zip`）には作文スキルも入っている。報告書の作成・推敲だけなら、個人用の設定は不要。

**Codex、Claude Code、Antigravity の作業分担**は `skills/cross-model-workflow-installer/` で管理する。Windows では `install.cmd` をダブルクリックし、WSL では `python3 install.py` を実行する。起動時に3つのツールの導入状態が分かる。メニューの `1` で導入・[更新](skills/cross-model-workflow-installer/README.md#既存の共有チェックアウトから更新する)、`2` でアンインストール、`3` で詳細の確認、`4` で復元を選べる。

共通手順 1.4.1 では、[Paseo v0.23.3 での委譲と結果回収](skills/cross-model-workflow-installer/cross-model-workflow/references/profiles.md#paseo-で委譲する場合)の手順を更新した。[Astra を親にする](skills/cross-model-workflow-installer/cross-model-workflow/references/profiles.md#astra-の親を選ぶ)場合、並行調査には既定の `ultra` が向く。複数の工程を検証しながら進める場合は、対応環境で `persistent` を選べる。

Astra Orchestrator も使う場合は、同じブランチから[共通の作業分担](skills/cross-model-workflow-installer/README.md)、[Codex の担当設定](skills/astra-sol-orchestrator-installer/README.md)の順に更新する。両方の更新後に新しいセッションを開く。テストのみなら各インストーラーのフォルダーで `python -X utf8 -B -m unittest discover -s tests` を実行する。両方の動作確認には Python 3.11 以上を使う。

各スキルは `skills/<スキル名>/` にまとめる。使い方は各フォルダーの `README.md` に記載する。報告書用のスキルをソースから導入する場合は、[利用先に応じた手順](skills/report-writer/README.md)で先にZIPを作成する。配布一式には作成済みのZIPがある。Microsoft 365 Copilot Chat用の[空様式](skills/report-writer/templates/template.xlsx)は導入先の様式に差し替えられる。
