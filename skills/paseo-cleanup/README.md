# Paseo の一時プロジェクトを整理する

Paseo のチャットで `$paseo-cleanup` を呼び出す。最初は候補と理由を表示する。番号を指定して承認した分だけ、エージェントが Paseo と Git の通常の操作で整理する。

- 「`$paseo-cleanup` このリポジトリに残った作業を調べて。まだ削除しないで」
- 「`$paseo-cleanup` Paseo の一覧に増えた一時プロジェクトを整理して。マージ済みの作業フォルダーとリモートブランチも対象にして」
- 一覧を見た後に「1 と 3 を提示どおり整理して。2 は残して」

本体と常設プロジェクトを残す。同名の項目やマージ済み表示だけでは判断しない。作業中、未追跡・無視ファイルあり、未統合、共有、保護、確認不能の場合は保留する。squash で元のコミットが取り込み先の履歴に入っていない場合は、マージの証拠を確認できてもローカルブランチを残す。

## 利用環境と配置

Paseo の自ホストで CLI と MCP、Git、Python 3.11 以上、対象の PR/MR と保護状態を照会できる連携を使う。Git の自動照合は origin と既定ブランチを使う構成が対象。Windows 版 Paseo Desktop 0.23.3 では、PATH に CLI がない場合にインストール先の `resources\bin\paseo.cmd` を使える。

このフォルダーの `SKILL.md`、`actions.md`、`scripts/` を、使うエージェントのスキル保存先の `paseo-cleanup/` に置き、新規セッションで開く。既存の同名スキルがある場合は先に差分を確認する。Paseo の標準スキルはそのまま使える。

| 利用先 | 標準配置先の例 |
|---|---|
| Codex | `~/.agents/skills/paseo-cleanup/` |
| Claude Code | `~/.claude/skills/paseo-cleanup/` |
| Antigravity | `~/.gemini/config/skills/paseo-cleanup/` |

[点検手順](SKILL.md)と[承認後の実行手順](actions.md)はエージェントが読む。スクリプト単体は一覧と検査だけを行う。定期実行は登録しない。

## 検証

リポジトリのルートで `python -X utf8 -B -m unittest discover -s skills/paseo-cleanup/tests` を実行する。Git の削除試験には一時ディレクトリのローカルリポジトリと bare リポジトリを使い、Paseo の照合には模擬データを使う。実際のプロジェクトや外部のリモートには書き込まない。

参考　[Paseo のワークスペース](https://paseo.sh/docs/workspaces.md)、[Paseo の公式スキル](https://github.com/getpaseo/paseo/blob/main/skills/paseo/SKILL.md)、[git worktree](https://git-scm.com/docs/git-worktree)、[git push](https://git-scm.com/docs/git-push)
