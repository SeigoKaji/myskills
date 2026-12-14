# writing-technical-japanese v1.0.0

Codex、Claude Code、Antigravity、GitHub Copilotで、同じ日本語の作文ルールを使うためのパッケージです。普段の会話には短縮版を使い、文書や連絡文の作成・推敲では、数値や条件を原文と照合します。木下是雄『理科系の作文技術』と結城浩『数学文章作法 基礎編』を参考にしています。

**GitHub Copilotで実験報告書だけに使う場合**は、[報告書用のZIP](../report-writer/README.md#github-copilot-で実験報告書と納品用ファイルを作る)に詳細版が入っています。以下の個人用の設定は不要です。

## 旧版からの変更

- 一文の仕様やメールの推敲にも詳細版を使います。コマンドだけを求められたときは、説明を加えません。
- 不明な単位や境界値、原因、担当者を勝手に補わない例を加えました。推奨、義務、可能性、保証を区別します。
- PaseoでAntigravityを選んだ場合にも使えるようにしました。例えば、Gemini 4 NeonをAntigravity経由で使うときは、Antigravityが読み込む場所に配置します。
- インストーラーにGitHub Copilotを追加しました。以前の版を使っている場合も、先に削除せずに更新できます。**Python 3.8以上**が必要です。追加のパッケージは使いません。

## 導入する

ダウンロードしたファイルをリポジトリに置いただけでは、各アプリの設定は変わりません。アプリを実行するユーザーで、`skills/writing-technical-japanese-installer` を開きます。WindowsとWSLのホームは別々です。Paseoの場合は、対象のCLIを動かしている側で実行してください。

既定の `--target all` では、導入・更新・削除の対象は4アプリすべてです。[1つだけを対象にする](#使うアプリを選ぶ)こともできます。アプリ自体はインストールしません。

**Windows** では `install.cmd` をダブルクリックします。PowerShellから実行する場合は次のコマンドでも開けます。

```powershell
.\install.cmd --menu
```

**WSL、Linux、macOS** では次のコマンドを実行します。

```bash
bash ./install.sh --menu
```

メニューの `1` で導入・更新先を確認し、`y` で反映します。`2` は削除、`3` は状態と変更予定の確認、`4` はバックアップからの復元、`0` は終了です。反映後は、対象のアプリで新しいセッションを開きます。

### 使うアプリを選ぶ

`--target codex`、`--target claude`、`--target antigravity`、`--target copilot` のいずれかを指定します。

例えば、WindowsでGitHub Copilotだけに導入する場合は、1行目で変更予定を確認し、2行目で反映します。更新も同じ手順です。既存の個人用の指示は残します。既定の配置先では、リポジトリの `.github/` には書き込みません。

```powershell
.\install.cmd --target copilot --dry-run
.\install.cmd --target copilot --apply
```

`bash ./install.sh`、`python3 install.py`、PowerShellスクリプトを実行できる環境では `.\install.ps1` にも同じ引数を渡せます。`--dry-run` と `--action status` では書き込みません。`--home パス` を指定すると、`COPILOT_HOME` などの環境変数を無視し、指定先を仮のホームとして使います。

## 配置先と確認方法

| アプリ | 短縮版の追記先 | 詳細版の配置先 |
|---|---|---|
| Codex | `~/.codex/AGENTS.md` または有効な `AGENTS.override.md` | `~/.agents/skills/writing-technical-japanese/SKILL.md` |
| Claude Code | `~/.claude/CLAUDE.md` | `~/.claude/skills/writing-technical-japanese/SKILL.md` |
| Antigravity | `~/.gemini/GEMINI.md` | `~/.gemini/config/skills/writing-technical-japanese/SKILL.md` |
| GitHub Copilot CLI | `~/.copilot/copilot-instructions.md` | `~/.copilot/skills/writing-technical-japanese/SKILL.md` |

- `CODEX_HOME` はCodexの指示ファイルの場所を変えます。上書き用のファイルが空白だけなら通常のファイルを使います。旧版の管理部分しかない場合も、通常のファイルへ移します。
- `CLAUDE_CONFIG_DIR` が設定されていれば、Claude Codeの両方の配置先に使います。環境変数を変更する前の別のホームや設定先には手を加えません。
- Antigravity CLIで `~/.gemini/antigravity-cli/skills/` や `~/.gemini/skills/` に同名のスキルがあれば、そちらが優先されるため警告します。既存の別コピーは変更しません。プロジェクト独自の読み込み設定や手動の登録は、アプリ側でも確認してください。
- [Copilot CLIの設定先](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference)を `COPILOT_HOME` で変えた場合は、短縮版と詳細版の両方で `~/.copilot` を指定先に置き換えます。他のアプリと詳細版の配置先が重なると、1つだけを指定しても処理を止めます。
- `--target` で選ぶのは書き込み先です。`GEMINI.md` や `~/.agents/skills/` を共有する別のツールにも影響することがあります。Web版のアカウント設定や別のPCに変更を送る処理はありません。

「インストール済み」は、配置したファイルの状態を示します。新しいセッションで読み込みを確認してください。

- **Copilot CLI** では `/instructions` で[個人用の指示](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)が有効かを、`/skills get writing-technical-japanese` で[詳細版の読み込み元](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)を確認します。同名のスキルの[優先順位](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference#skill-locations)は、プロジェクト用、個人用の `~/.copilot/skills/`、Codexと共有する `~/.agents/skills/` の順です。
- **VS Code** の「Copilot」セッションでは、既定の `~/.copilot/` にある短縮版と詳細版を使えます。「Local」でも[詳細版](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference#skill-locations)を使えますが、[個人用の指示](https://code.visualstudio.com/docs/agents/reference/custom-instructions-reference#user-instructions)はVS Codeのプロファイルで管理します。チャットで `/` を入力し、`writing-technical-japanese` が候補にあることを確認します。
- **Codex** では `$writing-technical-japanese`、**Claude Code** では `/writing-technical-japanese` を指定して試せます。**Antigravity** では、Paseoが使う環境の `agy` で `/skills` を開き、名前と読み込み元を確認します。表示されたスキルを明示的に呼び出す場合は `/writing-technical-japanese` を使います。

[短縮版](short.md)は共通の指示です。[詳細版](writing-technical-japanese/SKILL.md)が自動で使われるかは、アプリの設定と依頼内容によります。例えば、次の文を推敲させて、原文に欠けている30日ちょうどの扱いを勝手に決めていないかを確認できます。

> 仕様書の一文を直して。「30日未満なら継続し、30日を超えた場合は停止する。」

## 更新・削除・復元

短縮版は `<!-- writing-technical-japanese:begin -->` と `<!-- writing-technical-japanese:end -->` の間で管理します。個人の指示はこの外に書いてください。`SKILL.md` と同じ場所に `.writing-technical-japanese.json` を置き、版と内容の照合に使います。

- 変更があるときだけ、`~/.writing-technical-japanese/backups/` に操作前のファイルを記録します。完了時に表示されるバックアップIDを対象アプリと一緒に控えてください。個人の指示を含むため、バックアップは共有しないでください。
- 旧配布版と内容が一致する場合は更新できます。導入先に同名の別のスキルがある場合や、管理部分の直接編集、目印の破損・重複、UTF-8以外の設定、リンクなどを検出した場合は、選択した全対象への書き込みを止めます。表示された箇所を確認し、独自の指示は管理範囲外に残してください。
- 削除の対象は、管理するスキル本体、管理記録、短縮版の管理部分です。同じフォルダー内の独自ファイルや既存のバックアップは残ります。指示ファイルは空になっても残します。
- GitHub Copilot用に手動で置いた `SKILL.md` は、管理記録も短縮版の目印もなく、現行版または既知の旧版と内容が一致すれば「管理対象外」として残します。導入を反映すると管理対象になり、以後はアンインストール時に削除します。どの配布版とも一致しない同名ファイルは、導入時も削除時も競合になります。
- 復元は操作直前のファイル全体を戻します。操作後に加えた別の編集と競合する場合や、配置先が異なる場合は中止します。その場合は変更箇所を比較してから統合してください。復元時にもバックアップを作ります。

`--target copilot` を指定しても、バックアップ一覧は全アプリ共通です。表示されるのは日時・操作・IDで、対象アプリは分かりません。次の例では `ID` をGitHub Copilotだけを変更したときに控えたIDに置き換えます。復元・削除のプレビューで対象のパスと変更予定を確かめ、実行するときだけ末尾に `--apply` を付けます。

```bash
python3 install.py --target copilot --action restore
python3 install.py --target copilot --action restore --backup-id ID
python3 install.py --target copilot --action uninstall
```

## 保守とテスト

作文ルールを変更するときは、短縮版、詳細版の冒頭の説明、本文で対象がそろっているかを確認します。[7種類の確認用の依頼](tests/writing-cases.md)を使って、変更前後の出力を比べられます。

[報告書用の2つのZIP](../report-writer/README.md)には、どちらも[詳細版の原版](writing-technical-japanese/SKILL.md)を収めます。原版を編集したら、このフォルダーで次を実行します。最初の2行で `../report-writer/` にZIPを作り直し、残りの2行で原版との一致とインストーラーの動作を確認します。テスト先は一時フォルダーです。

```bash
python3 -B build_report_zip.py
python3 -B ../report-writer/build_github_skill.py
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s ../report-writer/tests -p test_github_package.py -v
```

Windowsでは `python3` を `py -3` または `python` に置き換えられます。Agent Builderでは `writing-technical-japanese.zip` を再登録します。GitHub Copilotでは `github-copilot-experiment-report.zip` を別の場所で展開し、既存のスキルとの差分を確認してからプロジェクトを更新します。

## 読み込み先の参考資料

- OpenAIの[スキル](https://learn.chatgpt.com/docs/build-skills)と[AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
- Anthropicの[スキル](https://code.claude.com/docs/en/skills)、[CLAUDE.md](https://code.claude.com/docs/en/memory)、[設定](https://code.claude.com/docs/en/settings)
- Googleの[Antigravityのルール](https://antigravity.google/docs/rules/)、[スキル](https://antigravity.google/docs/skills/)、[読み込み順](https://antigravity.google/docs/customization-discovery/)
- Paseoの[Antigravity連携](https://paseo.sh/docs/supported-providers/antigravity)
