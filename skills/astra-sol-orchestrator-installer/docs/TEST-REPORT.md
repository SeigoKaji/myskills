# Astra Orchestrator v2.8.0 の検証結果

2026年12月26日、[共通の作業分担](../../cross-model-workflow-installer/README.md)と Astra Orchestrator をテストしました。テストには一時ホームを使い、両パッケージを併用する6件も確認しました。

| 環境 | 共通手順（43件） | Astra Orchestrator（265件） |
|---|---|---|
| Windows、Python 3.14.11 | 全件成功 | 262件成功、POSIX のリンクと権限に関する3件は対象外 |
| Ubuntu 24.04（WSL）、Python 3.12.3 | 42件成功、Windows 専用の1件は対象外 | 全件成功 |

各パッケージのディレクトリで、Windows では `python -X utf8 -B -m unittest discover -s tests` を実行しました。既定の文字コードが CP932 の場合、`-X utf8` を省くと既存テストの一部が日本語の README や旧版データを読み込めませんでした。WSL では両パッケージを一時ディレクトリにコピーし、各ディレクトリで `python3 -B -m unittest discover -s tests` を実行しました。

## 追加した13件の確認範囲

- [v2.7.0 の実際の導入結果](../tests/fixtures/installed-v2.7.0.json)から、標準設定の更新、再実行と復元、状態記録のない場合の移行、手編集との衝突を確認しました。
- 親を `persistent` に変えた場合は、直接撤去しても、更新と再実行を経て撤去しても、元からある Astra と `persistent` の組が残りました。インストーラーが補ったモデルは撤去で削除され、変更前の別モデルは更新時のバックアップから復元できました。
- プロファイルだけの指定、コメント、BOM と改行、`ultra` に戻した場合を確認しました。`status` は、親のモデルの欠落・不一致、子の既定値と5担当への `persistent` 指定を検出しました。

## Codex CLI での読み込み

一時ホームに両パッケージを導入し、親が `ultra` と `persistent` の2通りで Codex CLI 0.180.0 の `app-server --strict-config` が起動しました。`config/read` で親と既定の子のモデルが `gpt-6.3-astra`、親のモードが各設定どおり、子の既定が `xhigh` であることを確認しました。`skills/list` ではどちらの場合も両スキルを検出しました。

## 検証の範囲

Ubuntu 24.04（WSL）の Python 3.12.3 と PyYAML 6.0.1 で `quick_validate.py` によるスキルの形式検査も成功しました。以上は設定とスキルの読み込みまでの検証です。モデルに依頼を送って推論させる試験は含みません。実行時のモード、利用権、子の起動と指示変更の確認方法は[実機での確認手順](SMOKE-TESTS.md)を参照してください。

[前版の検証結果](TEST-REPORT-v2.7.0.md)
