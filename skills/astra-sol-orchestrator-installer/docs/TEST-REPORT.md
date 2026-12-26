# Astra Orchestrator v2.8.0 の検証結果

2026年12月26日、Windows の Python 3.14.11 で、265件中262件が成功しました。残る3件は POSIX のシンボリックリンクと権限に関するテストで、Windows では対象外です。テスト用の一時ホームを使いました。

`skills/astra-sol-orchestrator-installer` で次のコマンドを実行しました。隣に [共通の作業分担](../../cross-model-workflow-installer/README.md) がある状態で、両パッケージを併用する6件も含めています。

```powershell
python -X utf8 -B -m unittest discover -s tests
```

Windows の既定の文字コードが CP932 の環境では、`-X utf8` を省くと既存テストの一部が日本語の README や旧版データを読み込めませんでした。上の指定で UTF-8 として読み込み、全対象の成功を確認しました。

## 追加した13件の確認範囲

- [v2.7.0 の実際の導入結果](../tests/fixtures/installed-v2.7.0.json)から、標準設定の更新、再実行と復元、状態記録のない場合の移行、手編集との衝突を確認しました。
- 親を `persistent` に変えた場合は、直接撤去しても、更新と再実行を経て撤去しても、元からある Astra と `persistent` の組が残りました。インストーラーが補ったモデルは撤去で削除され、変更前の別モデルは更新時のバックアップから復元できました。
- プロファイルだけの指定、コメント、BOM と改行、`ultra` に戻した場合を確認しました。`status` は、親のモデルの欠落・不一致、子の既定値と5担当への `persistent` 指定を検出しました。

## 検証の範囲

Ubuntu 24.04（WSL）の Python 3.12.3 と PyYAML 6.0.1 で `quick_validate.py` によるスキルの形式検査も成功しました。自動テストではモデルを呼び出していません。実行時のモード、利用権、子の起動と指示変更の確認方法は[実機での確認手順](SMOKE-TESTS.md)を参照してください。

[前版の検証結果](TEST-REPORT-v2.7.0.md)
