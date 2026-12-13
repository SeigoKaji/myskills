"""Exercise the installed delivery skill without importing experiment code."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "github-copilot/experiment-delivery/scripts/copy_delivery.py"
SPEC = importlib.util.spec_from_file_location("copy_delivery", SOURCE)
delivery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(delivery)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.repo = self.base / "repo"
        self.script = self.repo / ".github/skills/experiment-delivery/scripts/copy_delivery.py"
        self.script.parent.mkdir(parents=True)
        shutil.copyfile(SOURCE, self.script)
        self.output = self.base / "納品"
        self.manifest = self.repo / ".report-work/delivery.json"
        self.manifest.parent.mkdir()
        self.chosen = {
            "src/env.py": b"raise RuntimeError('do not execute this file')\n",
            "configs/実験 B.yaml": b"seed: 42\n",
            "input/data.bin": b"\xff\x00" * 600000,
        }
        self.private = [".report-work/plan.json", ".git/config", ".env.local", "src/.env",
                        "secrets/api.json", "service-account.json", "token.key", "train.log",
                        "logs/run.csv", "src/__pycache__/env.pyc"]
        for name, content in {**self.chosen, **dict.fromkeys(self.private, b"excluded")}.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.files = {name: hashlib.sha256(data).hexdigest() for name, data in self.chosen.items()}
        self.write_manifest(self.files)

    def write_manifest(self, files):
        self.manifest.write_text(json.dumps({"files": files}, ensure_ascii=False), encoding="utf-8-sig")

    def run_cli(self, *options, output="../納品"):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", self.script,
                               ".report-work/delivery.json", output, *options],
                              cwd=self.repo, capture_output=True, encoding="utf-8")

    def assert_rejected(self, **kwargs):
        result = self.run_cli("--copy", **kwargs)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.base.glob(".delivery-*")))

    def test_list_then_copy_exact_files_and_refuse_existing_destination(self):
        if os.name == "posix":
            (self.repo / "src/env.py").chmod(0o755)
        original = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        preview = self.run_cli()
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(preview.stdout.splitlines()[:-1], list(self.chosen))
        self.assertFalse(self.output.exists())
        result = self.run_cli("--copy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({p.relative_to(self.output).as_posix(): p.read_bytes()
                          for p in self.output.rglob("*") if p.is_file()}, self.chosen)
        if os.name == "posix":
            self.assertTrue(os.access(self.output / "src/env.py", os.X_OK))
        self.assertEqual({p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}, original)
        marker = self.output / "src/env.py"
        marker.write_bytes(b"existing delivery")
        self.assertNotEqual(self.run_cli("--copy").returncode, 0)
        self.assertEqual(marker.read_bytes(), b"existing delivery")

    def test_refuse_unsafe_paths_and_private_names_even_when_listed(self):
        other = self.base / "outside"
        other.write_bytes(b"excluded")
        bad = ["", ".", "..", "../outside", "src/../../outside", r"..\outside", str(other),
               "/etc/passwd", "C:/data", "C:data", r"\\host\share", "src//env.py",
               "src/./env.py", "src/", "src/*", "src/data:stream", "CON.txt", ".git /config"]
        with patch.object(Path, "cwd", return_value=self.repo):
            for name in bad + self.private:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self.write_manifest({name: hashlib.sha256(b"excluded").hexdigest()})
                    delivery.deliver(self.manifest, self.output, copy=True)
        self.assertFalse(self.output.exists())
        self.write_manifest({"src": "0"*64})
        self.assert_rejected()

    def test_invalid_or_ambiguous_manifest_cannot_copy(self):
        for raw in ["{}", '{"files": {}}', '{"files": []}', '{"files": {"x": "bad"}}',
                    '{"files": {}, "files": {}}', '{"files": {"x": null, "x": null}}',
                    json.dumps({"files": {"src/env.py": "0"*64, "Src/ENV.py": "0"*64}})]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.manifest.write_text(raw, encoding="utf-8")
                delivery._read_manifest(self.repo, self.manifest)
        self.assert_rejected()

    def test_missing_and_changed_sources_leave_no_partial_delivery(self):
        path = self.repo / "input/data.bin"
        path.write_bytes(b"different version")
        self.assertNotEqual(self.run_cli().returncode, 0)
        self.assert_rejected()
        path.unlink()
        self.assert_rejected()

    def test_no_new_output_inside_repo_or_replacement_of_empty_folder(self):
        self.assert_rejected(output="src/result")
        self.assert_rejected(output="../repo/result")
        self.assertFalse((self.repo / "src/result").exists())
        self.assertFalse((self.repo / "result").exists())
        existing = self.base / "existing"
        existing.mkdir()
        self.assert_rejected(output=existing)
        self.assertEqual(list(existing.iterdir()), [])

    def test_refuse_linked_parent_for_both_source_and_output(self):
        linked = self.repo / "linked"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(self.base), str(linked))
        else:
            linked.symlink_to(self.base, target_is_directory=True)
        (self.base / "other.py").write_bytes(b"outside")
        self.write_manifest({"linked/other.py": hashlib.sha256(b"outside").hexdigest()})
        self.assert_rejected()
        self.write_manifest(self.files)
        self.assert_rejected(output="linked/納品")

    def test_refuse_file_link_to_unlisted_source(self):
        linked = self.repo / "src/other.py"
        if os.name == "nt":
            linked.hardlink_to(self.repo / "src/env.py")
        else:
            linked.symlink_to(self.repo / "src/env.py")
        self.write_manifest({"src/other.py": self.files["src/env.py"]})
        self.assert_rejected()

    def test_verify_staged_files_and_recheck_source_before_publish(self):
        verify = delivery._verify

        def corrupt(folder, files):
            (folder / "src/env.py").write_bytes(b"changed in staging")
            verify(folder, files)

        def extra(folder, files):
            (folder / "unlisted").write_bytes(b"not requested")
            verify(folder, files)

        def changed(folder, files):
            verify(folder, files)
            (self.repo / "src/env.py").write_bytes(b"changed during copy")

        for failure in [corrupt, extra, changed]:
            with self.subTest(failure=failure.__name__), patch.object(Path, "cwd", return_value=self.repo):
                with patch.object(delivery, "_verify", side_effect=failure), self.assertRaises(ValueError):
                    delivery.deliver(self.manifest, self.output, copy=True)
                self.assertFalse(self.output.exists())
                self.assertFalse(list(self.base.glob(".delivery-*")))


if __name__ == "__main__":
    unittest.main()
