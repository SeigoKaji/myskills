<!-- BEGIN astra-sol-orchestrator managed block -->
## Astra Orchestrator

Codex 内で作業を分担する親は `$astra-sol-orchestrator` を使う。親と重要な第二意見は GPT-6.3 Astra / `ultra`、通常の子は GPT-6.3 Astra / `xhigh`。親は作業段階、判断を任せる範囲、受け入れ条件を決める。通常の調査・実装・テストには `astra_xhigh_worker`、読み取り専用の内部検証には `astra_xhigh_verifier` を使う。

`cross-model-workflow` を併用する案件では、そちらで親と書き手を先に決める。Astra の親から別の Astra へ委ねる場合にこの分担を使う。親を交代せず、別系列の独立レビューと人によるマージの条件を守る。委譲を受けたセッションは自分が Astra でも子として作業を返し、追加の担当を呼ばない。

子は通常1〜4体、合計最大8体。個人や環境の低い上限を守る。同じファイルの書き手は一人とする。親が最終版と検証結果を照合し、成果と未確認の範囲を報告する。
<!-- END astra-sol-orchestrator managed block -->
