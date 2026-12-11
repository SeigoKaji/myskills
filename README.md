# myskills

各スキルの使い方と、利用先に登録する指示文をまとめている。

| スキル | 利用先 | できること |
|---|---|---|
| [報告書作成エージェント](skills/report-writer/README.md) | Microsoft 365 Copilot Chat の Agent Builder | 添付資料やOneDrive・SharePointから選んだ資料をもとに、Word・Excelの報告書に記入する。 |
| [Codex と Claude Code の作業分担](skills/cross-model-workflow-installer/README.md) | Codex、Claude Code | 依頼を受けたセッションが親となり、作業内容に合うモデルを選ぶ。既存の環境では[更新手順](skills/cross-model-workflow-installer/README.md#既存の共有チェックアウトから更新する)に沿って設定を反映する。 |

各スキルは `skills/<スキル名>/` にまとめる。使い方は各フォルダーの `README.md` に記載する。別のPCで報告書作成エージェントを設定する場合は、[登録手順](skills/report-writer/README.md)に沿って指示文を貼り付け、作文スキルのZIPを追加する。
