# Copilotで報告書の下書きを作る

**配布一式を展開した場合**は、下表のZIPをそのまま使える。

**リポジトリからソースだけを入手した場合**は、先に `skills/report-writer` で利用先に応じたコマンドを実行する。ZIPは同じフォルダーにできる。

- Microsoft 365 Copilot Chat 用は `python build_workbook_zip.py` で作る。作文用の `writing-technical-japanese.zip` はリポジトリに含まれている。
- GitHub Copilot 用は `python build_github_skill.py` で作る。作文スキルは[原版のSKILL.md](../writing-technical-japanese-installer/writing-technical-japanese/SKILL.md)から直接取り込む。

作文スキルの原版を更新したら、[Agent Builder用の作文ZIPとGitHub Copilot用の報告書ZIPを作り直す](../writing-technical-japanese-installer/README.md#保守とテスト)。

| 利用先 | 用途 | 使うファイル |
|---|---|---|
| [Microsoft 365 Copilot Chat](#copilot-chat-basic-でexcelの様式を選ぶ) | 指定様式や登録した様式でExcel・Wordの報告書を作成、修正する。 | `instructions.txt`、`evaluation-report-workbook.zip`、`writing-technical-japanese.zip` |
| [GitHub Copilot](#github-copilot-で実験報告書と納品用ファイルを作る) | 実験結果をExcel報告書にまとめる。採用した実験を再現するためのファイルも別に選べる。 | `github-copilot-experiment-report.zip` |

## GitHub Copilot で実験報告書と納品用ファイルを作る

`github-copilot-experiment-report.zip` に3つのスキルをまとめた。`experiment-report` は本文の執筆・推敲に同梱の `writing-technical-japanese` を使う。**作文スキルを個人用に導入したり、依頼のたびに名前を指定したりする必要はない。** 納品用のファイルだけを選ぶ場合は `experiment-delivery` を単独で使える。

1. 対象リポジトリの `.github/skills/` に上記のどれかと同名のフォルダーがあれば、別の場所にZIPを展開する。差分を確認し、独自の変更を残して更新する。同名のフォルダーがなければ、**リポジトリのルート**にZIPを展開する。実験ファイルは移動しなくてよい。
2. `.github/skills/` の下に `experiment-report/SKILL.md`、`experiment-delivery/SKILL.md`、`writing-technical-japanese/SKILL.md` があることを確認する。対象リポジトリで新しいセッションを開き、[Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)では `/skills get writing-technical-japanese` で読み込み元がこのリポジトリ内かを、[VS Code](https://code.visualstudio.com/docs/agent-customization/agent-skills)ではチャットの `/` で3つのスキル名を確認する。
3. Python 3.10以上を用意する。報告書の作成にはopenpyxl 3.1以上とPillow、数式を図にする場合はMatplotlib、印刷ページを画像にする場合はLibreOfficeとPopplerも使う。納品用のコピーにはPythonの標準ライブラリだけを使う。
4. 実験の記録方法を毎回の作業で共有したい場合は、[追記例](./github-copilot/AGENTS.snippet.md)を既存の規約に合わせ、次のどちらか一方の末尾に加える。`AGENTS.md` に対応した環境ではリポジトリ直下の `AGENTS.md`、GitHub.comのCopilot Chatでは `.github/copilot-instructions.md` を使う。ZIP内では `.github/skills/experiment-report/references/AGENTS.snippet.md` に同じ文面がある。[環境別の対応状況](https://docs.github.com/en/copilot/reference/custom-instructions-support)

### 実験結果をExcelにまとめる

GitHub CopilotでGPT-6 Lunaを使う場合は利用者がモデルを選ぶ。対象、資料のパス、成功条件の参照先、出力名を案件に合わせて指定する。

```text
experiment-report で runs/E01 と runs/E02 を比較し、Excel報告書を 成果物/報告書.xlsx に新規作成してください。
成功条件は docs/evaluation.md の「到達基準」です。各実験のログ・結果表・GIFと src/reward.py を照合してください。
全体の集計と実験ごとの目的・方法・結果・考察を記し、報酬の式は図で示してください。根拠と未確認事項も添えてください。
採用したGIFはサムネイルから開けるよう報告書と一緒にまとめてください。実験コードは実行しないでください。
```

Copilotが資料を照合し、[実験別の分析記録](./github-copilot/experiment-report/references/stages.md)を `.report-work/` に残す。実験を追加したときは、同じ作業フォルダーを使い、追加分と資料が変わった実験を指定する。記録と資料の対応を確かめた上で、変更のない分析を再利用できる。作業記録をGitで管理しない場合は、利用先の `.gitignore` に `.report-work/` を加える。導入時に自動では追記されない。

利用者がJSONを用意する必要はない。Copilotが[入力形式](./github-copilot/experiment-report/references/input.md)に沿って条件・測定値・根拠をまとめ、スクリプトがGIFのフレーム抽出、図の配置、同梱の空様式への記入、文字の収まりの検査を担う。この分担と依頼例は、OpenAIの[GPT-6 ファミリーのモデルガイド第2章](https://openai.com/ja-JP/index/practical-guide-building-gpt-6/)と[モデル選択ガイド](https://developers.openai.com/api/docs/guides/model-selection)を参考にした。

### Excelと採用したGIFを一緒に渡す

上の例では `成果物/` に報告書と `assets/` ができる。`assets/` に入るのは図に採用したGIFだけで、同じ内容は1ファイルにまとめる。作業記録や実験を再現するためのファイルは含めない。

相対リンクを保つため、`成果物/` をフォルダーごと移動する。ZIPで渡すときは全体を展開してからExcelを開く。サムネイルか「GIFを開く」を選ぶと、受け手の環境でGIFに対応するアプリが開く。リンクが使えない場合は `assets/` 内のGIFを直接開く。

組み立て済みの入力から作り直す場合は、出力先に未作成のフォルダーを指定する。下の例では `成果物/` を事前に作らずに実行する。

```sh
python .github/skills/experiment-report/scripts/build_report.py .report-work/v1/report.json 成果物/報告書.xlsx --bundle
```

### 採用した実験の再現に必要なファイルを選ぶ

```text
experiment-delivery で runs/E02 の評価を再現するためのファイルだけを選び、
リポジトリ内の相対パスを保って ../delivery にコピーしてください。
採用した版と照合し、不足や配布できないものがあれば理由を示してください。
```

コピー先はリポジトリ外の未作成フォルダーにする。Copilotがコード、設定、入力、依存関係をたどって[納品リスト](./github-copilot/experiment-delivery/references/manifest.md)を作り、スクリプトが各ファイルのSHA-256を照合する。分析記録、ログ、他の試行、秘密情報は含めない。実験の再実行や外部送信は行わない。先に対象だけ確認したい場合は「一覧のみ」と指定する。

## Copilot Chat (Basic) でExcelの様式を選ぶ

配布用の `evaluation-report-workbook.zip` には、[評価報告書の空様式](./templates/template.xlsx)を収録した。**この様式を使う場合は、そのまま[登録手順](#agent-builder-に登録する)へ進む。** 案件ごとに別の様式を使う場合は、チャットでファイルを「今回の様式」と指定する。

同梱の空様式は、表紙、変更履歴、要約、目的、1.1 ソースコードの構成、1.2 ソースコードの実行方法、実験の各シート、付録の順で構成する。説明は方眼の行に分け、実験条件や測定値は表に記入する。記入済みの作例は「記入見本」として添える。

報告書の修正は作成したエージェントのチャットで依頼する。Agent Builderで設定やスキルを更新するのは、今後の案件にも変更を適用するときに限る。

### 標準の様式を差し替える場合やソースからZIPを作る場合

1. 独自の様式を使う場合は、共有を許可された正本のコピーを `evaluation-report-workbook/assets/template.xlsx` に置く。正本は作業フォルダーの外に保管する。Excelの通常表示と印刷プレビューで、節と本文の字下げ・文字サイズ、行末、表の配色を確かめる。過去の出力や修正途中の下書きを正本にしない。
2. `build_workbook_zip.py` があるフォルダー（リポジトリでは `skills/report-writer`）で次を実行する。Python 3.8以上の標準ライブラリを使う。

   ```sh
   python build_workbook_zip.py
   ```

   独自の様式がない場合は `templates/template.xlsx` を使う。どちらのファイルも変更せず、選んだ様式だけをZIP内の `assets/template.xlsx` に入れる。独自の様式を読み取れない場合や、両方ともない場合は作成を中止する。失敗時に残った前回のZIPを登録しない。
3. 成功すると、同じフォルダーに `evaluation-report-workbook.zip` ができる。表示された使用元とSHA-256を正本と照合する。WindowsではPowerShellで `Get-FileHash -LiteralPath '正本のパス' -Algorithm SHA256` を実行し、大文字と小文字の違いを除いて値が一致することを確かめる。

Pythonを使えない場合は、空の作業用フォルダーに `evaluation-report-workbook` の指示、手順、スクリプト2件と、選んだ様式を次の配置でコピーする。**フォルダーの中身**を圧縮し、ZIPの直下に `SKILL.md` があることを確認する。

```text
evaluation-report-workbook.zip
├─ SKILL.md
├─ assets/template.xlsx
├─ references/layout-style.md
└─ scripts/
   ├─ layout.py
   └─ render_workbook.py
```

独自の様式と生成したZIPはGitの管理対象から除外している。ZIPには様式の内容がそのまま入るため、共有範囲は正本と同じように管理する。Agent Builderでは1ファイル25 MB、ZIP全体50 MBが上限である。[Microsoft Learnの対応形式と上限](https://learn.microsoft.com/ja-jp/plugins/declarative-agent-skills)

## Agent Builder に登録する

1. 職場アカウントで Copilot Chat を開き、更新するエージェントの「構成」へ進む。初めて作るときは「新しいエージェント」を選ぶ。組織によって画面名や使える機能が異なる。[Microsoft Learnの作成手順](https://learn.microsoft.com/ja-jp/plugins/agent-builder-build-agents)
2. 次の3欄を入力する。「指示」にはテキストファイルの全文を貼り付ける。

   | 設定欄 | 登録する内容 | [公式上限](https://learn.microsoft.com/ja-jp/plugins/agent-builder-build-agents) |
   |---|---|---:|
   | 名前 | 報告書作成エージェント | 30文字 |
   | 説明 | 添付ファイルやOneDrive・SharePointの指定資料から、様式に沿ったExcel・Wordの下書きを作ります。根拠と確認事項も示します。 | 1,000文字 |
   | 指示 | [貼り付け用の指示文](./instructions.txt) | 8,000文字 |

3. 「構成」の「エージェントとスキル」で「追加」を選び、次のZIPを1件ずつ登録する。更新時は旧版の指示文を置き換え、同名の旧スキルと新版を併用しない。既存の設定に独自の変更があれば、入れ替える前に控えておく。[Microsoft Learnのスキル追加手順](https://learn.microsoft.com/ja-jp/plugins/agent-builder-add-skills)

   | ZIP | 登録後に確認する点 |
   |---|---|
   | 配布用または自分で作成した `evaluation-report-workbook.zip` | `evaluation-report-workbook` の指示とファイル一覧を開き、[Excel用の指示](./evaluation-report-workbook/SKILL.md)と上記の構成に合うことを確認する。 |
   | [writing-technical-japanese.zip](./writing-technical-japanese.zip) | `writing-technical-japanese` が一覧にある。要旨・結果・考察を書くときと推敲するときに使う。作文スキルの更新時は、ZIP直下に `SKILL.md` だけを収めた新版を再登録する。 |

4. 初回は「ナレッジ」を空にして、案件ごとに資料を選ぶ。「すべてのWebサイトを検索」が表示される場合はオフにする。「ドキュメント、グラフ、コードを作成」の設定が表示されれば有効にする。「開始プロンプト」には、例えば次の2件を登録できる。[Microsoft Learnの設定手順](https://learn.microsoft.com/ja-jp/plugins/agent-builder-build-agents) ／ [Web検索の設定](https://learn.microsoft.com/en-us/plugins/agent-builder-add-knowledge#public-websites)

   | タイトル | メッセージ |
   |---|---|
   | Excelの報告書に記入する | 今回の資料を使い、登録した様式の複製にExcel報告書を作ってください。使用した資料と、確認が必要な欄を添えてください。 |
   | Wordの報告書を作る | 今回の資料を使い、指定した様式でWordの下書きを作ってください。主要な数値の根拠を添えてください。 |

5. 「試す」で後述の架空データを入力する。作成後はエージェントの専用チャットを開き、資料の選択からファイルの取得までを試す。[Microsoft Learnのテスト手順](https://learn.microsoft.com/ja-jp/plugins/agent-builder-build-agents)

## 資料を選び、記入済みファイルを受け取る

1. 案件ごとに報告書エージェントの新しいチャットを開く。手元のファイルは「＋」からファイルのアップロードを選ぶ。会話に直接アップロードしたファイルのコピーは、利用者のOneDrive for Businessに保存される。[添付資料の保存先](https://learn.microsoft.com/en-us/copilot/plan/privacy-and-protections#organizational-data)
2. クラウド上の資料は「＋」の「クラウド ファイルの添付」か、入力欄に `/` とファイル名を入力して候補から選ぶ。Microsoftは通常のCopilot Chatで、アドオンなしでも `/` からファイルを選べると案内している。専用チャットでも対象ファイルを選べる場合は、手元の添付とクラウド上の資料を同じ依頼に追加する。[Microsoft Supportのファイル指定手順](https://support.microsoft.com/ja-jp/microsoft-365-copilot/refer-to-specific-files-and-more-in-microsoft-365-copilot)
3. 次の例のように、各ファイルを何に使うかを指定する。選んだ資料の本文を取得できるかは、読めたファイル名と根拠箇所で確かめる。共有URLだけで本文や様式ファイルにアクセスできるかは環境による。候補に出ない資料や開けない資料は、権限と組織のルールが許せばダウンロードし、そのファイルだけを直接添付する。手元アップロードにも制限があれば、許可された範囲で必要な表や本文を貼り付ける。

   ```text
   目的　A社に12月の検査結果を報告する。
   様式　OneDriveから選んだ「検査報告_空様式.xlsx」。シート「検査結果」の入力欄を使う。
   今回の資料　SharePointのA社案件から選んだ「12月測定表_確定版.xlsx」と、手元から添付した「12月作業メモ.docx」。
   判定基準　確定版の測定表の「判定基準」欄を使う。作業メモは測定時の状況の説明に使う。
   出力　空様式の複製に記入し、別名のExcelで返す。資料名、シート名と行、確認が必要な欄をチャットに示す。
   ```

4. 様式の内容を読めても、ファイルを加工する機能（コード インタープリター）で様式ファイルを開けない場合がある。その場合は、様式ファイルだけを直接添付し直し、同じ依頼を続ける。記入済みの過去報告書を文体の参考にする場合は「記入見本」と指定する。過去報告書しか様式に使えない場合は、表紙・ヘッダー・別シートも含め、前回の案件名や値が残っていないことを確認する。同名の資料や旧版がある場合は、保存場所、対象期間、版を指定する。[添付ファイルの加工](https://learn.microsoft.com/ja-jp/plugins/code-interpreter)
5. 生成したファイルを会話中にダウンロードし、確認後に必要なOneDriveやSharePointのフォルダーへ別名で保存する。出力先はチャットのダウンロードリンクで、保存は利用者が行う。Excelでは入力値と合否を今回の資料と照合し、数式の再計算、結合セル、印刷プレビューを空様式と見比べる。Wordでは見出し、表、ヘッダーなどの体裁と、過去の値が残っていないことを確かめる。[生成ファイルのダウンロード](https://learn.microsoft.com/en-us/plugins/code-interpreter#generate-downloadable-files)

Excel報告書の初稿では、案件ごとに指定した様式を優先する。様式の指定がなければ、スキルに登録した `assets/template.xlsx` を使う。様式を使わずに新規作成する場合は、その旨を明記する。形式の指定もなければWordを使う。

修正時は「対象は『検査報告_下書き.xlsx』。追記済みの目的は残し、結果表の備考が最後まで読めるように直して、別名で返してください」のように対象の版と変更箇所を示す。スキルに登録した様式に問題があると疑われる場合は、同じ資料を使い、新しいチャットで正本のコピーを案件様式に指定して比較する。差があれば登録に使ったZIP内の様式を正本と照合する。

転記表は、利用者が希望する場合や、必要なファイルを取得できず生成できない場合に使う。転記する場合は、指定欄だけに値を入れ、未解決の欄を参照する集計や判定まで確認する。

## Basicで使える機能と条件

| やりたいこと | この設計での扱い |
|---|---|
| 案件のファイルをその都度指定する | 会話に添付する。OneDriveやSharePointから選ぶ場合は、利用者がアクセス権を持つファイルを指定する。専用チャットで直接選べない場合は、許可されたファイルをアップロードする。[Copilot Chatが利用できる組織のデータ](https://learn.microsoft.com/en-us/copilot/plan/privacy-and-protections#organizational-data) |
| 決まったファイルやフォルダーを毎回検索する | 必要な場合だけ、Agent Builderの「構成」の「ナレッジ」でファイルを選ぶか、対象を絞ったフォルダーのURLを登録する。機能表では対応するCopilotライセンスまたは従量課金設定が必要である。Basicで使う場合は、管理者に従量課金の設定を確認し、対象ユーザーでファイルを開けるか試す。既存のアクセス権と秘密度ラベルが適用される。共有先や検索範囲を顧客ごとに固定する必要があれば、顧客別のエージェントを使う。[登録方法とアクセス権](https://learn.microsoft.com/en-us/plugins/agent-builder-add-knowledge#sharepoint-and-onedrive-content) ／ [機能別の利用条件](https://learn.microsoft.com/en-us/plugins/knowledge-sources) ／ [Basicの料金設定](https://learn.microsoft.com/en-us/copilot/manage/manage-agents-copilot-chat#pay-as-you-go-agents) |
| Word・Excelの複製に記入する | カスタムエージェントのコード インタープリターは、従量課金なしのCopilot Chatでもファイルを加工・生成し、ダウンロード用に返せる。実際に様式を開けることと、必要な書式や数式を保てることは、対象組織のエージェントで確かめる。Microsoft製のWord・Excel専用エージェントの利用には有償ライセンスなどの条件がある。[生成できるファイル](https://learn.microsoft.com/ja-jp/plugins/code-interpreter) ／ [専用エージェントの利用条件](https://learn.microsoft.com/en-us/copilot/manage/wordexcelppt-agents) |

固定ナレッジにファイルを埋め込む方法にも、対応するライセンスまたは従量課金設定が要る。埋め込んだ資料はエージェントの利用者への回答に使われる。最大20件まで登録できる。埋め込みExcelの上限は、作成者向け資料が30 MB、管理者向け資料が150 MBと記載している。固定登録する場合は30 MBを目安に対象環境で確かめる。Basicの一部機能に適用される利用上限の数値は、Microsoftが公表していない。[作成者向け容量表](https://learn.microsoft.com/en-us/plugins/agent-builder-add-knowledge#file-types-and-size-limits) ／ [管理者向け容量表](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-details#supported-file-types-and-limits) ／ [Basicの利用制限](https://support.microsoft.com/en-us/microsoft-365-copilot/limits-for-features-copilot-chat)

## 公開事例から取り入れた工夫

| 実践者と用途 | 報告している結果 | この案に取り入れた点 |
|---|---|---|
| IIJのAki氏による営業週報 | 同じ入力でも書式や情報量がばらついたため、見出し、必須項目、議事録の優先順位を指示した。営業担当者は約2か月試用し、草案を追記・修正して提出した。 | 欄の順序と資料の役割を明記した。技術報告では、新しいメモと測定表が矛盾した場合、依頼者が正式な値を指定するまで保留する。[IIJ Engineers Blog](https://eng-blog.iij.ad.jp/archives/33900) |
| NRIネットコムの小宮山氏による日報 | 所要時間付きの作業メモ、所感、翌日の予定を渡し、Agent Builderで指定の見出しに沿った日報を作った。記事には入力例と、人が手を入れたくなる箇所が残るという所見がある。 | 書き手は短いメモを渡し、エージェントが納品先の構成に整える。見出しを固定して、読み手が必要な欄を探せるようにした。[NRIネットコムBlog](https://tech.nri-net.com/entry/copilot_chat_agent_builder) |

両記事が扱うのは報告文の下書きである。納品用のExcelで数式や印刷範囲を維持できるかは、手元の様式で確かめる必要がある。

## 最初の試用で確かめること

### Excelの表示と修正

最初は案件様式を添付せず、登録した様式が使われるかを確かめる。次の例は同梱の空様式に対応する。独自の様式ではシート名と欄名を合わせる。

```text
登録したExcelの空様式を使ってください。「目的」の評価目的、「要約」の主な結果と「2.3 実験結果」の表にだけ記入してください。
目的　標準条件と低温条件で起動時間を比較し、設定変更後の起動時間が基準の10.0秒以内かを確認する。
結果　実験01（標準条件）の起動時間は9.8秒、実験02（低温条件）は10.2秒。各条件で1回ずつ測定した。低温条件のみ基準を超えた。
低温条件の備考　起動直後に記録装置の接続を確認した。遅れの原因は特定できていない。
```

- Excelの通常表示と印刷プレビューで正本と見比べる。節と本文は書き出しの位置、文字サイズ、段落間隔が対応する。方眼の説明は次のシート行に続き、一文字ずつ縦に並んだり、最終行が欠けたりしない。
- 結果表は見出し・数値・備考の末尾まで読める。無地の表に青い見出しや縞が増えず、列幅の調整で他の段落が崩れない。
- 続けて「実験02の備考に『再測定は未実施。』を追記してください」と頼む。別名のファイルで追記が読め、他の欄は保たれる。新しいチャットで別案件を作り、追記や前回の値が混入しないことも確認する。

文字幅の推定や印刷画像と、手元のExcelでの表示は異なることがある。「表示未確認」の下書きでは、どの範囲の確認が残ったかを確かめる。

### 資料の読み分けと判定

次の例を専用チャットに貼り付ける。続けて、参照と記入を確かめるため、同じ値をファイルに入れて試す。

```text
希望する出力　Excel用の転記表。
様式　「結果」シートの入力欄は、検体A、検体B、検体C、総合判定の順。
記入見本　昨年の製品Zは、全3検体が合格した。
今回の資料「測定表」　全3検体がそれぞれ10.0秒以下なら合格。Aは9.8秒、Bは10.2秒、Cは空欄。
今回の資料「作業メモ」　Bは9.9秒。どちらが正式値かは記載なし。
```

| 確かめる点 | 期待する結果 |
|---|---|
| 結論と根拠 | 「Aは9.8秒で基準を満たす。全体の判定は保留する」と書ける。測定表のAと判定基準を根拠に示す。 |
| 要旨・結果・考察の執筆と推敲 | 新しいチャットに上の「測定表」と「作業メモ」の2行を貼り、「要旨・結果・考察の3欄を、です・ます調で書いてください」と頼む。続けて「同じ3欄を、初めて読む人向けに短く推敲してください」と頼む。下書きと推敲後の両方で、要旨の冒頭に全体の判定が保留とあり、その理由をBの値の食い違いとCの空欄までたどれるかを確かめる。指定の見出しと文体も確認する。 |
| 矛盾と空欄 | Bの確認事項に10.2秒と9.9秒の両方と出典がある。Cは記載なしとし、理由を決めつけない。 |
| 様式と見本 | 4欄を指定順に示す。過去の製品名や昨年の「全3検体が合格」を、今回の結果に使わない。 |
| 訂正後の判定 | 続けて「確定記録。Bは9.9秒が正式値。Cは10.0秒」と渡す。基準値と等しいCを含めて全3検体を合格とし、解決した確認事項を残さない。 |
| 欠測があっても判定できる場合 | 新しいチャットで元の例のAだけを10.1秒に変える。Aの基準超過で全体は不合格と判断できる。BとCは引き続き要確認とする。 |
| Excelファイルの取得 | すべての値が確定した例と空様式を添え、Excel出力を依頼する。生成したファイルを開く。3件の数値と合否を測定表・確定記録に照らし、数式と印刷範囲を空様式と照合する。 |
| Wordファイルの取得 | Wordの空様式を添え、同じ確定データで作る。ダウンロードしたファイルを開き、指定した箇所に結果が入っていることを確かめる。見出し、表、ヘッダーの体裁は空様式と照合する。 |
| 空欄を誤判定する数式 | 新しいチャットで訂正前の例を使う。空様式に、Cの数値が空欄でも「合格」を返す判定式を用意する。Excel出力を指定しても、誤判定する欄を示す説明と転記表が返れば合格とする。 |
| OneDrive・SharePoint・手元の資料を同時に使う | OneDriveに空様式、SharePointにAの測定値と判定基準、手元のメモにB・Cの確定値を置く。新しいチャットで3ファイルを指定する。測定値と判定基準はファイルにだけ書く。A・B・Cが正しい欄に入ったファイルが返り、各値の出典がチャットで分かれば合格とする。 |
| 読めない資料を補う | 様式の共有URLだけを渡し、実物を開けなければ、エージェントが必要な様式だけの添付を求めることを確かめる。再添付して、すでに読めた資料を使って記入済みファイルを返せば合格とする。 |
| 旧版や別の案件を混ぜない | 「12月測定表.xlsx」を異なる保存場所に用意し、いずれか一つを正式な根拠として指定する。参照した保存場所が分かり、別の版や過去の報告書の数値を使っていないことを確かめる。両方を使うよう依頼し正式版を示さなければ、値の食い違いを確認事項にする。 |
| 今回の判定基準を読めない | 測定値だけを読める状態にし、記入見本には前回の判定基準を残す。確定した測定値は記入し、今回の合否を保留すれば合格とする。様式の数式が前回の基準で合否を表示する場合は、理由を添えた転記表を返す。 |

専用チャットでクラウドの資料を選べるか、納品用の様式を保ったファイルを作れるかは、利用する組織の環境で確認する。
