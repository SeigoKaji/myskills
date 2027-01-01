# cross-model-workflow

**1.4.1 で [Paseo v0.23.3 の委譲と結果回収](cross-model-workflow/references/profiles.md#paseo-で委譲する場合)の手順を更新した。** 委譲先のアカウントと権限を起動前に確かめ、追加依頼の完了は今回の応答と実行状態で判断する。担当の選び方やモデルの既定値は変わらない。

**1.4.0 から、Astra の親に [`persistent` を選べる](cross-model-workflow/references/profiles.md#astra-の親を選ぶ)。** 並行調査や分担には既定の `ultra` が向く。`persistent` は長い作業を工程ごとに検証しながら進めるときに向く。対応環境でセッションごとに選ぶと、途中の指示を反映して同じターンで作業を続けられる。トークンの消費量が増える場合がある。

このインストーラーはモデルや推論量の起動設定を変更しない。既存案件は作業票の親が続ける。どの設定でも、親は書き手とレビュアーを明示的に指定し、許可された段階と範囲を守る。

**1.3.0 から、Claude Code の担当に Opus 5.6 を指定する。** 推論量 `high` はこのプロジェクトの既定値である。

**1.2.0 から、どの変更をどこにマージするかは人が決め、承認した範囲を親がマージする。** 人が SHA を入力したり、コマンドを実行したりする必要はない。マージ、`push`、PR・MR の作成はそれぞれ承認が必要で、一度に依頼できる。

**1.1.1 で [Paseo v0.22.0 の購読方式](cross-model-workflow/references/profiles.md#paseo-で委譲する場合)に対応した。** 結果を待つ場合は、新しい担当の通知を起動時に購読する。既存の担当の結果を待つ場合は、追加依頼の前に購読を確認する。旧版の Paseo での動作は未確認である。

**1.1.0 から Antigravity の Gemini 4 Carbon / `high` も親になれる。** Opus や Carbon が親でも、通常の実装は別の Codex セッション（GPT-6.3 Astra / `xhigh`）に直接任せる。UI の状態管理などが主な難所なら Opus が実装する。

インストーラーを開くと、Codex、Claude Code、Antigravity それぞれの導入状態が分かる。**確認だけなら `0` で終了する。** 旧版から更新するには、メニューで `1` を選び、反映後に新規セッションを開く。

## メニューで導入・更新・アンインストールする

Python 3.8 以降を使う。追加のライブラリは不要である。利用するツールと同じ環境で、このフォルダー（`skills/cross-model-workflow-installer/`）を開く。

- **Windows** では `install.cmd` をダブルクリックする。PowerShell からは `python install.py` でも開ける。
- **WSL** では、使っているディストリビューションの端末で `python3 install.py` を実行する。

Windows と WSL ではホームが異なる。両方で使うなら、各環境で次の操作を繰り返す。

| 番号 | 操作 |
|---|---|
| `1` | 初回はインストールする。導入済みなら手元の配布版に更新し、不足したファイルも補う。 |
| `2` | 作業分担ルールをアンインストールする。ほかのスキルや個人用の指示は残す。 |
| `3` | 導入状態の詳細と、インストール・更新を選んだ場合の変更予定を確認する。 |
| `4` | 一覧で日時と操作を確認し、バックアップの番号を選んで操作の直前に戻す。 |
| `0` | メニューを終了する。 |

導入・更新とアンインストールは **Codex、Claude Code、Antigravity の3つ** をまとめて扱う。Antigravity を使っていなくても、導入・更新時に `~/.gemini/` がなければ作成し、`~/.gemini/GEMINI.md` に指示を書き込む。このファイルを共用するほかのツールにも指示が適用される場合がある。

対象のパスと変更予定を確認し、反映する場合だけ `y` を入力する。手動変更を検出した場合は、その上書きや削除についても確認を求める。処理が終わったら、利用するツールで新規セッションを開く。

## 既存の共有チェックアウトから更新する

インストーラーは手元の配布版と配置先を比較する。ネットワークから新版を自動取得する機能はない。

1. `main` の変更を取り込む場合は、リポジトリで `git status --short --branch` を実行する。現在のブランチが `main` で、作業ツリーに変更がないことを確認し、`git pull --ff-only` を実行する。Windows と WSL が同じ作業ツリーを使う場合、取得は 1 回でよい。作業ブランチを試す場合は、その作業ツリーを使う。
2. 各環境でメニューの `1` を選ぶ。旧版からの更新でも、先にアンインストールする必要はない。
3. メニューの `3` で各ツールの導入状態を確認する。

## 導入状態の読み方

| 表示 | 対処 |
|---|---|
| 未インストール | 導入するには `1` を選ぶ。 |
| インストール済み | 配布版と同じ版番号なら、更新は不要である。 |
| 更新あり | `1` で手元の配布版を反映する。「版情報なし」と出た場合も、更新時に版番号を記録する。 |
| 一部不足 | `3` で不足箇所を確かめ、`1` で補う。 |
| 手動変更 | 手編集を残すなら上書きや削除の確認で `N` を選ぶ。 |
| 競合 | 表示されたパスを調べ、同名の別スキルや壊れた管理範囲など、競合の原因を解消する。 |

「導入版の方が新しい」と出た場合、通常の更新は止まる。新しい版を使い続ける場合は、上書きの確認で `N` を選ぶ。

## コマンドで操作する

このフォルダーで、目的に合う行を選んで実行する。WSL では `python` を `python3` に読み替える。`--action` で操作を指定するとメニューを開かない。**`--apply` を付けた場合だけ設定を変更する。**

| 目的 | コマンド |
|---|---|
| 状態を調べる | `python install.py --action status` |
| 導入・更新の予定を確認する | `python install.py --action install --dry-run` |
| 導入・更新を反映する | `python install.py --action install --apply` |
| 削除予定を確認する | `python install.py --action uninstall` |
| アンインストールする | `python install.py --action uninstall --apply` |
| バックアップの一覧を見る | `python install.py --action restore` |
| 復元予定を確認する | `python install.py --action restore --backup-id ID` |
| 復元する | `python install.py --action restore --backup-id ID --apply` |

変更予定の `CREATE` は新規作成、`UPDATE` は更新、`DELETE` は削除、`UNCHANGED` は変更不要を示す。既存の指示ファイルに初めて追記する場合も `UPDATE` と表示する。

復元時は `ID` を一覧にあるバックアップ ID に置き換える。

`--action status` は、手動変更や競合がある場合や導入版の方が新しい場合に終了コード `1` を返す。`--replace-modified` を付けると、`install` では手編集の上書きと古い配布版への変更を、`uninstall` では手編集した管理対象の削除を許可する。この指定でも競合は解消しない。

引数なしで実行すると、入出力が端末ならメニューを開き、非対話環境なら導入・更新の予定を表示する。メニューを明示するには `--menu` を使う。従来の `python install.py --apply` も導入・更新に使える。

## アンインストールと復元の違い

**アンインストール**では、スキルの管理ファイルと個人用指示の管理範囲を取り除く。Codex では `AGENTS.md` と `AGENTS.override.md` の両方を調べる。個人用指示のファイル自体や、自分で追加したファイルは残る。指示の区切りに使った空行も残る場合がある。

**復元**では、選んだ操作を取り消す。たとえば更新前の版を使うには、更新時のバックアップを選ぶ。インストーラーは変更前のファイルを `~/.cross-model-workflow/backups/<ID>.json` に自動保存する。個人用指示を変更するときはファイル全体を暗号化せずに保存するため、バックアップの公開や共有は避ける。

復元対象のファイルが操作の直前とも直後とも異なる場合は、復元を中止する。たとえば、インストーラーが更新した `AGENTS.md` に後から個人用の指示を書き足した場合が該当する。配置先を変えた場合は、操作時の配置先に戻してから復元する。共通手順、Astra Orchestrator の順に同じ指示ファイルを更新し、両方を元に戻すときは、逆の順で復元する。

## スキルと指示の配置先を確認する

`~` はインストーラーを実行する環境のホームを示す。`cross-model-workflow/` が共通のスキルである。`short.md` の内容は各ツールの個人用指示ファイルに追記する。

| 対象 | スキルの配置先 | 常時指示の追記先 |
|---|---|---|
| Codex | `~/.agents/skills/cross-model-workflow/` | `$CODEX_HOME/AGENTS.md`。`CODEX_HOME` の既定値は `~/.codex`。同じ場所の `AGENTS.override.md` に指示があれば、そちらを使う。空白・改行だけの場合は `AGENTS.md` を使う。 |
| Claude Code | `$CLAUDE_CONFIG_DIR/skills/cross-model-workflow/` | `$CLAUDE_CONFIG_DIR/CLAUDE.md`。`CLAUDE_CONFIG_DIR` の既定値は `~/.claude`。 |
| Antigravity | `~/.gemini/config/skills/cross-model-workflow/` | [`~/.gemini/GEMINI.md`](https://antigravity.google/docs/rules/) |

[Antigravity CLI の読み込み順](https://antigravity.google/docs/customization-discovery/)では、`~/.gemini/antigravity-cli/skills/` や `~/.gemini/skills/` にある同名のスキルが優先される。インストーラーはこれらの場所に `cross-model-workflow/SKILL.md` があると警告する。警告が出たら、利用する環境で `agy` を開き、`/skills` で読み込み元を確かめる。

各スキルの配置先にある `.cross-model-workflow.json` には、配布版の番号と、内容の変化を検出するためのハッシュ値を記録する。個人用指示ファイルでは、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までを管理する。更新後も残したい指示はこの範囲の外に書く。

旧版の `SKILL.md` と版の記録がなく、有効な個人用指示に管理範囲だけが残っている場合は注意する。インストール時にその範囲を手動変更の確認なしで置き換える。

個人用指示ファイルを UTF-8 として読めない場合は処理を中止する。シンボリックリンクや Windows のジャンクションが原因で止まった場合は、表示されたパスが指す実体を確認する。手動で管理しているリンクなら、その管理元に同じ変更を取り込む。

### 普段の設定から切り離して試す

`--home PATH` に空の作業用ディレクトリを指定すると、配置先とバックアップを `PATH` の下に置く。この場合は `CODEX_HOME` と `CLAUDE_CONFIG_DIR` を参照しない。以下の例は、このフォルダーでテスト用のメニューを開く。

**Windows（PowerShell）**

```powershell
$testHome = Join-Path $env:TEMP ("cross-model-workflow-" + [guid]::NewGuid())
python install.py --home $testHome --menu
```

**WSL**

```bash
test_home=$(mktemp -d)
python3 install.py --home "$test_home" --menu
```

## Astra Orchestrator と併用する

新規案件では、下表のいずれかのモデルで依頼を直接受けたセッションが親を務める。Astra と Opus は、表にない推論量でも親になれる。親は共通の作業分担ルールに従い、書き手と独立レビューの担当を決める。Astra Orchestrator の「人によるマージ」は、人がマージの可否を最終判断することを指す。Astra の親が別の Astra に実装を任せる場合に限り、[Astra Orchestrator v2.8.0](../astra-sol-orchestrator-installer/README.md) を併用できる。既存の呼び出し名 `astra-sol-orchestrator` は更新のために維持する。併用時は同じブランチの共通手順、Astra Orchestrator の順に更新してから新規セッションを始める。このインストーラーはもう一方の設定や Paseo のプロファイルを書き換えない。

| 依頼を受けた親 | 通常の実装 | UI の状態管理などが主な難所 | 通常実装後の独立レビュー |
|---|---|---|---|
| GPT-6.3 Astra / `ultra`（既定）または `persistent` | 別の GPT-6.3 Astra / `xhigh` | Opus 5.6 / `high` | 新規の Opus 5.6 / `high` |
| Opus 5.6 / `high` | 別の GPT-6.3 Astra / `xhigh` | 条件を満たす親自身または別の Opus 5.6 / `high` | 新規の Opus 5.6 / `high` |
| Gemini 4 Carbon / `high` | 別の GPT-6.3 Astra / `xhigh` | Opus 5.6 / `high` | 新規の Opus 5.6 / `high` |

独立レビューの担当は書き手に応じて決める。Opus が書いた場合は新規の GPT-6.3 Astra / `xhigh` が独立レビューを行い、厳格なレビューでは `max` を使う。Gemini 4 Neon / `high` は設計相談だけを担当する。親は同じ案件の途中で自動的に交代しない。プロジェクトの指示や個人プロファイルで以前のモデルを指定している場合は、実際の起動設定を確認する。

読み取り専用のレビュー担当は所見を最終応答で返し、実装の許可を求めずに終了する。親は所見を受け取っただけでセッションを強制中断しない。中断やエラーがあれば、レビューがどこまで済んだかと、セッションがどう終わったかを分けて報告する。

## モデルごとの依頼と検証

[委譲例](cross-model-workflow/references/prompting.md)は次の公式資料を参考にした。このリポジトリの分担や推論量は利用環境に合わせた設定である。

- OpenAI の [Models](https://learn.chatgpt.com/docs/models) と [Long-running work](https://learn.chatgpt.com/docs/long-running-work) に、Ultra の並行作業と Persistent の継続動作、デスクトップアプリでの選び方がある。[Codex CLI 0.178.0](https://github.com/openai/codex/releases/tag/rust-v0.178.0) の対応セッションでは、[`/persistent`](https://github.com/openai/codex/pull/67312) でモードを切り替え、[`/goal`](https://github.com/openai/codex/pull/67314) でも有効にできる。[0.180.0 の変更履歴](https://learn.chatgpt.com/docs/changelog)には、`codex exec` に `--effort` が加わったとある。
- [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) と [Codex CLI 0.180.0 の実装](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/session/multi_agents.rs#L98-L132)を参照した。標準の分担設定（v2）では Ultra は自発的に委譲でき、ほかの推論量では明示した指示に従う。共通手順では常時指示とスキルの両方に分担を明記する。
- [OpenAI の GPT-6.3 ガイド](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#prompting-best-practices)を参考に、完了条件と裁量の範囲を伝え、根拠に基づく再検討を求める。
- [Opus 5.6 の活用法](https://claude.dev/blog/getting-the-most-out-of-opus-5-6/)に沿って、目的、合否の判定方法、検証の範囲を伝え、実装方法は任せる。複数の資料を渡すときは食い違いの報告も求める。
- [Opus 5.6 のプロンプトガイド](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6)に沿って、既存の指示は問題が見つかった箇所だけ調整する。API 向けの文例は Claude Code にそのまま追加せず、見た目の仕上げが重要なときだけ依頼に明記する。
- [Claude Code のベストプラクティス](https://code.claude.com/docs/en/best-practices)に沿って、実行したテストのコマンドと結果や、実際の画面での確認結果を求める。レビューでは差分とテストを仕様に照らす。
- [Gemini 4 Neon の開発者ガイド](https://docs.cloud.google.com/gemini/platform/models/guides/gemini-4-neon?hl=ja)と[エージェントの指示設計](https://ai.google.dev/gemini-api/docs/prompting-strategies#agentic-workflows)を参考に、計画の前提と見直し条件を求める。
- [Paseo の MCP 仕様](https://paseo.sh/docs/mcp)と、[v0.22.0](https://github.com/getpaseo/paseo/tree/v0.22.0)、[v0.23.0](https://github.com/getpaseo/paseo/tree/v0.23.0)、[v0.23.2](https://github.com/getpaseo/paseo/tree/v0.23.2)、[v0.23.3](https://github.com/getpaseo/paseo/tree/v0.23.3) の各タグを調べた。[通知の購読](https://github.com/getpaseo/paseo/pull/13335)は v0.22.0 で導入済みである。委譲手順は v0.23.3 の [ツール定義](https://github.com/getpaseo/paseo/blob/v0.23.3/packages/server/src/server/agent/tools/paseo-tools.ts)、[モードの選択](https://github.com/getpaseo/paseo/blob/v0.23.3/packages/server/src/server/agent/create-agent-mode.ts)、[別ホストでの起動](https://github.com/getpaseo/paseo/blob/v0.23.3/packages/server/src/server/agent/host-operations/index.ts)、[状態の生成](https://github.com/getpaseo/paseo/blob/v0.23.3/packages/server/src/server/agent/agent-projections.ts)に合わせた。
- 実機では Windows の同一ホストで Paseo v0.23.3 を使い、委譲、購読、`queue` による追加依頼を確認した。通知で途切れた長文も履歴から回収できた。Codex の読み取り専用設定は起動記録まで確認した。書き込みが拒否されるかは試していない。旧版、別ホスト、複数アカウント、障害時の復旧は実機未確認である。

## 利用例

Codex の Astra、Claude Code の Opus、Antigravity の Carbon のいずれにも、普段どおりに成果を頼めばよい。担当を指定すると、その指定を優先する。モデルと推論量の組み合わせ、起動方法は[モデルと実行環境の設定](cross-model-workflow/references/profiles.md)を参照する。

- **Opus や Carbon から通常の実装を頼む。** 「CSV 出力の日時を既存のタイムゾーン設定にそろえて。各出力経路で確認して」と依頼する。依頼を受けた Opus や Carbon が親を務め、Codex の GPT-6.3 Astra / `xhigh` に直接実装を任せる。Astra は再委譲せず、結果を元の親へ返す。
- **Codex の Astra から画面状態の実装を頼む。** 「設定の保存に失敗しても入力を残し、そのまま再試行できるようにして」と依頼する。Astra が親を務め、画面状態が主な難所なので Opus 系列の子セッションに実装を任せる。同じ依頼を Claude Code の Opus に出した場合は、親が自分で実装するか、同系列の子セッションに任せる。
- **個人の作業をローカル Git で完結させる。** 「個人用 `workspace` の変更を作業ブランチで実装し、別モデルに差分を確認させて」と依頼する。共有の `documents` を GitLab から取得している場合も、`workspace` は同じ親ディレクトリに独立した Git リポジトリとして置ける。GitHub や GitLab は、共有やレビューのためにリモートが必要な作業で使う。

| 同じ親ディレクトリに置くフォルダー | 用途 |
|---|---|
| `documents/` | 共有資料の GitLab リポジトリのクローン |
| `workspace/` | 個人用のローカル Git リポジトリ |
| `workspace-task/` | `workspace` の作業用 worktree |

Git の worktree は、同じリポジトリに属する別の作業ディレクトリである。作業先を `workspace` と同じ階層に置くなら、`workspace` のルートから `git worktree add -b task/example ../workspace-task HEAD` を実行する。起点は現在のコミットなので、先にブランチと `git status --short` を確認する。未使用のディレクトリとブランチ名を選ぶ。親ディレクトリも Git 管理下にある場合は、worktree を置く前に親リポジトリでの追跡状態を確認する。

たとえば、親が `workspace` の変更内容、レビュー済みの SHA、テストとレビューの結果を示したら、「その変更をローカルの `main` にマージして」と頼める。親はレビュー済みの SHA を `--ff-only` で取り込み、結果を確認して報告する。この依頼だけでは `push` しない。

実装前にマージまで承認した場合、対象と取り込み先が依頼どおりで、差分が承認範囲内なら再度の確認は不要である。承認時に未確定だった SHA だけは、レビュー完了時に確定する。承認後に対象や取り込み先、確定済みの差分や SHA が変わった場合は、親が必要な検証をやり直し、人に再承認を求める。

## 設定の反映と実装の委譲を確かめる

1. 新規セッションのスキル一覧で `cross-model-workflow` を探す。メニューの `3` で示した個人用指示ファイルを開き、管理範囲の内容を `short.md` と照合する。
   - Paseo では `get_agent_status` の `snapshot.model` と `snapshot.effectiveThinkingOptionId` を指定値と照合する。Astra の親で Persistent を選んだ場合は `gpt-6.3-astra` と `persistent`、Opus の委譲先では `claude-opus-5-6` と `high` になっているかを確かめる。
   - Paseo で Carbon を親にする場合の起動例は `provider` が `antigravity/gemini-4-carbon`、推論量が `high` である。起動後は `snapshot.provider` を利用先のプロバイダー ID と照合し、`snapshot.model` が `gemini-4-carbon`、`snapshot.effectiveThinkingOptionId` が `high` かを確かめる。`Orchestrator (Carbon)` は別のモデルである。
   - Paseo の表示には設定値も含まれる。実際のモデルと推論量は、対象セッションの実行記録（Codex の `turn_context`、Claude の応答履歴など）で別に確かめる。確認できない項目は未確認と記し、指定と食い違う場合は作業を止める。
2. 検証用のリポジトリで、モデルやスキルの名前を出さずに設計を頼む。たとえば「CSV 出力の日時を既存のタイムゾーン設定にそろえる案を設計して。各出力経路とテストを調べて。今回は設計まで」と依頼する。設計を受け取ったら、対象のコードに差分がないことを確かめる。
3. 同じ親に「その方針で実装して。各出力経路で確認して」と頼む。親に子のセッション ID（Paseo ではエージェント ID）を示してもらい、実際のモデル `gpt-6.3-astra` と推論量 `xhigh` を実行記録で確かめる。子の報告にある変更ファイルを差分と照合し、テスト結果を確認する。
   直前に親が「この方針で実装してよいですか」と聞いた場合は、「はい、お願いします」でも実装を依頼できる。
4. `persistent` では、実装中に「どこまで確認できた？」と尋ねる。回答後も同じ親が残件を進め、同じ実装を重ねて依頼しないことを確認する。テストと別系列の独立レビューが最終版の SHA を対象にしていることを確かめる。
