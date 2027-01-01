# 承認した項目を1件ずつ整理する

## 統合判定

- 本体と作業側で origin の取得・送信 URL が同じ1件であることを確認する。URL に含まれる認証情報は出力しない。別名のリモート、ミラー、URL の書き換え、フックによる追加の変更が疑われる場合は、影響を解明するまで保留する。
- `audit.py --online` の既定ブランチが実際の取り込み先であることを確かめる。`remote_head=null` は照会に完全一致する ref がなかったことを表す。権限や送信先が不明なら保留する。
- GitHub なら `gh api --paginate "repos/OWNER/REPO/pulls?state=open&per_page=100"` で全ページの head と base を調べる。`gh api "repos/OWNER/REPO/branches/ENCODED_BRANCH"` の名前、先端、protected と適用ルールも確認する。PR は `gh pr view NUMBER --repo OWNER/REPO --json state,mergedAt,headRefName,headRefOid,baseRefName,isCrossRepository,mergeCommit` で照合する。ほかのサービスでは同等の一次情報を使う。未完の依存関係や保護がある場合、確認できない場合は保留する。
- `ancestor=false` の場合、差分が空でも未統合として保留する。例外は同じリポジトリ・同じ枝・同じ取り込み先への squash 等が確認できた場合。マージ済み PR/MR の head SHA が作業側と存在するリモート先端に一致し、マージ結果の SHA が取り込み先に含まれることを `git merge-base --is-ancestor <マージ結果SHA> <取り込み先SHA>` の終了値 0 で確かめる。元の履歴を持つローカル枝は残す。archive で枝まで消えるおそれがあれば保留する。
- 終了済みの専用作業枝だけを候補にする。既定ブランチと同じ先端で始めた新規作業、マージ後の追加作業、再利用された枝を除く。

## 対象を固定する

承認行ごとにホスト、projectId と登録パス、workspaceId と親子関係、実パス、`audit.py --online` の全フィールド、送信先の公開可能な識別子、PR/MR、各操作を会話か依頼元の作業票に残す。未保存の作業や外部利用がないことも確認する。

**各変更の直前に**利用状況、対象 ID、実パス、ブランチと先端、取り込み先、送信先、保護と PR/MR を再確認する。直前の操作による消失を実測して差し引く。前提の変化、警告、コマンド失敗、タイムアウト、想定外の消失があればその行を止め、残ったものを調べる。影響を受けない承認済みの行は続けられる。

## Paseo を整理する

1. 登録と配下の一覧、エージェント、端末、スクリプト、予定を再確認する。`audit.py --online` が承認時と一致することを確かめる。Paseo が作った worktree は最後の参照を閉じると消え得る。連動して消えるものに未承認の項目があれば中止する。
2. 対象 workspace がある場合だけ自ホストの `archive_workspace({workspaceId})` または `paseo workspace archive <workspaceId> --json` を実行する。所属するエージェントや端末も対象になる。再取得して対象がアクティブ一覧から消え、ほかの登録が保たれたことを確認する。Git 登録・実体・枝を再照合する。
3. **登録解除の承認がある専用の一時プロジェクトだけ**を扱う。`paseo project ls --json` の ID と path が承認済み worktree と一致し、`list_workspaces(projectId=対象ID, includeBackground=true)` が `totalCount=0`、`hasMore=false` で、CLI にも配下や共有先がないことを直前に確認する。`paseo project delete <projectId> --json` を実行し、同じホストの一覧で ID の消失を確認する。本体の登録は残す。
4. 初めから空の一時登録だけを片付ける場合も、元の作業票や前回の結果で同一性・完了と専用用途を確認する。消えたパスだけでは判断しない。`--force`、警告の無視、Paseo DB の直接操作は禁止。project delete は配下全体に及ぶので一括アーカイブに使わない。

## Git に残った対象だけを整理する

信頼できる本体から実行する。以下の `REF` は `refs/heads/` で始まる完全名、`BRANCH` はその接頭辞を外した名前、`SHA` は承認済みの完全な先端。照合した各引数を独立した値として渡す。シェル文字列の組み立てや出力の直接実行を避ける。

1. **フォルダー**　Git 登録と実体が両方消えたら省く。両方残ったら `audit.py --online` を再実行し、全フィールドの一致と Paseo の参照がないことを確認して `git -C REPO worktree remove -- TREE` を実行する。Git 一覧と実パスの両方から消えたことを確認する。片方だけ残れば保留。通常のフォルダー削除、広域の `prune`、`--force` は使わない。
2. **枝の再確認**　本体の `git worktree list --porcelain -z` で同じ枝を使う作業がないこと、`git show-ref --verify --hash REF` と実際の取り込み先が承認時の SHA と一致することを確認する。`git remote get-url --all origin` と `git remote get-url --push --all origin` で一意の同じ送信先を照合し、`git ls-remote --symref origin HEAD REF` の完全名と SHA、ホスティングサービスの情報を取り直す。欠損や変更が想定外なら中止する。
3. **リモート枝**　存在し、削除が承認された場合だけ、次の引数で対象の1本を削除する。`--force-with-lease` には完全名と期待 SHA を必ず指定する。拒否されたときに条件を緩めない。`git ls-remote --exit-code --heads origin REF` の終了値 2 とサービス側で消失を確認する。通信失敗は成功扱いしない。

   ```python
   subprocess.run(["git", "-C", repo, "push", "--porcelain", "--no-follow-tags",
                   "--recurse-submodules=no", f"--force-with-lease={ref}:{sha}",
                   "origin", f":{ref}"], check=True, shell=False)
   ```

4. **ローカル枝**　承認がある場合だけ手順2を再確認する。本体の HEAD が取り込み先で、`git merge-base --is-ancestor SHA BASE_SHA` が終了値 0 であることも必要。`git -C REPO branch -d -- BRANCH` を実行し、`git show-ref --verify --quiet REF` の終了値 1 と一覧で消失を確認する。`-d` が拒否したら残す。`-D` や直接の ref 削除は使わない。

## 結果と再開

各行を「完了・一部完了・保留・対象外」に分け、登録、workspace、パス、ローカル枝、リモート枝ごとに「削除済み・アーカイブ済み・元からなし・残存・未確認」を報告する。途中で失敗したらパス、SHA、最後に確認した操作、理由と残りを伝える。再実行は新しい一覧から始める。前回の記録と同一で承認範囲にある残件だけを扱い、同名で再作成されたものや同一性を確認できないものは別件として保留する。
