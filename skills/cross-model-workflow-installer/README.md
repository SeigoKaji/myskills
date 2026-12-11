# cross-model-workflow

Codex と Claude Code に共通の作業分担ルールを入れる。新規案件では、依頼を直接受けたセッションが親を務める。親は必要に応じて別のモデルに実装やレビューを任せる。

## インストールする環境を選ぶ

親になる Codex または Claude Code のプロセスが動く環境で `install.py` を実行する。Windows 版が親なら Windows の PowerShell、WSL 内の CLI が親ならその WSL ディストリビューションを使う。リポジトリの置き場所や端末アプリの種類が同じでも、Windows と WSL のホームは別である。両方を親として使う場合は、それぞれで実行する。

`cross-model-workflow/` が両ツールで使う共通のスキルである。`short.md` は各ツールの個人用指示ファイルに入れる常時指示である。`install.py` は Python 3.8 以降の標準ライブラリだけを使う。

## 既存の共有チェックアウトから更新する

公開済みの変更を取り込むときは、次の例と同じパスへ `cd` する。`git status --short --branch` で `main` にいることと、作業ツリーに変更がないことを確認してから、`git pull --ff-only` を実行する。Windows と WSL が同じチェックアウトを使う場合、ここまでの作業は片方の端末で 1 回行えばよい。作業ツリーの変更を試すときは `git pull` を省き、次の `cd` にその作業ツリーのルートを指定する。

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

## 既存の Astra–Sol 指示との関係

既存の `Astra–Sol orchestration` 管理ブロックは、分担する作業の親を Astra としている。導入後は、Astra が依頼を直接受け、親として Sol への委譲を選んだときにそのブロックを適用する。この適用範囲は `short.md` から追記する。

新規案件では、最初に依頼を直接受けたセッションが親を務める。既存案件では、作業票（案件の記録）の親が担当を続ける。同じ案件を別の入口で開いた場合は相談に使う。親を交代するときは、人が引き継ぎを明示する。

プロジェクト固有の指示は個人用の指示より優先される。プロジェクト側にも「常に Astra を親にする」という規則がある場合は、その規則の管理元で「Astra が親で Sol を選んだ案件」に適用範囲を絞る。共有プロジェクトの規則変更はチームの手順に従う。

## 利用例

Codex の Astra と Claude Code の Opus のどちらでも、普段どおりに成果を頼めばよい。担当を指定すると、その指定を優先する。モデルと推論量の組み合わせ、起動方法は[モデルと実行環境の設定](cross-model-workflow/references/profiles.md)を参照する。

- **Claude Code の Opus から通常の実装を頼む。** 「CSV 出力の日時を既存のタイムゾーン設定にそろえて。各出力経路で確認して」と依頼する。Opus が親を務め、実装は GPT-6.2 Sol / `xhigh` の子セッションに任せる。Codex の Astra から同じ依頼を始めた場合も、親が Sol に実装を任せる。
- **Codex の Astra から画面状態の実装を頼む。** 「設定の保存に失敗しても入力を残し、そのまま再試行できるようにして」と依頼する。Astra が親を務め、画面状態が主な難所なので Opus 系列の子セッションに実装を任せる。同じ依頼を Claude Code の Opus に出した場合は、親が自分で実装するか、同系列の子セッションに任せる。
- **個人の作業をローカル Git で完結させる。** 「個人用 `workspace` の変更を作業ブランチで実装し、別モデルに差分を確認させて」と依頼する。共有の `documents` を GitLab から取得している場合も、`workspace` は同じ親ディレクトリに独立した Git リポジトリとして置ける。GitHub や GitLab は、共有やレビューのためにリモートが必要な作業で使う。

```text
作業用ディレクトリ/
├── documents/           共有資料の GitLab リポジトリのクローン
├── workspace/           個人用のローカル Git リポジトリ
└── workspace-task/      workspace の作業用 worktree
```

Git の worktree は、同じリポジトリに属する別の作業ディレクトリである。作業先を `workspace` と同じ階層に置くなら、`workspace` のルートから `git worktree add -b task/example ../workspace-task HEAD` を実行する。起点は現在のコミットなので、先にブランチと `git status --short` を確認する。未使用のディレクトリとブランチ名を選ぶ。親ディレクトリも Git 管理下にある場合は、worktree を置く前に親リポジトリでの追跡状態を確認する。作業後は、人がレビューの結果を確認し、レビュー済みのコミットを元のローカルブランチにマージする。

## 設定の反映と実装の委譲を確かめる

1. 新規セッションのスキル一覧で `cross-model-workflow` を探す。ドライランに出た個人用指示ファイルを開き、管理範囲の内容を `short.md` と照合する。ここまでで設定の反映を確認できる。
2. 検証用のリポジトリで、モデルやスキルの名前を出さずに設計を頼む。たとえば「CSV 出力の日時を既存のタイムゾーン設定にそろえる案を設計して。各出力経路とテストを調べて。今回は設計まで」と依頼する。設計を受け取ったら、対象のコードに差分がないことを確かめる。
3. 同じ親に「その方針で実装して。各出力経路で確認して」と頼む。親に子のセッション ID（Paseo ではエージェント ID）を示してもらい、実際のモデル `gpt-6.2-sol` と推論量 `xhigh` を起動記録で確かめる。子の報告にある変更ファイルを差分と照合し、テスト結果を確認する。
   直前に親が「この方針で実装してよいですか」と聞いた場合は、「はい、お願いします」でも実装を依頼できる。

## 手動で撤去する

1. 導入時に表示された各ツールの配置先で、`SKILL.md` が入った `cross-model-workflow/` を削除する。
2. 導入時に表示された個人用指示ファイルを開き、`<!-- cross-model-workflow:begin -->` から `<!-- cross-model-workflow:end -->` までを目印の行ごと削除する。
