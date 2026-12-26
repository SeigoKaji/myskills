# v2.7.0 と共通手順の検証結果

2026年12月12日。Linux の一時ホームで検証しました。個人の設定、実サービスのアカウントは使用していません。

## 自動テスト

| 対象 | 更新前 | 更新後 | 追加した確認 |
|---|---:|---:|---|
| [cross-model-workflow](../../cross-model-workflow-installer/README.md) | 4件 | 9件 | 両クライアントへの配布、旧モデル指定の解消、親と書き手の組み合わせ、別系列によるレビュー、起動設定 |
| Astra Orchestrator | 235件 | 252件 | v2.6.0 からの移行11件、共通手順との併用6件 |
| 合計 | 239件 | 261件 | 更新後の全件が Python 3.12.16 と 3.13.5 で成功 |

リポジトリのルートで次を実行すると、両方を併用するテストも含めて再確認できます。Windows で `python3` が使えない場合は、Python 3.11 以降の `python` または `py -3` を使います。

```bash
python3 -B -m unittest discover -s skills/cross-model-workflow-installer/tests -v
python3 -B -m unittest discover -s skills/astra-sol-orchestrator-installer/tests -v
```

## 移行とクライアントの読み込み

- 旧版の配布物から生成した `installed-v2.6.0.json` で、状態記録がある場合とない場合、BOM・CRLF、手編集や名前の衝突、各更新段階での失敗、再実行、撤去、復元を検証しました。自動テストでは既存の個人プロファイルやプロジェクトの登録先が変わらないことも確認しました。
- 別途、v2.6.0 のインストーラーと共通手順の旧版（`41b26b5`）を使い、旧版の導入順と新版の更新順を入れ替えた4通りで確認しました。更新後は両方とも再適用の差分がなく、個人の上限3と既存の常時指示を保持しました。共通手順を先に更新した2通りでは、後から適用した v2.7.0 の復元で直前のファイル内容が戻りました。逆順の2通りでは、共通手順が古い間だけ `status` が警告しました。
- Codex CLI 0.172.0-alpha.2 の `app-server --strict-config --print-startup-config` が成功しました。隔離した `config/read` で親は `gpt-6.3-astra / ultra`、子の既定は `gpt-6.3-astra / xhigh`、並列上限は3でした。`skills/list` は一時ホームの2スキルを有効として検出しました。

## 指示文に基づいて担当を選ぶテスト

2つの別セッションに、期待する担当を示さず各2件の依頼を渡しました。4件とも次の判断でした。実際に指定モデルを呼び出す試験は含みません。

| 依頼 | 親 | 書き手または相談員 | 独立レビュー |
|---|---|---|---|
| CSV の日時を既存設定にそろえる | Opus | 別の Astra / `xhigh` | 新規の Opus / `high` |
| 保存失敗後も入力を残して再試行する | Astra | Opus / `high` | 新規の Astra / `xhigh` |
| 1行の丸め処理とテストを変更する | Astra | 別の Astra / `xhigh` | 新規の Opus / `high` |
| 後戻りが難しいデータ移行を設計する | Astra | 読み取り専用の Opus と Neon | 設計だけで終了 |

## 検証の範囲

Windows、PowerShell、WSL の実機、Paseo 経由の委譲、各モデルの利用権と実行時の推論量は未確認です。クライアントで設定値を読めることと、モデルを実際に起動できることは別途確認が必要です。[実機での確認手順](SMOKE-TESTS.md)と[前版の結果](TEST-REPORT-v2.6.0.md)も参照してください。
