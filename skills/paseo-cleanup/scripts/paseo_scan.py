"""Inventory only. A CLI project label is not a workspace-to-project ID binding."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from audit import Hold, inventory, key, require


def call(exe, *args):
    proc = subprocess.run([exe, *args, "--json"], stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=90)
    require(proc.returncode == 0, "Paseo の照会に失敗 " + " ".join(args))
    return json.loads(proc.stdout.decode("utf-8-sig"))


def under(value, tree):
    if not value or not os.path.isabs(value):
        return False
    return Path(key(value)).is_relative_to(Path(key(tree)))


def rows(data, *required):
    require(isinstance(data, list) and all(isinstance(r, dict) and
            all(field in r for field in required) for r in data), "Paseo の一覧形式が不明")
    return data


def correlate(trees, projects, workspaces, agents):
    """Suggest lookups, never certify that work has finished."""
    for item in trees:
        path = item["worktree"]
        projects_here = [p for p in projects if under(p["path"], path)]
        spaces = [w for w in workspaces if under(w["cwd"], path)]
        ids = {w["workspaceId"] for w in spaces}
        participants = [a for a in agents if a["workspaceId"] in ids or under(a["cwd"], path)]
        reasons = []
        if "branch" not in item or "locked" in item or "prunable" in item:
            reasons.append("Git 登録を確認")
        if len(spaces) > 1 or len(projects_here) > 1 or any(
                key(v) != key(path) for v in [w["cwd"] for w in spaces] +
                [p["path"] for p in projects_here]):
            reasons.append("共有または入れ子")
        if any(w["status"] not in ("done", "attention") for w in spaces):
            reasons.append("未完了または不明な workspace")
        if any(a["status"] not in ("closed", "idle") or a["waitingOn"] != 0
               for a in participants):
            reasons.append("実行中・待機中・失敗または不明な agent")
        if any(a["workspaceId"] not in ids for a in participants):
            reasons.append("別の workspace からの利用")
        yield {**item, "projects_at_path": [p["projectId"] for p in projects_here],
               "workspaces": [{k: w[k] for k in ("workspaceId", "isolation", "status", "background")}
                              for w in spaces], "agents": len(participants),
               "hold": reasons, "review": "保留" if reasons else "要照合"}


def scan(exe, repo):
    require(not os.environ.get("PASEO_HOST"), "接続先の上書きあり。自ホストを確認")
    daemon = call(exe, "daemon", "status")
    require(isinstance(daemon, dict) and daemon.get("serverId"), "daemon が不明")
    projects = rows(call(exe, "project", "ls"), "projectId", "path", "kind")
    spaces = rows(call(exe, "workspace", "ls", "--background"),
                  "workspaceId", "cwd", "isolation", "background", "status")
    agents = rows(call(exe, "agent", "ls", "--global", "--background"),
                  "workspaceId", "cwd", "status", "waitingOn")
    for records, field in ((projects, "path"), (spaces, "cwd"), (agents, "cwd")):
        require(all(isinstance(r[field], str) and os.path.isabs(r[field])
                    for r in records), "一覧に照合不能のパスあり")
    report = {"serverId": daemon["serverId"], "version": daemon.get("daemonVersion"),
              "review": "一次照合のみ。削除の可否は未判定"}
    if repo:
        data = inventory(repo)
        report.update(repo=data["repo"], worktrees=list(correlate(
            data["worktrees"], projects, spaces, agents)))
    else:
        report["projects"] = [{k: p[k] for k in ("projectId", "path", "kind")} for p in projects]
        report["workspaces"] = [{k: w[k] for k in ("workspaceId", "cwd", "isolation",
                                                   "status", "background")} for w in spaces]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paseo", help="trusted absolute path to Paseo CLI")
    parser.add_argument("--repo", help="primary checkout to compare with Paseo")
    args = parser.parse_args()
    try:
        exe = args.paseo or shutil.which("paseo")
        require(exe and os.path.isabs(exe), "Paseo CLI の絶対パスが必要")
        print(json.dumps(scan(exe, args.repo), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired, Hold) as exc:
        reason = str(exc) if isinstance(exc, Hold) else type(exc).__name__
        print(json.dumps({"hold": reason}, ensure_ascii=False))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
