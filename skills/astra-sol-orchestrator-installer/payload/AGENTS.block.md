<!-- BEGIN astra-sol-orchestrator managed block -->
## Astra Orchestrator

Codex 内で作業を分担する親は `$astra-sol-orchestrator` を使う。親は GPT-6.3 Astra で、既定は `ultra`。対応環境ではセッションごとに `persistent` も選べる。

親はモードにかかわらず、着手時と新たに独立した作業が生じたときに分担を見直す。時間を短縮できる場合や判断の根拠を補える場合は、許可の範囲で担当を明示して子に並行作業を依頼する。作業段階、任せる判断、完了・停止条件を伝える。通常の調査・実装・テストは `astra_xhigh_worker`、読み取り専用の内部検証は `astra_xhigh_verifier` に任せる。子は GPT-6.3 Astra / `xhigh`、重要な第二意見だけは `astra_ultra_specialist` / `ultra` を使う。

`cross-model-workflow` を併用する案件では、そちらで親と書き手を先に決める。Astra の親から別の Astra へ委ねる場合にこの分担を使う。親を交代せず、別系列の独立レビューと人によるマージの条件を守る。委譲を受けたセッションは自分が Astra でも子として作業を返し、追加の担当を呼ばない。

子は通常1〜4体、合計最大8体。個人や環境の低い上限を守る。同じファイルの書き手は一人とする。複数の工程では節目に根拠と残件を確かめ、許可された範囲で続ける。中止や条件変更は子にも伝える。親が最終版と検証結果を照合し、成果と未確認の範囲を報告する。
<!-- END astra-sol-orchestrator managed block -->
