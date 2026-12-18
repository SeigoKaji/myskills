#!/usr/bin/env python3
"""Codex、Claude Code、Antigravity の cross-model-workflow を管理します。"""

import argparse
import sys
from pathlib import Path

# The Windows launcher uses isolated mode. Load only the bundled helpers.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import storage
import workflow


ACTIONS = {"install": "インストール・更新", "uninstall": "アンインストール", "restore": "復元"}
ERRORS = (OSError, RuntimeError, ValueError)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--home", type=Path, help="テスト用のホームだけを使います。")
    parser.add_argument("--menu", action="store_true", help="対話メニューを開きます。")
    parser.add_argument("--action", choices=[*ACTIONS, "status"],
                        help="操作を指定します。status は導入状態と変更予定を表示します。")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="変更を反映します。")
    mode.add_argument("--dry-run", action="store_true", help="変更予定だけを表示します。")
    parser.add_argument("--backup-id", help="復元するバックアップの ID を指定します。")
    parser.add_argument("--replace-modified", action="store_true",
                        help="手動で変更した管理対象の上書き・削除や、古い配布版への変更を許可します。")
    args = parser.parse_args()
    explicit = (args.action or args.apply or args.dry_run
                or args.backup_id is not None or args.replace_modified)
    if args.menu and explicit:
        parser.error("--menu と併用できるのは --home だけです。")
    if args.action == "status" and args.apply:
        parser.error("status では --apply を指定できません。")
    if args.action in ("status", "restore") and args.replace_modified:
        parser.error("--replace-modified は install と uninstall だけで使えます。")
    if args.backup_id is not None and (args.action != "restore" or not args.backup_id):
        parser.error("--backup-id には --action restore と空でない ID が必要です。")
    if args.action == "restore" and args.apply and not args.backup_id:
        parser.error("復元を実行するには --backup-id が必要です。")
    if not explicit and sys.stdin.isatty() and sys.stdout.isatty():
        args.menu = True
    return args


def show_status(plan):
    print(f"\nCross Model Workflow 管理ツール  配布版 {workflow.VERSION}")
    for warning in plan.warnings:
        print(f"  注意  {warning}")
    for client, state in plan.status.items():
        print(f"  {client:12}  {state}")


def show_changes(changes, action, home):
    if home and changes:
        print(f"以下の ~ は {home} を示します。")
    for change in changes:
        path = change.path
        if home and home in path.parents:
            path = Path("~") / path.relative_to(home)
        print(f"{change.action:9}  {path}")
    if action == "install" and any(c.action == "UPDATE" for c in changes):
        print("既存の指示ファイルに初めて追記する場合も UPDATE と表示します。")


def confirm(question):
    return input(f"{question} [y/N] ").strip().lower() == "y"


def select_backup(layout, interactive):
    ids = storage.backups(layout)
    if not ids:
        print("バックアップはありません。")
        return None
    print("バックアップ一覧（現地時刻、新しい順）")
    for number, backup_id in enumerate(ids, 1):
        try:
            local_time, action = storage.backup_info(layout, backup_id)
            details = f"{local_time}  {ACTIONS[action]}前"
        except ERRORS:
            details = "記録を読み取れません"
        print(f"  {number}. {details}  {backup_id}")
    if not interactive:
        print("--action restore --backup-id ID で復元予定を確認できます。")
        return None
    choice = input("復元する番号を選んでください（0 で戻る） > ").strip()
    if choice and choice != "0":
        if not choice.isdecimal() or not 1 <= int(choice) <= len(ids):
            print("一覧にある番号を選んでください。")
            return None
        return ids[int(choice) - 1]


def run(layout, action, *, interactive=False, apply=False, backup_id=None, replace_modified=False):
    compact_home = layout.home if interactive else None
    if action == "restore":
        backup_id = backup_id or select_backup(layout, interactive)
        if not backup_id:
            return
        changes = storage.restore_plan(layout, backup_id)
        print(f"バックアップ {backup_id} の作成直前の状態に戻します。")
    else:
        status_only = action == "status"
        if status_only:
            action = "install"
        plan = workflow.plan(layout, action, replace_modified)
        if not interactive:
            show_status(plan)
        if plan.errors:
            for problem in plan.errors:
                print(problem)
            if interactive and not status_only:
                forced = workflow.plan(layout, action, True)
                prompt = ("上記の管理対象も削除しますか？" if action == "uninstall"
                          else "上記の管理対象も配布版で上書きしますか？")
                if forced.errors or not confirm(prompt):
                    return
                plan = forced
            else:
                show_changes(plan.changes, action, compact_home)
                raise ValueError("先に上記の問題を確認してください。")
        changes = plan.changes
        if status_only:
            print("インストール・更新した場合の変更予定")
            show_changes(changes, action, compact_home)
            return

    print(f"{ACTIONS[action]}の変更予定")
    show_changes(changes, action, compact_home)
    if all(change.action == "UNCHANGED" for change in changes):
        print("変更はありません。")
        return
    if interactive:
        if not confirm(f"バックアップを作成し、{ACTIONS[action]}を実行しますか？"):
            print("中止しました。")
            return
    elif not apply:
        print("変更を反映するには --apply を指定してください。")
        return
    saved = storage.apply(layout, changes, action)
    if saved:
        print(f"{ACTIONS[action]}が完了しました。バックアップ ID  {saved}")
        print("設定を読み込むには新しいセッションを開いてください。")
        if not interactive:
            show_status(workflow.plan(layout))


def menu(layout):
    actions = {"1": "install", "2": "uninstall", "3": "status", "4": "restore"}
    while True:
        show_status(workflow.plan(layout))
        print("\n  1. インストール・更新\n  2. アンインストール\n  3. 導入状態の詳細"
              "\n  4. バックアップから復元\n  0. 終了")
        choice = input("操作を選んでください > ").strip()
        if choice in ("0", ""):
            return
        if choice not in actions:
            print("0 から 4 の番号を選んでください。")
            continue
        try:
            run(layout, actions[choice], interactive=True)
        except ERRORS as error:
            print(f"エラー  {error}")


def main():
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = parse_args()
    try:
        home = (args.home or Path.home()).expanduser().absolute()
        layout = workflow.Layout(home, args.home is not None)
        if args.menu:
            menu(layout)
        else:
            run(layout, args.action or "install", apply=args.apply, backup_id=args.backup_id,
                replace_modified=args.replace_modified)
    except EOFError:
        print("\n操作を中止しました。")
    except KeyboardInterrupt:
        sys.exit("\n操作を中止しました。")
    except ERRORS as error:
        sys.exit(f"エラー  {error}")


if __name__ == "__main__":
    main()
