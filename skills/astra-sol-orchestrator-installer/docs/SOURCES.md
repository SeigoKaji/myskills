# v2.8.0 の参照資料

2026年12月26日確認。OpenAI の説明、特定の版の実装、このパッケージの運用方針を区別します。クライアント、接続先、アカウントによって選べるモードが異なるため、利用時は各セッションの表示を確認してください。

## 公式ガイド

| 資料 | 反映した点 |
|---|---|
| [Models](https://learn.chatgpt.com/docs/models) | Ultra は子による並行作業、GPT-6.3 Astra の Persistent は複数工程の継続に向く。 |
| [Long-running work](https://learn.chatgpt.com/docs/long-running-work) | デスクトップでの選択、使用中の推論量の固定、同じターンでの途中指示と継続。目標、完了条件、待機対象、停止条件を具体化する。利用量が増える場合がある。 |
| [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) | Ultra 以外での明示的な分担依頼、担当別の TOML、既定値と継承の関係、実行状況の確認。 |
| [Codex CLI 0.178.0 のリリース](https://github.com/openai/codex/releases/tag/rust-v0.178.0)、[変更履歴](https://learn.chatgpt.com/docs/changelog) | 対応する対話セッションで [`/persistent`](https://github.com/openai/codex/pull/67312) はモードを切り替える。[`/goal`](https://github.com/openai/codex/pull/67314) だけを実行し、次に依頼を送っても Persistent を有効にできる。 |
| [GPT-6.3 ガイド](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#prompting-best-practices) | 成果と制約を明確にし、元に戻せる細部の判断を任せ、通常の利用経路で結果を確かめる。 |
| [Codex 設定リファレンス](https://developers.openai.com/codex/config-reference/) | 親と子の既定モデル、推論量、同時実行上限を指定する設定キー。 |

## Codex rust-v0.180.0 の実装

[モデル一覧](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/models-manager/models.json#L43-L74)では、`gpt-6.3-astra` の選択肢に `ultra` と `persistent` が別々にあります。[標準のサブエージェント v2 の処理](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/session/multi_agents.rs#L92-L130)で、既定では実効値が `ultra` なら `Proactive`、それ以外なら `ExplicitRequestOnly` が選ばれます。個別の設定やほかの版でも同じ動作になるとは限りません。

## このパッケージで決めたこと

親の既定を `ultra` とし、対応環境で `persistent` を選べるようにします。親は着手時と、途中で独立した作業が見つかったときに分担の効果を判断し、担当を明示して依頼します。通常の子の `xhigh`、重要な第二意見の `ultra`、最大8体、子の再委譲禁止はこのパッケージの方針です。

[共通手順の参照資料](../../cross-model-workflow-installer/README.md#モデルごとの依頼と検証)、[前版の検証結果](TEST-REPORT-v2.7.0.md)、[変更履歴](../CHANGELOG.md)も参照してください。
