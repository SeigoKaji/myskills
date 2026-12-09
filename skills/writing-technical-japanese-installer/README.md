# writing-technical-japanese

Claude CodeとCodexに、日本語の文章規則を入れるためのパッケージです。根拠は、木下是雄『理科系の作文技術』と結城浩『数学文章作法 基礎編』です。

## 中身

```
writing-technical-japanese-installer/
├── README.md                             このファイル
├── install.ps1                           Windows用インストーラー
├── install.sh                            WSL・Linux・macOS用インストーラー
├── short.md                              短縮版（常に適用する指示）
└── writing-technical-japanese/
    └── SKILL.md                          スキル本体（詳しい規則）
```

## インストール

zipを展開し、このフォルダ（`install.ps1` と `install.sh` があるフォルダ）で次を実行します。

### WSL

```bash
cd /mnt/c/Users/<Windowsのユーザー名>/Downloads/writing-technical-japanese-installer
bash install.sh
```

### Windows（PowerShell）

```powershell
cd $env:USERPROFILE\Downloads\writing-technical-japanese-installer
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

エクスプローラーの「すべて展開」を使うと、同じ名前のフォルダが二重にできることがあります。その場合は、内側のフォルダに移動して実行してください。インストーラーは自分が置かれたフォルダを基準にファイルを探すので、置き場所に関係なく動きます。

```powershell
cd $env:USERPROFILE\Downloads\writing-technical-japanese-installer\writing-technical-japanese-installer
```

WindowsとWSLでは、ホームフォルダが別です。Claude CodeやCodexを動かしている側で実行してください。両方で使う場合は、両方で実行します。

インストールが終わったら、Claude CodeとCodexを起動し直してください。

## インストーラーが書き込む場所

| | Claude Code | Codex |
|---|---|---|
| スキル本体 | `~/.claude/skills/writing-technical-japanese/` | `~/.agents/skills/writing-technical-japanese/` |
| 短縮版 | `~/.claude/CLAUDE.md` の末尾に追記 | `~/.codex/AGENTS.md` の末尾に追記 |

Windowsでは、`~` は `C:\Users\<ユーザー名>` です。

- 既存の内容は消しません。短縮版は、次の2行の目印で囲んで追記します。
  - `<!-- writing-technical-japanese:begin -->`
  - `<!-- writing-technical-japanese:end -->`
- 何度実行しても重複しません。2回目以降は、目印で囲んだ部分を新しい内容に置き換えます。規則を直したときは、もう一度実行すれば更新されます。
- 環境変数 `CODEX_HOME` が設定されていれば、`~/.codex` の代わりにそのフォルダを使います。
- `AGENTS.override.md` があれば、`AGENTS.md` の代わりにそちらに書き込みます。Codexは、このファイルがあるとそちらだけを読むからです。
- 文字コードは、BOMなしのUTF-8で書き込みます。

## 2つのファイルの役割

- **短縮版（`short.md`）**：`CLAUDE.md` と `AGENTS.md` は毎回読み込まれます。そのため、短縮版はすべての日本語出力に効きます。
- **スキル本体（`SKILL.md`）**：AIが必要だと判断したときだけ読み込まれます。長い文書を書くときに、詳しい規則を使わせるためのものです。

短縮版の最後の行で、長い文書ではスキルの規則に従うよう指示しています。

## 確認する

- Claude Code：スキルの一覧に `writing-technical-japanese` が出るか確かめます。
- Codex：スキルの選択画面に出るか確かめます。指示ファイルが読まれているかは、`codex exec "List active instruction sources"` で確認できます。
- 日本語で短い質問をして、前置きなしに結論から答えれば、短縮版が効いています。

## アンインストール

1. 次の2つのフォルダを削除します。
   - `~/.claude/skills/writing-technical-japanese/`
   - `~/.agents/skills/writing-technical-japanese/`
2. `~/.claude/CLAUDE.md` と `~/.codex/AGENTS.md` を開き、`<!-- writing-technical-japanese:begin -->` から `<!-- writing-technical-japanese:end -->` までを削除します。
