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


class GitHubPackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.command = self.root / "build_github_skill.py"
        shutil.copyfile(ROOT / self.command.name, self.command)
        self.package = self.root / "github-copilot-experiment-report.zip"

    def run_builder(self):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.command)],
                              cwd=self.root, capture_output=True, encoding="utf-8")

    def test_install_tree_with_fixed_workbook_and_no_other_files(self):
        sources = {
            f"{skill}/{name}": f"github-copilot/{skill}/{name}"
            for skill, resources in (("experiment-report", REPORT), ("experiment-delivery", DELIVERY))
            for name in resources
        }
        sources.update({
            "experiment-report/references/AGENTS.snippet.md": "github-copilot/AGENTS.snippet.md",
            "experiment-report/scripts/layout.py": "evaluation-report-workbook/scripts/layout.py",
            "experiment-report/scripts/render_workbook.py": "evaluation-report-workbook/scripts/render_workbook.py",
            "experiment-report/assets/template.xlsx": "templates/template.xlsx",
        })
        for source in sources.values():
            destination = self.root / source
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / source, destination)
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
            self.assertCountEqual(archive.namelist(), [prefix + name for name in sources])
            for name, source in sources.items():
                self.assertEqual(archive.read(prefix + name), (ROOT / source).read_bytes())

    def test_missing_sources_do_not_replace_previous_build(self):
        self.package.write_bytes(b"previous build")
        self.assertNotEqual(self.run_builder().returncode, 0)
        self.assertEqual(self.package.read_bytes(), b"previous build")


if __name__ == "__main__":
    unittest.main()
