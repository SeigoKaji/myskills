# v2.7.0 — 2026-12-12

- 親、第二意見、通常・検証・実装専門・設計専門の担当、既定の子を `gpt-6.3-astra` に統一。親と第二意見は `ultra`、他の子は `xhigh` を維持。
- `sol_xhigh_*` を `astra_xhigh_*` に移行。スキル ID、既存の設定記録、バックアップの配置を維持。
- 共通手順で決めた親と書き手を優先し、内部検証と別系列の独立レビューを区別。旧版の共通手順が残っている場合の通知を追加。
- v2.6.0 の移行、復元、障害時の巻き戻し、共通手順と併用した場合のテストを追加。

---

# v2.6.0 — 2026-11-18

- メインと `astra_ultra_specialist` を `gpt-6.2-astra` / `ultra` に、Solの4担当と既定サブエージェントを `gpt-6.2-sol` / `xhigh` に更新。
- GPT-6.2ガイドに合わせて、Skill本体・担当TOML・グローバル指示・委譲用の参考資料を改訂。可逆な判断での作業継続、通常の利用経路と既存挙動の検証、UI案件での描画確認、読者に合わせた最終報告を役割ごとに明示。
- v2.5.0のSkillおよび5担当は同じ名前で更新。推論量、担当名、Skillの呼び出し名、通常1〜4体・最大8体の運用を継承。

---

# v2.5.0 — 2026-11-07

- Solの4担当と既定サブエージェントの推論量をmaxからxhighへ変更。
- 担当名をsol_xhigh_worker / verifier / implementation_specialist / design_specialistに統一。
- 旧sol_max_4担当はバックアップ後に退役。新規・旧版更新・復元・再実行に対応。
- Astra Ultraメインとastra_ultra_specialistのモデル・推論・権限を維持。
- 上限8、通常1〜4、Python検出、projects誤検知修正、本人領域限定を維持。
- READMEへ導入・撤去／復元をCodexへそのまま依頼できるプロンプトを収録。

---

# v2.4.1 — 2026-09-30

- config.tomlの旧名参照チェックを、全文文字列検索からTOMLの構造・値の検査へ変更。
- projects直下のディレクトリキーとTOMLコメントのみの旧名を誤検知しない。既存の信頼設定を保持。
- projects配下の設定値、明示Skillパス、カスタム指示、profiles等の本当の参照は引き続き停止。
- エラーに該当する設定キーと既知の旧名称を表示し、秘密情報を含み得る値全体は表示しない。
- v2.4.0までの移行、dry-run、復元、ロールバックの回帰テストを追加。
- Skillとモデル構成、最大8並列、Windows/WSL入口、Python検出用コードは変更なし。

---

# v2.4.0 — Astra–Solへの名称統一

- ZIP・展開フォルダ・Skill・呼び出し名・配置先・管理ブロック・state・新規バックアップを`astra-sol-orchestrator`へ統一。
- 旧名v2.3.0から所有確認付きで移行し、有効な互換エイリアスを残さない。
- 旧状態ファイルは同じトランザクションで退役し、失敗時ロールバックと明示restoreの対象に含める。
- 旧バックアップを改名・削除せず保存。新旧同時状態や旧アーカイブの重ね復元は停止。
- メインと追加Astra Ultra、4つのSol Max、最大8並列、Python検出・入口スクリプトは維持。

---

# v2.3.0 — 2026-09-30

- メインAstra Ultraとastra_ultra_specialistのモデル・推論量・役割を維持。
- 通常作業、独立検証、実装の難所、設計判断を全てgpt-6.1-sol / maxへ移行。
- luna_max_worker → sol_max_worker、luna_max_verifier → sol_max_verifier。
- astra_low_specialist → sol_max_implementation_specialist、astra_max_specialist → sol_max_design_specialist。
- 既定サブエージェントもgpt-6.1-sol / max。Astra Ultra専門担当の通常作業への戻り先を更新。
- 同じSolモデル内の専門化を能力階層の昇格と区別し、機械的な全担当通過を禁止。
- Skill表示名はAstra–Sol。技術IDと状態/バックアップ/ロック/呼び出し名は互換性のため維持。
- v2.2.0実配布物の移行フィクスチャ・所有ハッシュと、新しい移行/回帰テストを追加。
- Windows/WSLランチャーとPython検出プローブはv2.2.0からバイト単位で維持。
- 最大8並列、ユーザー領域、バックアップ・復元・ロールバック・既存設定保護は維持。

---

## 以下は旧版の変更履歴（現在の構成ではない）

# Changelog

## 2.2.0 — 2026-09-09

- `terra_ultra_specialist`を退役し、`astra_low_specialist` (`gpt-6-astra` / `low`) を導入。
- 通常のLuna Max作業、メインAstra Ultra、追加Astra Max / Ultra、最大8並列を維持。
- Skill、管理ブロック、依頼・返却テンプレートからTerraの実行ルートを除去。
- v2.1.1から旧Terraをバックアップして削除し、新担当を作成。新規導入・旧版からの移行も対応。
- WindowsのPython検出修正、診断、PythonExe指定を維持。
- 旧v2.1系の状態記録がなくても既知ハッシュで移行。意図的に選んだ低い上限は維持。
- 旧版のuninstallでも状態記録にある退役Terraだけを対象にし、通常uninstallで旧担当を復活させない。
- 実v2.1.1由来フィクスチャで移行・dry-run・改変保護・例外ロールバック・復元を検証。

## 2.1.1 — 2026-09-05

- PowerShellのPython検出を、引用符を含む`-c`から専用スクリプトファイルの実行へ変更。
- `-PythonExe`で既存Python本体を指定可能。`-DiagnosePython`で候補・版・エラーを表示。
- 同名コマンドがPATHに複数ある場合も確認。起動エラーを一律に未導入と扱わない。
- 検出は`-I -B`で実行し、Python Install Managerの通常の自動導入をプロセス内だけで抑制。
- Astra / Luna / Terraの定義、Skill、最大8並列、Pythonインストーラーの移行処理は不変。
- v2.1.0からの更新・dry-run・復元・状態確認と、Pythonプローブの回帰テストを追加。

## 2.1.0 — 2026-09-05

- 子スレッド上限を4から8へ変更。メインは別枠、専門担当・検証者も同じ8枠に含める。
- 通常1〜4体、独立した範囲・成果物・依存関係を確認した場合だけ5〜8体へ拡大。
- 共有環境の重いビルド・テスト・学習は原則1本。子の数と実行ジョブ数を区別。
- v2.0.0の管理記録と旧配布物のハッシュから旧既定4を識別し、8へ移行。
- 個別設定の低い上限を原則維持。`--max-parallel N` / `-MaxParallel N`（1〜8）で明示変更可能。
- statusにインストール済みバージョンの検査を追加。新しいインストーラーは8を4へ戻さない。
- v2.0.0の実インストーラー由来のフィクスチャ、上限移行・再実行・復元・失敗テストを追加。
- Astra / Luna / Terraのモデル・推論設定はv2.0.0から変更しない。

## 2.0.0 — 2026-09-05

- 新名 `astra-luna-orchestrator`。Sol–Luna v1.0.0を継承。
- メインを`gpt-6-astra` / `ultra`へ移行。
- Sol Max / Ultra専門担当をAstra Max / Ultraへ一対一で置き換え。
- Luna Worker / Verifierは`gpt-5.6-luna` / `max`、Terra難所担当は`gpt-5.6-terra` / `ultra`を維持。
- 通常実装はLunaへ明示委譲し、難所の解決後もLunaへ戻す。
- Astra向けに指示境界、不要な確認、検証の繰り返し、子での司令塔ループを調整。
- 旧Skill・旧担当・旧管理ブロック・旧snippetを検証とバックアップの後に除去。
- 新規導入、旧版移行、再実行、dry-run、status、アンインストール、明示restoreを共通化。
- 事前検証、TOML意味比較、ユーザー領域検査、リンク拒否、ロック、失敗時の自動復元を追加。
- Python 3.11以上を必須とし、TOML検証できない状態での書き込みを廃止。
