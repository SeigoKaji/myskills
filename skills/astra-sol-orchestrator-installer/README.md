# Astra Orchestrator for Codex v2.8.0

Windows と WSL のローカル Codex で、親、子の既定値、5つの担当すべてに GPT-6.3 Astra を指定します。親の既定は `ultra` です。v2.8.0 では対応する環境で `persistent` も選べます。v2.7.0 以前の設定から直接更新できます。呼び出し名 `$astra-sol-orchestrator` と設定記録の名前は、既存環境での更新と復元のために残しています。

| 担当 | 名前 | モデル | 推論量・モード |
|---|---|---|---|
| 親 | メインセッション | `gpt-6.3-astra` | `ultra`（既定）または `persistent` |
| 重要な第二意見 | `astra_ultra_specialist` | `gpt-6.3-astra` | `ultra` |
| 調査・実装・テスト | `astra_xhigh_worker` | `gpt-6.3-astra` | `xhigh` |
| 読み取り専用の内部検証 | `astra_xhigh_verifier` | `gpt-6.3-astra` | `xhigh` |
| 難しい実装・統合・デバッグ | `astra_xhigh_implementation_specialist` | `gpt-6.3-astra` | `xhigh` |
| 設計・アルゴリズムの判断 | `astra_xhigh_design_specialist` | `gpt-6.3-astra` | `xhigh` |
| 名前を指定しない子 | `[agents]` の既定値 | `gpt-6.3-astra` | `xhigh` |

## 親のモードを選ぶ

- **Ultra** は独立した調査や実装を子と並行して進めるときに向きます。このパッケージの既定は `ultra` です。
- **Persistent** は旧設定の読み込み、修正、保存後の再検証など、複数の工程を同じターンで進めるときに向きます。途中の指示を反映して続けられます。使用中の推論量は固定され、`ultra` と同時には指定できません。利用量が増える場合があるので、目標と完了・停止条件、必要なら時間や資源の上限を伝えてください。

対応するセッションで次のいずれかを使います。スキルやインストーラーが作業内容に応じてモードを切り替えることはありません。

- **ChatGPT デスクトップアプリ**では、設定の「一般」で Persistent mode を有効にし、Codex のモデル選択で GPT-6.3 Astra と `∞` を選びます。表示が Persistent に変わったことを確認します。
- **Codex CLI** では、対応する対話セッションで `/persistent` を入力するとオンとオフが切り替わります。操作前に現在の状態を確かめてください。対応するセッションでは [`/goal` だけを実行してから依頼を送る](https://github.com/openai/codex/releases/tag/rust-v0.178.0)ことでも Persistent を有効にできます。

[公式ガイドと対応状況](docs/SOURCES.md)を参照してください。モードにかかわらず、分担するときは親が担当名と仕事を明示して依頼します。子の設定は変わりません。既に `config.toml` で親に `persistent` を指定している場合は、[設定マージ](#設定マージ)のとおり保持します。

[共通の作業分担](../cross-model-workflow-installer/README.md)を併用する場合は、同じブランチから共通手順、Astra Orchestrator の順で更新します。親と書き手の選択、別系列の独立レビュー、マージは共通手順に従います。Astra の親が別の Astra に任せるときに、このパッケージで担当を選びます。単独でも使えます。

インストール前に試すには、このフォルダーで `python -X utf8 -B -m unittest discover -s tests` を実行します。利用環境に応じて `python3` を使ってください。以下の導入手順は実際の個人設定に反映する場合に使います。

## パッケージと配置先

| 対象 | 名前・配置先 |
|---|---|
| 配布元 | このリポジトリの `skills/astra-sol-orchestrator-installer/` |
| Skill | `~/.agents/skills/astra-sol-orchestrator/` |
| 状態記録 | `$CODEX_HOME/astra-sol-orchestrator.state.json` |
| バックアップ | `$CODEX_HOME/backups/astra-sol-orchestrator/` |
| 通常インストール中のロック | `$CODEX_HOME/.astra-sol-orchestrator.install.lock` |

## v2.3.0 以前の名前からの移行

事前検証 → 変更対象のバックアップ → Skill・管理ブロック・状態記録の更新 → 再読込確認の順です。旧`astra-luna-orchestrator`のSkillと状態ファイルは、所有を確認して同じ処理内で退役します。
旧`sol-luna-orchestrator`も既知の配布版だけが対象です。
旧名を`AGENTS.md`と`AGENTS.override.md`の管理ブロックに残しません。

**以前のバックアップと元のZIPは削除・改名しません。** 過去の復元記録の中身は書き換えません。
旧名の文字列は、移行処理、テスト用の旧版データ、変更履歴・保存済みバックアップの説明に残ります。
また、利用者の既存config.tomlのコメントやプロジェクト登録パスに旧名がある場合も、その内容は変更せず保持します。
これは現在のSkill名・呼び出し名・実行モデルの名前として使うためではありません。

旧名と新名の状態記録が同時に存在する場合、未知の同名ファイル、管理対象のSkill・担当TOMLの手編集、手動設定内の旧名参照、
既存のインストーラーロックなどは安全のため停止します。移行中は旧版との同時実行も防止し、
終了時に移行用ロックを外します。管理対象のファイルと設定キーは後述の「配置先と変更対象」「設定マージ」で確認できます。

## 子への作業の割り振り

子は合計最大8体、通常は1〜4体。独立した仕事が十分にある場合だけ5〜8体へ増やします。
メインは別枠で、5種類の担当と名前を指定しなかった子を同じ8枠で数えます。
個別の低い上限や組織ポリシーは維持し、子の再委譲は禁止します。
共有環境の重いビルド・テスト・学習は原則1本で、独立資源と予算がある場合だけ並列実行します。

Verifierへの指示は読み取り専用で、差分と証拠を確認し、ファイルやテストキャッシュを作りません。個別TOMLにも `sandbox_mode = "read-only"` を残しています。現行Codexではサンドボックスと承認設定は親セッションの設定に従います。書き込みを伴う追加テストは親がWorkerに渡します。[Codexのサブエージェント仕様](https://developers.openai.com/codex/subagents/)

指定の構成を利用できない場合は、原因と影響を示して代案を相談します。
APIキーの新設、認証・支払方法の変更、権限拡張も行いません。

## 必要な環境

- Windowsネイティブ、または自分のLinuxユーザーで使うWSL。
- **Python 3.11以上**。標準ライブラリのみを使用し、pip・ネットワーク接続は不要です。
- Windowsの入口はWindows PowerShell 5.1 / PowerShell 7向け。管理者として起動しないでください。
- GPT-6.3 Astra Ultra、GPT-6.3 Astra xhigh、カスタムサブエージェントに対応する Codex と利用権限。Persistent を使う場合は、その環境で選べることも確認してください。
- 更新中に、別のCodexセッションや別版のインストーラーで同じ設定を編集しないでください。

インストーラーはCodex本体を更新せず、モデルへのAPI呼び出しもしません。
モデルの提供状況、組織ルール、アカウント利用権限、実際のモデル起動はCodex側で確認してください。
会社の管理ポリシーを自動で全て検出できるとは主張しません。

## Windowsでの導入・更新

リポジトリ内の `skills\astra-sol-orchestrator-installer` に移動し、`install.ps1` のある場所で
通常権限のPowerShellを開いてください。旧版へのスクリプト1本だけのコピーはしないでください。

まず、変更予定だけを表示します。

```powershell
.\install.ps1 -DryRun
```

エラーなく完了した場合だけ、インストールします。

```powershell
.\install.ps1
```

成功後、ローカルの設定ファイルを確認します。

```powershell
.\install.ps1 -Action status
```

`status` の表示例です。

```text
Installed package version: 2.8.0
ROLE astra_xhigh_worker: gpt-6.3-astra / xhigh
ROLE astra_xhigh_verifier: gpt-6.3-astra / xhigh
ROLE astra_xhigh_implementation_specialist: gpt-6.3-astra / xhigh
ROLE astra_xhigh_design_specialist: gpt-6.3-astra / xhigh
ROLE astra_ultra_specialist: gpt-6.3-astra / ultra
```

## Windows Python検出・診断

v2.1.1で修正したファイル型プローブを維持しています。`install.ps1`、`install.sh`、
`tools/probe_python.py`はv2.3.0と同じバイト列です。Python 3.11以上は引き続き必要です。
未検出のエラーだけで「未導入」とは断定せず、次で診断してください。

```powershell
.\install.ps1 -DiagnosePython
```

診断だけを行い、Codexの設定は変更しません。既存の承認済みPythonがPATH外にある場合は、
次の例を実際のPython本体のパスに変更して指定できます。ランチャーのpy.exeではありません。

```powershell
.\install.ps1 -PythonExe "C:\path\to\python.exe" -DryRun
.\install.ps1 -PythonExe "C:\path\to\python.exe"
.\install.ps1 -PythonExe "C:\path\to\python.exe" -Action status
```

通常は`Using Python ...`に使用するバージョンと実行ファイルが表示されます。
Python自動導入、PATH、実行ポリシー、管理者権限は変更しません。
Python Install Managerの通常の自動導入を一時的な環境変数で抑制し、終了時に元へ戻します。
組織側の優先設定がある場合はそのルールに従い、承認済みPython本体を明示してください。

PowerShell入口を使わず、同じ処理を直接起動することもできます。組織のルールに従ってください。

```powershell
py -3 .\install.py --dry-run
py -3 .\install.py
py -3 .\install.py --action status
```

## WSLでの導入・更新

自分の Linux ユーザーで `skills/astra-sol-orchestrator-installer` に移動します。`sudo`は使いません。

```bash
bash ./install.sh --dry-run
```

変更予定の確認が成功したら、更新と設定確認を行います。

```bash
bash ./install.sh && bash ./install.sh --action status
```

Windows側に配置した設定はWSL側に自動配布されません。両方で使う場合は各環境で実行します。
環境間のsymlinkやjunctionは作成しません。Cloudや別PCへの自動展開もしません。

## 配置先と変更対象

| 内容 | 配置先 |
|---|---|
| スキル本体、表示設定、参考資料 | `~/.agents/skills/astra-sol-orchestrator/` |
| モデル、推論量、並列数 | `$CODEX_HOME/config.toml` |
| 常時指示 | `$CODEX_HOME/AGENTS.md` または指示がある `AGENTS.override.md` |
| 5担当の TOML | `$CODEX_HOME/agents/` |
| 状態記録 | `$CODEX_HOME/astra-sol-orchestrator.state.json` |
| 復元記録 | `$CODEX_HOME/backups/astra-sol-orchestrator/<Backup ID>/journal.json` |

`CODEX_HOME` の既定値は `~/.codex` です。
Windowsのホームは通常`%USERPROFILE%`、WSLはLinuxユーザーのホームです。
`CODEX_HOME`は本人のホーム内にある専用ディレクトリの場合だけ使用します。
ホーム外、リポジトリ内、Skill領域と重なる場所、リンク経由の場所では停止します。
別のOSユーザー、システム領域、共有リポジトリ、共有VS Code設定は変更しません。
同じOSログインやホームのACLを他人と共有する運用まで完全隔離するものではありません。

旧版を検出した場合は、全対象の事前検証とバックアップ後に置き換えます。
v2.6.0 からは `sol_xhigh_*` 4担当を `astra_xhigh_*` に切り替え、`astra_ultra_specialist` は同名で更新します。プロジェクトで旧担当を指定している場合は、冒頭の表と照合してください。旧Skill名を使っている場合は状態記録と併せて移行します。
さらに古い既知のSol 5.6/Terra担当がある場合も、パッケージ所有を確認したものだけ退役します。
認証ファイル、会話履歴、無関係なSkillや個人エージェント、過去のZIPは削除しません。

## 設定マージ

```toml
model = "gpt-6.3-astra"
model_reasoning_effort = "ultra"

[agents]
enabled = true
max_concurrent_threads_per_session = 8
default_subagent_model = "gpt-6.3-astra"
default_subagent_reasoning_effort = "xhigh"
```

この例を既存ファイルに丸ごと追記しないでください。インストーラーが重複を避けてマージします。
v2.7.0 の標準設定はそのまま使えます。同じ構成での再実行は無変更です。

既存の `config.toml` の最上位に `model_reasoning_effort = "persistent"` があれば、更新時も撤去時もその値を残します。個人プロファイル内だけの指定は最上位に反映しません。

| 導入・更新前の最上位の設定 | 更新と再実行 | 通常の撤去 |
|---|---|---|
| `gpt-6.3-astra` と `persistent` | 両方を個人設定として保持。旧版の `ultra` を自分で変更した場合も同じ | 両方を残す |
| モデル未指定または別のモデルと `persistent` | `model` を `gpt-6.3-astra` に設定。親の設定のうち、このモデルだけを管理 | 追加・変更したモデルがそのままなら削除し、`persistent` を残す |
| 上記以外 | 上の例どおり親のモデルと `ultra` を設定 | 導入時のままの管理設定を削除 |

撤去後に最上位のモデル指定がなくなる場合は、実際に選ばれるモデルが Persistent に対応するか確かめてください。以前の別モデルに戻す場合は、通常撤去の代わりにモデルを変更した処理の Backup ID で[復元](#アンインストールと復元)します。

既存の個別上限1〜7は原則維持し、8より大きい場合は8にします。
既知のv1/v2.0.0が設定した旧既定4だけは8へ移します。意図的に4を維持したい場合も含め、
明示指定はWindowsの`-MaxParallel`、WSLの`--max-parallel`で1〜8を選べます。

```powershell
.\install.ps1 -DryRun -MaxParallel 8
.\install.ps1 -MaxParallel 8
```

```bash
bash ./install.sh --dry-run --max-parallel 8
bash ./install.sh --max-parallel 8
```

`agents.enabled=false`が明示されていれば、勝手に有効化せず停止します。
承認、sandbox、認証、MCP、コンテキストサイズ、個人プロファイル、プロジェクト設定は変更しません。
プロファイル・起動時指定・モデルピッカー等が既定値を上書きし得るため、実際の新しい会話も確認してください。

## 手編集・衝突がある場合

状態記録と既知の配布物のチェックサムで所有を確認します。旧配布物のUTF-8 BOM・CRLF差は許容します。
Skill・担当TOMLの手編集を検出すると標準では停止します。グローバルな `AGENTS.md`／`AGENTS.override.md` の管理マーカー内の文面は更新時に作り直します。残したい独自指示はマーカーの外に記載してください。確認後に手編集済みのSkill・担当TOMLを丸ごと置き換える場合は、
バックアップを作る明示オプションを使います。

```powershell
.\install.ps1 -DryRun -ReplaceModified
.\install.ps1 -ReplaceModified
```

```bash
bash ./install.sh --dry-run --replace-modified
bash ./install.sh --replace-modified
```

このオプションでも、無関係な同名ファイル、外部パス、リンク、不正TOML、壊れた管理マーカー、
管理ブロック外の旧担当への指示、競合する手動エージェント登録、明示無効化は突破しません。
インラインTOML表等の未対応レイアウトは、安全に部分編集できる通常の形式へ整理してください。

## Codex側での確認

更新後は Codex で**新しい会話**を開始します。既存会話のモデル・読み込み済み指示は変更されません。
モデル選択画面や CLI の `/status` で、親が GPT-6.3 Astra であり、意図したモードが有効か確かめます。インストーラーの `status` が確認する範囲はローカルファイルです。
Skillは引き続き`$astra-sol-orchestrator`で呼び出します。

最初は安全なテスト用リポジトリで、読み取りだけを依頼します。

```text
$astra-sol-orchestrator
このリポジトリを変更せずに調査してください。
現在選択した GPT-6.3 Astra の親から astra_xhigh_worker 2体に明示的に依頼し、
1体に構成、もう1体にテストの実行方法を調べさせてください。
今回は編集・テスト実行・再委譲は不要です。
両方の完了を待ち、参照ファイルを確認して結果を統合してください。
```

実行イベント・子のUI、CLIなら`/subagents`でGPT-6.3 Astra / xhighを確認します。
自己申告だけを証拠にしません。クライアントが情報を出さない場合は未確認と扱います。
追加の役割・8並列・段階停止のテストは`docs/SMOKE-TESTS.md`にあります。

## アンインストールと復元

Windows：

```powershell
.\install.ps1 -Action uninstall -DryRun
.\install.ps1 -Action uninstall
```

WSL：

```bash
bash ./install.sh --action uninstall --dry-run
bash ./install.sh --action uninstall
```

管理対象のSkill・5担当・管理ブロック・導入時の値のままの管理設定だけを削除します。
後から個人が変更した設定、無関係な設定、バックアップは残します。旧モデルや旧担当を自動復活させません。
旧版の状態記録がある場合は、更新前にこのアンインストーラーを使っても、その記録の所有範囲だけを扱います。

導入直前へ戻す場合は、表示された正確なBackup IDを指定します。任意パスは受け付けません。

```powershell
.\install.ps1 -Action restore -BackupId "表示されたBackup ID" -DryRun
.\install.ps1 -Action restore -BackupId "表示されたBackup ID"
```

```bash
bash ./install.sh --action restore --backup-id '表示されたBackup ID' --dry-run
bash ./install.sh --action restore --backup-id '表示されたBackup ID'
```

**restoreは指定した処理の直前へ戻すので、名称移行前のバックアップなら旧名も復元されます。**
通常の更新・アンインストールとは異なり、明示した操作直前へ戻すための機能です。
バックアップ後の手編集と衝突したら、手編集を消さず停止します。
名称移行より前の古いバックアップを使う場合は、先に今回の名称移行のBackup IDで旧名の状態へ戻してください。
新名が有効なまま旧名の古いアーカイブを重ねて復元する操作は停止します。旧アーカイブは元の場所から読めます。
通常の例外・Ctrl+Cでは元に戻すよう実装していますが、電源断・強制終了・ディスク故障等まで保証しません。
ロックが残ったら、別のインストーラーが動作中でないことを確認し、journalとエラーを保管してください。

バックアップは変更前のconfig.tomlを含みます。秘密情報が記載されていればそれも含まれるため公開しないでください。
POSIXでは新規配置に本人向け権限を使い、Windowsでは個人プロファイルの既存ACLを継承します。

## テストと限界

```powershell
py -3 -X utf8 -B -m unittest discover -s tests -v
```

```bash
python3 -B -m unittest discover -s tests -v
```

テストは一時ディレクトリ内のテスト用ホームを使い、実アカウント設定は変更しません。隣に `cross-model-workflow-installer` がある場合は、両方の設定の共存もテストします。
[検証結果](docs/TEST-REPORT.md)、[設計](docs/DESIGN.md)、[参照資料](docs/SOURCES.md)、[実機での確認手順](docs/SMOKE-TESTS.md)も参照してください。
モデルの実行は、同じ設定を読み込んだCodexの新しい会話で確認します。

## Codexへ貼り付ける導入プロンプト

次の依頼文だけで導入・更新作業を指示できます。実行する対象は今開いているWindowsまたはWSLの本人環境だけです。

```text
このフォルダのAstra Orchestrator v2.8.0を、今使っているWindowsまたはWSLの本人ユーザー領域へ導入してください。既存版があれば同梱インストーラーで更新してください。

完了条件は status の成功と、親・子が gpt-6.3-astra を使う設定になることです。親は ultra が既定です。config.toml の最上位に persistent があればその値を残してください。astra_ultra_specialist は ultra、ほかの4担当と既定の子は xhigh です。呼び出し名は $astra-sol-orchestrator、子の上限は8（既存の低い個人上限があればその値）です。

READMEと現在の設定を必要な範囲で確認し、Windowsでは .\install.ps1 -DryRun、WSLでは bash ./install.sh --dry-run を実行してください。予定がこの依頼の範囲なら、そのままDryRunを外して適用し、同じインストーラーのstatusで確認してください。環境や認証方法を変える必要がある場合や、手編集との衝突が見つかった場合は、その時点で理由と対象を報告してください。-ReplaceModifiedは使いません。

本人の既存Pythonと通常権限で、一つのインストーラーだけを実行してください。共有設定、別ユーザー、別のWindows／WSL環境、PATH、実行ポリシー、認証・承認・sandboxは対象外です。最後に版、モデルと推論量、実効上限、作成されたBackup ID、実際に確認できた範囲を伝えてください。モデルが実行時にも選択されたかは、新しいCodexセッションの表示で確認できた範囲を記載してください。
```

## Codexへ貼り付ける撤去・復元プロンプト

通常撤去には `uninstall`、更新直前の構成に戻す場合には該当のBackup IDを指定した `restore` を使用します。

```text
現在のWindowsまたはWSLの本人ユーザー領域から、このAstra Orchestratorを撤去してください。通常撤去では同梱インストーラーのuninstallを使います。私が「導入直前に戻す」と指定している場合は、代わりに指定のBackup IDでrestoreしてください。

Windowsの通常撤去は .\install.ps1 -Action uninstall -DryRun、WSLでは bash ./install.sh --action uninstall --dry-run で予定を確認してください。復元を指定した場合は -Action restore -BackupId または --action restore --backup-id と、その環境のDryRunを使ってください。復元先は指定した操作の直前で、当時のモデル、指示、担当名も対象です。IDが足りない場合は対象を確定するために確認してください。

対象はパッケージ所有物です。本人の手編集との衝突、所有不明なファイル、依頼外の変更があればその内容を示してください。それ以外はDryRunの結果を確認して適用し、バックアップを保持してください。最後に、実行した操作、撤去または復元した範囲、確認結果、残っている個人設定を報告してください。権限の拡張、共有設定の変更、旧版の手動再導入は対象外です。
```
