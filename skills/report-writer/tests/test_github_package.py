"""Verify the GitHub Copilot distribution separately from Agent Builder."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REPORT = (
    "SKILL.md", "references/input.md", "references/stages.md", "scripts/build_report.py",
    "scripts/gif_frames.py", "scripts/stage_report.py", "scripts/figures.py",
)
DELIVERY = ("SKILL.md", "references/manifest.md", "scripts/copy_delivery.py")
WRITING = "writing-technical-japanese/SKILL.md"


class GitHubPackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "report-writer"
        self.root.mkdir()
        self.command = self.root / "build_github_skill.py"
        shutil.copyfile(ROOT / self.command.name, self.command)
        self.package = self.root / "github-copilot-experiment-report.zip"

        self.sources = {
            f"{skill}/{name}": f"github-copilot/{skill}/{name}"
            for skill, resources in (("experiment-report", REPORT), ("experiment-delivery", DELIVERY))
            for name in resources
        }
        self.sources.update({
            "experiment-report/references/AGENTS.snippet.md": "github-copilot/AGENTS.snippet.md",
            "experiment-report/scripts/layout.py": "evaluation-report-workbook/scripts/layout.py",
            "experiment-report/scripts/render_workbook.py": "evaluation-report-workbook/scripts/render_workbook.py",
            "experiment-report/assets/template.xlsx": "templates/template.xlsx",
            WRITING: f"../writing-technical-japanese-installer/{WRITING}",
        })
        for source in self.sources.values():
            destination = self.root / source
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, destination)
        self.writing = self.root / self.sources[WRITING]
        with ZipFile(self.root / "writing-technical-japanese.zip", "w") as old_zip:
            old_zip.writestr("SKILL.md", b"old version")

    def run_builder(self):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.command)],
                              cwd=self.root.parent, capture_output=True, encoding="utf-8")

    def test_install_tree_with_fixed_workbook_and_no_other_files(self):
        self.writing.with_name("notes.md").write_bytes(b"private notes")
        private = self.root / "evaluation-report-workbook/assets/template.xlsx"
        private.parent.mkdir()
        private.write_bytes(b"private override")
        (self.root / "github-copilot/experiment-report/report.json").write_bytes(b"private data")
        (self.root / "github-copilot/experiment-delivery/delivery.json").write_bytes(b"private list")
        # Viewing bundles and source GIFs belong to their project, not the skill ZIP.
        assets = self.root / "github-copilot/experiment-report/assets"
        assets.mkdir()
        (assets / "clip-001.gif").write_bytes(b"private GIF")
        (assets.parent / "report.xlsx").write_bytes(b"private report")
        (self.root / "AGENTS.md").write_text("local rules", encoding="utf-8")
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)
        prefix = ".github/skills/"
        with ZipFile(self.package) as archive:
            self.assertCountEqual(archive.namelist(), [prefix + name for name in self.sources])
            for name, source in self.sources.items():
                self.assertEqual(archive.read(prefix + name), (ROOT / source).read_bytes())
            report = archive.read(prefix + "experiment-report/SKILL.md").decode("utf-8")
            self.assertIn("../" + WRITING, report)

    def test_missing_writing_source_does_not_replace_previous_build(self):
        self.writing.unlink()
        self.package.write_bytes(b"previous build")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("writing-technical-japanese-installer", result.stderr)
        self.assertEqual(self.package.read_bytes(), b"previous build")


if __name__ == "__main__":
    unittest.main()
