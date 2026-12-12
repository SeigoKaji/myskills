# cross-model-workflow

Codex と Claude Code に共通の作業分担ルールを入れる。新規案件では、依頼を直接受けたセッションが親を務める。親は必要に応じて別のモデルに実装やレビューを任せる。

## インストールする環境を選ぶ

親になる Codex または Claude Code のプロセスが動く環境で `install.py` を実行する。Windows 版が親なら Windows の PowerShell、WSL 内の CLI が親ならその WSL ディストリビューションを使う。リポジトリの置き場所や端末アプリの種類が同じでも、Windows と WSL のホームは別である。両方を親として使う場合は、それぞれで実行する。

`cross-model-workflow/` が両ツールで使う共通のスキルである。`short.md` は各ツールの個人用指示ファイルに入れる常時指示である。`install.py` は Python 3.8 以降の標準ライブラリだけを使う。

## 既存の共有チェックアウトから更新する

作業ブランチを試す場合は、そのブランチの作業ツリーで以下のインストーラーを実行する。main に統合済みの変更を取り込むときは、次の例と同じパスへ `cd` する。`git status --short --branch` で `main` にいることと、作業ツリーに変更がないことを確認してから、`git pull --ff-only` を実行する。Windows と WSL が同じチェックアウトを使う場合、ここまでの作業は片方の端末で 1 回行えばよい。

以下のコマンドは、Codex または Claude Code の CLI が動く環境で実行する。Windows と WSL の両方で CLI を使う場合は、それぞれで実行する。初回インストールも同じ手順で進める。パスは実際の配置に合わせる。

コマンドは 1 行ずつ順に実行する。最初のプレビューで対象パスを確認してから、`--apply` で設定を反映する。`CREATE` は新規作成、`UPDATE` は更新、`UNCHANGED` は変更不要を示す。最後のプレビューで対象がすべて `UNCHANGED` になることを確かめる。

**Windows（PowerShell）**

```powershell
cd 'C:\work\98_mytools\myskills'
python .\skills\cross-model-workflow-installer\install.py
python .\skills\cross-model-workflow-installer\install.py --apply
python .\skills\cross-model-workflow-installer\install.py
```

**WSL**

```bash
cd /mnt/c/work/98_mytools/myskills
python3 ./skills/cross-model-workflow-installer/install.py
python3 ./skills/cross-model-workflow-installer/install.py --apply
python3 ./skills/cross-model-workflow-installer/install.py
```

設定を反映した後は、利用している Codex と Claude Code のそれぞれで新規セッションを開く。

## インストーラーの配置先を確認する

通常の配置先は次のとおりである。`~` はインストーラーを実行する環境のホームを示す。

| 対象 | スキルの配置先 | 常時指示の追記先 |
|---|---|---|
| Codex | `~/.agents/skills/cross-model-workflow/` | `$CODEX_HOME/AGENTS.md`。`CODEX_HOME` の既定値は `~/.codex`。同じ場所の `AGENTS.override.md` に指示があれば、そちらを使う。空白・改行だけの場合は `AGENTS.md` を使う。 |
| Claude Code | `$CLAUDE_CONFIG_DIR/skills/cross-model-workflow/` | `$CLAUDE_CONFIG_DIR/CLAUDE.md`。`CLAUDE_CONFIG_DIR` の既定値は `~/.claude`。 |

配置先に別の同名スキルがある場合や、既存の個人用指示ファイルを UTF-8 として読めない場合は、インストーラーが処理を中止する。個人用指示ファイルでは、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までがインストーラーの管理範囲である。初回は範囲を追記し、更新時はその範囲を置き換える。

配置先にシンボリックリンクや Windows のジャンクションがあり、ドライランが止まった場合は、表示されたパスが指す実体を確認する。手動で管理しているリンクなら、その管理元に同じ変更を取り込む。

### 普段の設定から切り離して試す

リポジトリのルートで `--home PATH` に空の作業用ディレクトリを指定する。この指定がある実行では、`CODEX_HOME` と `CLAUDE_CONFIG_DIR` を参照せず、配置先を `PATH` の下に置く。

**Windows（PowerShell）**

```powershell
$testHome = Join-Path $env:TEMP ("cross-model-workflow-" + [guid]::NewGuid())
python .\skills\cross-model-workflow-installer\install.py --home $testHome --apply
```

**WSL**

```bash
test_home=$(mktemp -d)
python3 ./skills/cross-model-workflow-installer/install.py --home "$test_home" --apply
```

## Astra Orchestrator と併用する

この手順は、書き手の選択、案件の親、独立レビュー、マージを決める。Codex 内での担当分けには、[Astra Orchestrator v2.7.0](../astra-sol-orchestrator-installer/README.md) を併用できる。既存の呼び出し名 `astra-sol-orchestrator` は更新のために維持する。旧版を使っている環境では両方を更新してから新規セッションを始める。このインストーラーはもう一方の設定や Paseo のプロファイルを書き換えない。

| 依頼を受けた親 | 通常の実装 | UI の状態管理などが主な難所 | 通常実装後の独立レビュー |
|---|---|---|---|
| GPT-6.3 Astra / `ultra` | 別の GPT-6.3 Astra / `xhigh` | Opus 5.5 / `high` | 新規の Opus 5.5 / `high` |
| Opus 5.5 / `high` | 別の GPT-6.3 Astra / `xhigh` | 条件を満たす親自身または別の Opus 5.5 / `high` | 新規の Opus 5.5 / `high` |

Opus が書いた場合は新規の GPT-6.3 Astra / `xhigh` が独立レビューを行い、厳格なレビューでは `max` を使う。Gemini 4 Neon / `high` は設計相談を担当する。親は同じ案件の途中で自動的に交代しない。プロジェクトの指示や個人プロファイルで以前のモデルを指定している場合は、実際の起動設定を確認する。

## モデルごとの依頼と検証

[委譲例](cross-model-workflow/references/prompting.md)は次の公式資料を参考にした。このリポジトリの分担や推論量は利用環境に合わせた設定である。

- [OpenAI の GPT-6.3 ガイド](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#prompting-best-practices)を参考に、完了条件と裁量の範囲を伝え、根拠に基づく再検討を求める。
- [Claude Opus 5.5 へのプロンプティング](https://platform.claude.com/docs/ja/build-with-claude/prompt-engineering/prompting-claude-opus-5-5)を参考に、無人実行の途中報告と完了を区別する。
- [Gemini 4 Neon の開発者ガイド](https://docs.cloud.google.com/gemini/platform/models/guides/gemini-4-neon?hl=ja)と[エージェントの指示設計](https://ai.google.dev/gemini-api/docs/prompting-strategies#agentic-workflows)を参考に、計画の前提と見直し条件を求める。
- [Paseo の MCP 仕様](https://paseo.sh/docs/mcp)で起動時のモデル、推論量、ワークスペース、結果の取得方法を確認できる。

## 利用例

Codex の Astra と Claude Code の Opus のどちらでも、普段どおりに成果を頼めばよい。担当を指定すると、その指定を優先する。モデルと推論量の組み合わせ、起動方法は[モデルと実行環境の設定](cross-model-workflow/references/profiles.md)を参照する。

- **Claude Code の Opus から通常の実装を頼む。** 「CSV 出力の日時を既存のタイムゾーン設定にそろえて。各出力経路で確認して」と依頼する。Opus が親を務め、実装は GPT-6.3 Astra / `xhigh` の子セッションに任せる。Codex の Astra から同じ依頼を始めた場合も、親が別の Astra に実装を任せる。
- **Codex の Astra から画面状態の実装を頼む。** 「設定の保存に失敗しても入力を残し、そのまま再試行できるようにして」と依頼する。Astra が親を務め、画面状態が主な難所なので Opus 系列の子セッションに実装を任せる。同じ依頼を Claude Code の Opus に出した場合は、親が自分で実装するか、同系列の子セッションに任せる。
- **個人の作業をローカル Git で完結させる。** 「個人用 `workspace` の変更を作業ブランチで実装し、別モデルに差分を確認させて」と依頼する。共有の `documents` を GitLab から取得している場合も、`workspace` は同じ親ディレクトリに独立した Git リポジトリとして置ける。GitHub や GitLab は、共有やレビューのためにリモートが必要な作業で使う。

| 同じ親ディレクトリに置くフォルダー | 用途 |
|---|---|
| `documents/` | 共有資料の GitLab リポジトリのクローン |
| `workspace/` | 個人用のローカル Git リポジトリ |
| `workspace-task/` | `workspace` の作業用 worktree |

Git の worktree は、同じリポジトリに属する別の作業ディレクトリである。作業先を `workspace` と同じ階層に置くなら、`workspace` のルートから `git worktree add -b task/example ../workspace-task HEAD` を実行する。起点は現在のコミットなので、先にブランチと `git status --short` を確認する。未使用のディレクトリとブランチ名を選ぶ。親ディレクトリも Git 管理下にある場合は、worktree を置く前に親リポジトリでの追跡状態を確認する。作業後は、人がレビューの結果を確認し、レビュー済みのコミットを元のローカルブランチにマージする。

## 設定の反映と実装の委譲を確かめる

1. 新規セッションのスキル一覧で `cross-model-workflow` を探す。ドライランに出た個人用指示ファイルを開き、管理範囲の内容を `short.md` と照合する。ここまでで設定の反映を確認できる。
2. 検証用のリポジトリで、モデルやスキルの名前を出さずに設計を頼む。たとえば「CSV 出力の日時を既存のタイムゾーン設定にそろえる案を設計して。各出力経路とテストを調べて。今回は設計まで」と依頼する。設計を受け取ったら、対象のコードに差分がないことを確かめる。
3. 同じ親に「その方針で実装して。各出力経路で確認して」と頼む。親に子のセッション ID（Paseo ではエージェント ID）を示してもらい、実際のモデル `gpt-6.3-astra` と推論量 `xhigh` を起動記録で確かめる。子の報告にある変更ファイルを差分と照合し、テスト結果を確認する。
   直前に親が「この方針で実装してよいですか」と聞いた場合は、「はい、お願いします」でも実装を依頼できる。

## 手動で撤去する

1. 導入時に表示された各ツールの配置先で、`SKILL.md` が入った `cross-model-workflow/` を削除する。
2. 導入時に表示された個人用指示ファイルを開き、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までを目印の行ごと削除する。
