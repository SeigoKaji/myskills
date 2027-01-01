"""Read Git state for paseo-cleanup. Deliberately has no write mode."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


class Hold(Exception):
    """Cannot establish the identity or safety of this target."""


def require(condition, reason):
    if not condition:
        raise Hold(reason)


def git(repo, *args, allowed=(0,)):
    # A caller's GIT_DIR, index or namespace can silently select a different tree.
    selectors = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                 "GIT_NAMESPACE", "GIT_OBJECT_DIRECTORY", "GIT_GRAFT_FILE")
    require(not any(k in os.environ for k in selectors), "Git の対象を変える環境変数あり")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    run = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.fsmonitor=false",
         "-c", "core.untrackedCache=false", *args],
        env=env, capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
    require(run.returncode in allowed, f"git {args[0]} の確認に失敗 ({run.returncode})")
    if args[0] == "status":
        require(not run.stderr, "git status に警告あり")
    return run.returncode, run.stdout.decode("utf-8", "strict").removesuffix("\n")


def read(repo, *args):
    return git(repo, *args)[1]


def key(value):
    return os.path.normcase(os.path.abspath(value))


def real_dir(value):
    path = Path(value)
    require(path.is_absolute() and ".." not in path.parts, "正規の絶対パスが必要")
    for part in (path, *path.parents):
        info = part.lstat()
        require(stat.S_ISDIR(info.st_mode) and not getattr(
            info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "リンク、ジャンクション、または通常のディレクトリ以外")
    require(key(path.resolve(strict=True)) == key(path), "実パスが一致しない")
    return path


def worktrees(repo):
    raw = read(repo, "worktree", "list", "--porcelain", "-z")
    require(raw.endswith("\0\0"), "worktree 一覧が不完全")
    rows = []
    for record in raw[:-2].split("\0\0"):
        row = {}
        for field in record.split("\0"):
            name, _, value = field.partition(" ")
            require(name not in row, "worktree の項目が重複")
            row[name] = value
        require(os.path.isabs(row.get("worktree", "")), "worktree パス不明")
        rows.append(row)
    return rows


def primary(repo):
    root = real_dir(repo)
    rows = worktrees(root)
    require(key(rows[0]["worktree"]) == key(root) and "bare" not in rows[0],
            "--repo には本体のルートを指定")
    require(key(read(root, "rev-parse", "--show-toplevel")) == key(root),
            "本体のルートが一致しない")
    return root, rows


def inspect_files(path, admin):
    markers = ("rebase-merge", "rebase-apply", "sequencer", "MERGE_HEAD",
               "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_START", "index.lock",
               "HEAD.lock", "MERGE_AUTOSTASH")
    require(not any(os.path.lexists(admin / m) for m in markers),
            "進行中の Git 操作またはロックあり")
    require(not read(path, "status", "--porcelain=v2", "-z", "--untracked-files=all",
                     "--ignored=traditional", "--ignore-submodules=none"),
            "変更、未追跡、無視ファイルのいずれかあり")
    flags = read(path, "ls-files", "-v", "-z").split("\0")
    require(all(not entry or entry.startswith("H ") for entry in flags),
            "skip-worktree、assume-unchanged、または特殊なインデックス")
    entries = read(path, "ls-files", "--stage", "-z").split("\0")
    require(not any(e.startswith("160000 ") for e in entries), "サブモジュールあり")
    # Git status can omit e.g. empty repositories and untracked filesystem objects.
    tracked = {key(path / e[2:]) for e in flags if e}
    def fail(error):
        raise error
    for base, dirs, files in os.walk(path, onerror=fail):
        for name in dirs + files:
            item = Path(base) / name
            info = item.lstat()
            require(not stat.S_ISLNK(info.st_mode) and not getattr(
                info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "ツリー内にリンクまたはジャンクションあり")
            if item == path / ".git":
                require(stat.S_ISREG(info.st_mode), "linked worktree の .git が異常")
            elif not stat.S_ISDIR(info.st_mode):
                require(stat.S_ISREG(info.st_mode) and key(item) in tracked,
                        "Git 管理外のファイルあり")


def check_history(path, ref):
    # Both HEAD and the branch have reflogs. Remote-tracking refs can disappear
    # during the push itself or the next fetch, so they are not durable copies.
    history = read(path, "reflog", "show", "--format=%H", ref).splitlines()
    for start in range(0, len(history), 80):
        require(not read(path, "rev-list", "--max-count=1", *history[start:start + 80],
                         "--not", "--branches", "--tags"),
                "操作履歴にローカル枝やタグから参照できないコミットあり")


def check_tree(root, rows, tree):
    path = real_dir(tree)
    require(key(path) != key(root) and not root.is_relative_to(path),
            "本体またはその親は対象外")
    require(not Path.cwd().resolve().is_relative_to(path), "実行中の作業場所")
    matches = [r for r in rows if key(r["worktree"]) == key(path)]
    require(len(matches) == 1, "Git 登録が一意に一致しない")
    row = matches[0]
    require(set(row) == {"worktree", "HEAD", "branch"}, "ロック、切り離し、欠損または未知の状態")
    ref = row["branch"]
    require(ref.startswith("refs/heads/") and sum(r.get("branch") == ref for r in rows) == 1,
            "作業ブランチが不明または共有中")
    for other in rows[1:]:
        if other is not row:
            neighbor = Path(other["worktree"])
            require(not path.is_relative_to(neighbor) and not neighbor.is_relative_to(path),
                    "別の worktree と入れ子")
    common = real_dir(read(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    admin = real_dir(read(path, "rev-parse", "--absolute-git-dir"))
    require(admin.parent == common / "worktrees" and
            key(read(path, "rev-parse", "--path-format=absolute", "--git-common-dir")) == key(common)
            and key(read(path, "rev-parse", "--show-toplevel")) == key(path)
            and key((admin / "gitdir").read_text(encoding="utf-8").rstrip("\n")) == key(path / ".git"),
            "Git の管理情報が一致しない")
    require(not path.is_relative_to(common) and not common.is_relative_to(path),
            "Git 管理領域と重複")
    require(not (common / "info" / "grafts").exists() and
            read(root, "rev-parse", "--is-shallow-repository") == "false",
            "履歴の置換または浅いクローン")
    require(read(path, "symbolic-ref", "HEAD") == ref and
            row["HEAD"] == read(root, "show-ref", "--verify", "--hash", ref),
            "ブランチまたは先端が変化")
    require(not re.match(r"^(main|master|trunk|develop|development|production|prod|release|stable)(/|$)",
                         ref[11:], re.I), "常設ブランチ候補")
    check_history(path, "HEAD")
    check_history(root, ref)
    inspect_files(path, admin)
    return {"repo": str(root), "tree": str(path), "common": str(common), "admin": str(admin),
            "ref": ref, "head": row["HEAD"]}


def remote_info(root, result):
    ref = result["ref"]
    require(not git(root, "symbolic-ref", "-q", ref, allowed=(0, 1))[1],
            "作業ブランチがシンボリック参照")
    require(not git(root, "symbolic-ref", "-q", "refs/remotes/origin/" + ref[11:],
                    allowed=(0, 1))[1], "追跡ブランチがシンボリック参照")
    fetch = read(root, "remote", "get-url", "--all", "origin").splitlines()
    push = read(root, "remote", "get-url", "--push", "--all", "origin").splitlines()
    require(len(fetch) == 1 and fetch == push, "origin の取得先と送信先が一意に一致しない")
    # Never include raw URLs (which may contain credentials) in an audit report.
    result["origin_id"] = hashlib.sha256(fetch[0].encode()).hexdigest()
    mirror, val = git(root, "config", "--bool", "--get", "remote.origin.mirror", allowed=(0, 1))
    require(mirror == 1 or val == "false", "ミラー設定あり")
    mapping = read(root, "config", "--get-all", "remote.origin.fetch")
    require(mapping in ("+refs/heads/*:refs/remotes/origin/*",
                        "refs/heads/*:refs/remotes/origin/*"), "origin の追跡先が標準設定と異なる")
    upstream = read(root, "for-each-ref", "--format=%(upstream)", ref)
    require(upstream in ("", "refs/remotes/origin/" + ref[11:]), "追跡先が異なる")
    data = read(root, "ls-remote", "--symref", "origin", "HEAD", ref)
    defaults, tips, targets = [], [], []
    for line in data.splitlines():
        value, _, name = line.partition("\t")
        if name == "HEAD":
            if value.startswith("ref: refs/heads/"):
                defaults.append(value[5:])
            else:
                tips.append(value)
        if name == ref:
            targets.append(value)
    require(len(defaults) == len(tips) == 1 and defaults[0] != ref, "既定ブランチまたは判定不能")
    require(not targets or targets == [result["head"]], "リモートとローカルの先端が違う")
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", tips[0]), "既定の先端が不明")
    require(read(root, "show-ref", "--verify", "--hash", defaults[0]) == tips[0],
            "ローカルとリモートで既定の先端が違う")
    ancestor, _ = git(root, "merge-base", "--is-ancestor", result["head"], tips[0], allowed=(0, 1))
    result.update(base=defaults[0], base_head=tips[0],
                  remote_head=targets[0] if targets else None, ancestor=ancestor == 0)


def inspect_tree(repo, tree, online=False):
    root, rows = primary(repo)
    result = check_tree(root, rows, tree)
    if online:
        remote_info(root, result)
    result["review"] = "Paseo・利用状況・保護設定・PR の照合が必要" if online else "ローカルのみ。リモート未確認"
    return result


def inspect_ref(repo, ref):
    """Repeat the remote checks from the primary checkout after tree disposal."""
    root, rows = primary(repo)
    require(ref.startswith("refs/heads/"), "ローカル枝の完全名が必要")
    read(root, "check-ref-format", ref)
    require(not any(row.get("branch") == ref for row in rows), "別の worktree で使用中")
    check_history(root, ref)
    result = {"repo": str(root), "ref": ref,
              "head": read(root, "show-ref", "--verify", "--hash", ref)}
    remote_info(root, result)
    result["review"] = "承認済みの元の検査結果と再照合が必要"
    return result


def inventory(repo):
    root, rows = primary(repo)
    return {"repo": str(root), "worktrees": rows[1:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="absolute path of primary checkout")
    parser.add_argument("--tree", help="absolute path of one linked worktree")
    parser.add_argument("--online", action="store_true", help="read origin HEAD and target via ls-remote")
    parser.add_argument("--ref", help="recheck full branch ref after removal, requires --online")
    args = parser.parse_args()
    if args.ref and (not args.online or args.tree):
        parser.error("--ref needs --online without --tree")
    if args.online and not (args.tree or args.ref):
        parser.error("--online needs --tree or --ref")
    try:
        if args.ref:
            report = inspect_ref(args.repo, args.ref)
        elif args.tree:
            report = inspect_tree(args.repo, args.tree, args.online)
        else:
            report = inventory(args.repo)
    except (OSError, UnicodeError, subprocess.TimeoutExpired, Hold) as exc:
        reason = str(exc) if isinstance(exc, Hold) else type(exc).__name__
        print(json.dumps({"hold": reason}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
