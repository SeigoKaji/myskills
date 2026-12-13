"""Exercise the deployment command in isolation, without reading local assets."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SKILL = "evaluation-report-workbook"
RESOURCES = ("SKILL.md", "references/layout-style.md",
             "scripts/layout.py", "scripts/render_workbook.py")


class PackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.command = root / "build_workbook_zip.py"
        shutil.copyfile(ROOT / self.command.name, self.command)
        self.skill = root / SKILL
        self.bundled = root / "templates/template.xlsx"
        self.bundled.parent.mkdir()
        self.template = self.skill / "assets/template.xlsx"
        self.template.parent.mkdir(parents=True)
        self.package = root / (SKILL + ".zip")
        for name in RESOURCES:
            destination = self.skill / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / SKILL / name, destination)

    def run_builder(self):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.command)],
                              cwd=self.skill, capture_output=True, encoding="utf-8")

    def test_default_template_uses_bundled_workbook(self):
        shutil.copyfile(ROOT / "templates/template.xlsx", self.bundled)
        before = self.bundled.read_bytes()
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.bundled), result.stdout)
        self.assertIn(hashlib.sha256(before).hexdigest(), result.stdout)
        self.assertEqual(self.bundled.read_bytes(), before)
        self.assertFalse(self.template.exists())
        with ZipFile(self.package) as package:
            self.assertCountEqual(package.namelist(), [*RESOURCES, "assets/template.xlsx"])
            self.assertEqual(package.read("assets/template.xlsx"), before)

    def test_only_skill_files_and_unmodified_local_override(self):
        shutil.copyfile(ROOT / "templates/template.xlsx", self.bundled)
        shutil.copyfile(self.bundled, self.template)
        with ZipFile(self.template, "a") as book:
            book.comment = b"local"
        before = self.template.read_bytes()
        (self.template.parent / "old.xlsx").write_bytes(b"private")
        (self.skill / "scripts/extra.py").write_bytes(b"private")
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(hashlib.sha256(before).hexdigest(), result.stdout)
        self.assertIn(str(self.template), result.stdout)
        self.assertEqual(self.template.read_bytes(), before)
        self.assertEqual(self.bundled.read_bytes(), (ROOT / "templates/template.xlsx").read_bytes())
        with ZipFile(self.package) as package:
            self.assertCountEqual(package.namelist(), [*RESOURCES, "assets/template.xlsx"])
            for name in package.namelist():
                self.assertEqual(package.read(name), (self.skill / name).read_bytes())

    def test_missing_both_templates(self):
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("template.xlsx", result.stderr)
        self.assertFalse(self.package.exists())

    def test_invalid_override_does_not_fall_back_or_replace_package(self):
        shutil.copyfile(ROOT / "templates/template.xlsx", self.bundled)
        self.template.write_bytes(b"not an OOXML workbook")
        self.package.write_bytes(b"previous build")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(str(self.template), result.stderr)
        self.assertEqual(self.package.read_bytes(), b"previous build")


if __name__ == "__main__":
    unittest.main()
