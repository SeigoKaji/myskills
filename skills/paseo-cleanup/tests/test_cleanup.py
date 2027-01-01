"""Real Git fixtures use only temporary directories and local bare remotes."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit
import paseo_scan


def command(*args, ok=True):
    proc = subprocess.run(args, check=ok, capture_output=True, encoding="utf-8", errors="replace")
    return proc.stdout.strip() if ok else proc.returncode


def git(path, *args, ok=True):
    return command("git", "-C", path, *args, ok=ok)


class LocalGit(TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="paseo-cleanup-")
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve(strict=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_ALLOW_PROTOCOL="file", GIT_TEMPLATE_DIR=str(base / "empty"))
        (base / "empty").mkdir()
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.repo, self.tree, self.remote = base / "本体", base / "test 前", base / "bare"
        command("git", "init", "-b", "main", self.repo)
        command("git", "init", "--bare", "-b", "main", self.remote)
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        git(self.repo, "config", "user.name", "Fixture")
        (self.repo / ".gitignore").write_text(".env\n", encoding="utf-8")
        (self.repo / "f").write_text("first\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "start")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "worktree", "add", "-b", "feat/test", self.tree)
        git(self.repo, "push", "origin", "main", "feat/test")
        self.ref = "refs/heads/feat/test"
        self.head = git(self.tree, "rev-parse", "HEAD")

    def inspect(self):
        return audit.inspect_tree(self.repo, self.tree, online=True)

    def advance(self, path):
        (path / "f").write_text("later\n", encoding="utf-8")
        git(path, "commit", "-am", "later")

    def test_inventory_and_online_are_read_only(self):
        def snapshot():
            return (git(self.repo, "worktree", "list", "--porcelain"),
                    git(self.remote, "show-ref"), git(self.repo, "show-ref"),
                    (self.tree / "f").read_bytes())
        before = snapshot()
        cli = [sys.executable, "-X", "utf8", "-B", SCRIPTS / "audit.py", "--repo", self.repo]
        self.assertEqual(json.loads(command(*cli))["worktrees"][0]["branch"], self.ref)
        data = json.loads(command(*cli, "--tree", self.tree, "--online"))
        self.assertTrue(data["ancestor"])
        self.assertEqual(data["remote_head"], self.head)
        self.assertNotIn(str(self.remote), str(data))
        self.assertEqual(before, snapshot())

    def test_excludes_primary_and_ordinary_directory(self):
        for path in (self.repo, self.repo.parent / "empty"):
            with self.assertRaises(audit.Hold):
                audit.inspect_tree(self.repo, path)

    def test_no_effect_on_ignored_and_untracked_files(self):
        for name in (".env", "notes"):
            item = self.tree / name
            item.write_text("keep", encoding="utf-8")
            with self.assertRaises(audit.Hold):
                self.inspect()
            self.assertEqual(item.read_text(), "keep")
            item.unlink()

    def test_staged(self):
        (self.tree / "f").write_text("edit", encoding="utf-8")
        git(self.tree, "add", "f")
        with self.assertRaises(audit.Hold):
            self.inspect()

    def test_hidden_index_changes(self):
        for flag in ("assume-unchanged", "skip-worktree"):
            git(self.tree, "update-index", "--" + flag, "f")
            with self.assertRaises(audit.Hold):
                self.inspect()
            git(self.tree, "update-index", "--no-" + flag, "f")

    def test_nonstandard_fetch_must_not_remove_another_local_ref(self):
        git(self.repo, "branch", "keep", "main")
        git(self.repo, "config", "--replace-all", "remote.origin.fetch",
            "+refs/heads/feat/test:refs/heads/keep")
        with self.assertRaisesRegex(audit.Hold, "標準設定"):
            self.inspect()
        self.assertEqual(git(self.repo, "rev-parse", "refs/heads/keep"), self.head)

    def test_ignore_created_after_initial_check(self):
        self.assertTrue(self.inspect()["ancestor"])
        item = self.tree / ".env"
        item.write_text("keep", encoding="utf-8")
        with self.assertRaises(audit.Hold):
            self.inspect()
        self.assertTrue(item.exists())

    def test_amended_head_only_in_reflog(self):
        self.advance(self.tree)
        git(self.tree, "commit", "--amend", "-m", "amended")
        with self.assertRaisesRegex(audit.Hold, "操作履歴"):
            audit.inspect_tree(self.repo, self.tree)

    def test_stale_tracking_ref_cannot_protect_an_old_tip(self):
        self.advance(self.tree)
        git(self.tree, "push", "origin", "feat/test")
        old = git(self.tree, "rev-parse", "HEAD")
        git(self.tree, "switch", "--detach", "main")
        git(self.repo, "update-ref", self.ref, self.head, old)
        git(self.tree, "switch", "feat/test")
        git(self.remote, "update-ref", "-d", self.ref, old)
        self.assertEqual(git(self.repo, "rev-parse", "origin/feat/test"), old)
        with self.assertRaisesRegex(audit.Hold, "操作履歴"):
            self.inspect()
        with self.assertRaisesRegex(audit.Hold, "操作履歴"):
            audit.check_history(self.repo, self.ref)

    def test_squash_does_not_prove_ancestry(self):
        self.advance(self.tree)
        git(self.repo, "merge", "--squash", "feat/test")
        git(self.repo, "commit", "-m", "squashed")
        git(self.repo, "push", "origin", "main", "feat/test")
        self.assertFalse(self.inspect()["ancestor"])

    def test_in_progress(self):
        admin = Path(git(self.tree, "rev-parse", "--absolute-git-dir"))
        (admin / "BISECT_START").write_text("feat/test", encoding="utf-8")
        with self.assertRaisesRegex(audit.Hold, "進行中"):
            self.inspect()

    def test_ref_still_checked_out(self):
        with self.assertRaisesRegex(audit.Hold, "使用中"):
            audit.inspect_ref(self.repo, self.ref)

    def test_locked(self):
        git(self.repo, "worktree", "lock", self.tree)
        with self.assertRaises(audit.Hold):
            self.inspect()

    def test_detached(self):
        git(self.tree, "checkout", "--detach")
        with self.assertRaises(audit.Hold):
            self.inspect()

    def test_repo_override(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.repo / ".git")}):
            with self.assertRaises(audit.Hold):
                self.inspect()

    def test_divergent_work(self):
        self.advance(self.tree)
        with self.assertRaises(audit.Hold):
            self.inspect()
        git(self.tree, "push", "origin", "feat/test")
        self.assertFalse(self.inspect()["ancestor"])

    def test_remote_default(self):
        git(self.remote, "symbolic-ref", "HEAD", self.ref)
        with self.assertRaises(audit.Hold):
            self.inspect()

    def test_missing_remote_branch(self):
        git(self.repo, "push", "origin", ":" + self.ref)
        self.assertIsNone(self.inspect()["remote_head"])

    def test_different_push_destination(self):
        git(self.repo, "remote", "set-url", "--push", "origin", str(self.tree))
        with self.assertRaises(audit.Hold):
            self.inspect()

    def delete_remote(self):
        return git(self.repo, "push", "--porcelain", "--no-follow-tags",
                   "--recurse-submodules=no", f"--force-with-lease={self.ref}:{self.head}",
                   "origin", ":" + self.ref, ok=False)

    def test_changed_tip_rejected_even_after_preflight(self):
        self.assertTrue(self.inspect()["ancestor"])
        self.advance(self.repo)
        git(self.repo, "push", "origin", "HEAD:" + self.ref)
        self.assertNotEqual(self.delete_remote(), 0)
        self.assertEqual(git(self.remote, "rev-parse", self.ref), git(self.repo, "rev-parse", "HEAD"))
        with self.assertRaises(audit.Hold):
            self.inspect()

    def test_runbook_in_disposable_clone(self):
        self.advance(self.tree)
        self.head = git(self.tree, "rev-parse", "HEAD")
        git(self.repo, "merge", "--ff-only", "feat/test")
        git(self.repo, "push", "origin", "main", "feat/test")
        before = self.inspect()
        self.assertTrue(before["ancestor"])
        self.assertEqual(self.tree.parent, self.repo.parent)
        git(self.repo, "worktree", "remove", "--", self.tree)
        self.assertFalse(self.tree.exists())
        self.assertEqual(audit.inventory(self.repo)["worktrees"], [])
        after = audit.inspect_ref(self.repo, self.ref)
        for field in ("repo", "head", "ref", "origin_id", "base", "base_head", "remote_head"):
            self.assertEqual(before[field], after[field])
        self.assertEqual(self.delete_remote(), 0)
        self.assertIsNone(audit.inspect_ref(self.repo, self.ref)["remote_head"])
        self.assertEqual(git(self.repo, "ls-remote", "--exit-code", "--heads", "origin",
                             self.ref, ok=False), 2)
        git(self.repo, "branch", "-d", "--", "feat/test")
        self.assertEqual(git(self.repo, "show-ref", "--verify", "--quiet", self.ref, ok=False), 1)
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.head)
        self.assertTrue((self.repo / "f").is_file())


class PaseoInventory(TestCase):
    def setUp(self):
        self.tree = str(Path.cwd() / "tree")
        self.trees = [{"worktree": self.tree, "branch": "refs/heads/b"}]
        self.spaces = [dict(workspaceId="w1", cwd=self.tree, isolation="worktree",
                            status="attention", background=False)]
        self.agents = [dict(workspaceId="w1", cwd=self.tree, waitingOn=0, status="closed")]

    def row(self):
        return next(paseo_scan.correlate(self.trees, [], self.spaces, self.agents))

    def test_never_certifies_by_status_alone(self):
        self.assertEqual(self.row()["review"], "要照合")
        self.spaces[0]["status"] = "failed"
        self.assertTrue(self.row()["hold"])

    def test_background_shared_workspace(self):
        self.spaces.append(dict(self.spaces[0], workspaceId="w2", background=True))
        self.assertTrue(self.row()["hold"])

    def test_busy_or_pending(self):
        self.agents[0]["waitingOn"] = 1
        self.assertTrue(self.row()["hold"])
        self.agents[0].update(waitingOn=0, status="running")
        self.assertTrue(self.row()["hold"])

    def test_unrelated_prefix_and_nested_path(self):
        self.spaces.append(dict(self.spaces[0], workspaceId="w2", cwd=self.tree + "-copy"))
        self.assertFalse(self.row()["hold"])
        self.spaces[-1]["cwd"] = str(Path(self.tree) / "nested")
        self.assertTrue(self.row()["hold"])

    def test_unknown_path_blocks_inventory(self):
        self.agents[0]["cwd"] = "~/tree"
        with mock.patch.dict(os.environ, {"PASEO_HOST": ""}), mock.patch.object(
                paseo_scan, "call", side_effect=[{"serverId": "host"}, [], self.spaces, self.agents]):
            with self.assertRaisesRegex(audit.Hold, "照合不能"):
                paseo_scan.scan("paseo", None)

    def test_listing_failure_is_not_empty(self):
        with self.assertRaises(audit.Hold):
            paseo_scan.rows({"error": "unknown"}, "workspaceId")

    def test_ignores_unrelated_projects(self):
        projects = [dict(path=self.tree, projectId="id1", name="same"),
                    dict(path=self.tree + "-copy", projectId="id2", name="same")]
        row = next(paseo_scan.correlate(self.trees, projects, self.spaces, []))
        self.assertEqual(row["projects_at_path"], ["id1"])
