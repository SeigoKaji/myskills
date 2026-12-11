# cross-model-workflow

Codex と Claude Code に共通の作業分担ルールを入れる。新規案件では、依頼を直接受けたセッションが親を務める。親は必要に応じて別のモデルに実装やレビューを任せる。

## インストールする環境を選ぶ

親になる Codex または Claude Code のプロセスが動く環境で `install.py` を実行する。Windows 版が親なら Windows の PowerShell、WSL 内の CLI が親ならその WSL ディストリビューションを使う。リポジトリの置き場所や端末アプリの種類が同じでも、Windows と WSL のホームは別である。両方を親として使う場合は、それぞれで実行する。

`cross-model-workflow/` が両ツールで使う共通のスキルである。`short.md` は各ツールの個人用指示ファイルに入れる常時指示である。`install.py` は Python 3.8 以降の標準ライブラリだけを使う。

## 変更予定を確認して反映する

以下のコマンドは、このリポジトリのルートで実行する。引数なしで実行すると、変更予定を表示するドライランになる。`CREATE` は新規作成、`UPDATE` は更新、`UNCHANGED` は変更不要を示す。

**Windows（PowerShell）**

```powershell
python .\skills\cross-model-workflow-installer\install.py
```

**WSL**

```bash
python3 ./skills/cross-model-workflow-installer/install.py
```

普段の設定から切り離して試すには、`--home PATH` で空の作業用ディレクトリを指定する。この指定がある実行では、`CODEX_HOME` と `CLAUDE_CONFIG_DIR` を参照せず、配置先を `PATH` の下に置く。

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

通常の配置先は次のとおりである。`~` はインストーラーを実行する環境のホームを示す。

| 対象 | スキルの配置先 | 常時指示の追記先 |
|---|---|---|
| Codex | `~/.agents/skills/cross-model-workflow/` | `$CODEX_HOME/AGENTS.md`。`CODEX_HOME` の既定値は `~/.codex`。同じ場所の `AGENTS.override.md` に指示があれば、そちらを使う。空白・改行だけの場合は `AGENTS.md` を使う。 |
| Claude Code | `$CLAUDE_CONFIG_DIR/skills/cross-model-workflow/` | `$CLAUDE_CONFIG_DIR/CLAUDE.md`。`CLAUDE_CONFIG_DIR` の既定値は `~/.claude`。 |

ドライランで対象パスを確認したら、`--home` を付けずに `--apply` で普段の環境に反映する。配置先に別の同名スキルがある場合や、既存の個人用指示ファイルを UTF-8 として読めない場合は処理を中止する。個人用指示ファイルでは、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までがインストーラーの管理範囲である。初回は範囲を追記し、更新時はその範囲を置き換える。

配置先にシンボリックリンクや Windows のジャンクションがあり、ドライランが止まった場合は、表示されたパスが指す実体を確認する。手動で管理しているリンクなら、その管理元に同じ変更を取り込む。

**Windows（PowerShell）**

```powershell
python .\skills\cross-model-workflow-installer\install.py --apply
```

**WSL**

```bash
python3 ./skills/cross-model-workflow-installer/install.py --apply
```

引数なしでもう一度実行し、対象が `UNCHANGED` になることを確かめる。次に使うツールで新しいセッションを開き、`cross-model-workflow` がスキル一覧に出ることと、個人用指示ファイルに追記された範囲があることを確かめる。モデル名、推論量、起動手段は [モデルとランチャーの表](cross-model-workflow/references/profiles.md) を参照する。

## 既存の Astra–Sol 指示との関係

既存の `Astra–Sol orchestration` 管理ブロックは、分担する作業の親を Astra としている。導入後は、Astra が依頼を直接受け、親として Sol への委譲を選んだときにそのブロックを適用する。この適用範囲は `short.md` から追記する。

新規案件では、最初に依頼を直接受けたセッションが親を務める。既存案件では、作業票（案件の記録）の親が担当を続ける。同じ案件を別の入口で開いた場合は相談に使う。親を交代するときは、人が引き継ぎを明示する。

プロジェクト固有の指示は個人用の指示より優先される。プロジェクト側にも「常に Astra を親にする」という規則がある場合は、その規則の管理元で「Astra が親で Sol を選んだ案件」に適用範囲を絞る。共有プロジェクトの規則変更はチームの手順に従う。

## 利用例

- **Astra が Opus に UI 実装を任せる。** Codex で Astra に「設定画面の UI を実装して。編集範囲を渡した上で Opus に任せ、差分と画面表示を確認して」と依頼する。Astra が親として結果を確認する。
- **Opus が Sol に実装を任せる。** Claude Code で Opus に「入力エラーの表示を修正して。Sol に実装と動作確認を任せて」と依頼する。Opus が親として差分と確認結果を受け取る。
- **個人の作業をローカル Git で完結させる。** 「個人用 `workspace` の変更を作業ブランチで実装し、別モデルに差分を確認させて」と依頼する。共有の `documents` を GitLab から取得している場合も、`workspace` は同じ親ディレクトリに独立した Git リポジトリとして置ける。GitHub や GitLab は、共有やレビューのためにリモートが必要な作業で使う。

```text
作業用ディレクトリ/
├── documents/           共有資料の GitLab リポジトリのクローン
├── workspace/           個人用のローカル Git リポジトリ
└── workspace-task/      workspace の作業用 worktree
```

Git の worktree は、同じリポジトリに属する別の作業ディレクトリである。作業先を `workspace` と同じ階層に置くなら、`workspace` のルートから `git worktree add -b task/example ../workspace-task HEAD` を実行する。起点は現在のコミットなので、先にブランチと `git status --short` を確認する。未使用のディレクトリとブランチ名を選ぶ。親ディレクトリも Git 管理下にある場合は、worktree を置く前に親リポジトリでの追跡状態を確認する。作業後は、人がレビューの結果を確認し、レビュー済みのコミットを元のローカルブランチにマージする。

## 手動で撤去する

1. 導入時に表示された各ツールの配置先で、`SKILL.md` が入った `cross-model-workflow/` を削除する。
2. 導入時に表示された個人用指示ファイルを開き、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までを目印の行ごと削除する。
