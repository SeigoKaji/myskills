# v2.7.0 の参照資料

次の表は2026年12月12日時点のものです。推論量の割り当て、子の上限、担当の分け方はこのパッケージの運用方針です。

| 資料 | 反映した点 |
|---|---|
| [OpenAI の GPT-6.3 ガイド](https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.3-astra#prompting-best-practices) | 成果と制約を指定し、可逆な細部の判断を任せる。別の手段で調査を続け、異論は根拠を照合して判断する。成果物を実際の利用経路で確認する。 |
| [Codex のモデル一覧（rust-v0.177.3）](https://github.com/openai/codex/blob/rust-v0.177.3/codex-rs/models-manager/models.json) | `gpt-6.3-astra` と Codex の `xhigh`、`max`、`ultra` を確認。利用環境で選べる値はクライアントの表示でも確かめる。 |
| [Codex のサブエージェント](https://learn.chatgpt.com/docs/agent-configuration/subagents) | 担当ごとの TOML、親から継承する権限、起動した子の確認方法。 |
| [Codex 設定リファレンス](https://developers.openai.com/codex/config-reference/) | 親と子の既定モデル、推論量、同時実行上限を指定する設定キーの参照先。 |

[旧版の検証結果](TEST-REPORT-v2.6.0.md)と[変更履歴](../CHANGELOG.md)には、旧モデルと旧担当の名前も残しています。

## 現行の共通手順

Opus 5.6 と Gemini 4 Neon の資料は[共通手順の参照先](../../cross-model-workflow-installer/README.md#モデルごとの依頼と検証)にまとめました。
