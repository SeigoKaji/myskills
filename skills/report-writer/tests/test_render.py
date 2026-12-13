"""Check preview isolation, page coverage and rasterization."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / "evaluation-report-workbook/scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import render_workbook as preview

POPPLER = shutil.which("pdfinfo") and shutil.which("pdftoppm")
OFFICE = shutil.which("soffice") or shutil.which("libreoffice")


class RenderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "報告 下書き.xlsx"
        self.source.write_bytes(b"original")
        self.output = Path(folder.name) / "preview"

    def test_existing_preview_is_never_reused(self):
        self.output.mkdir()
        stale = self.output / "page-1.png"
        stale.write_bytes(b"previous")
        with patch.object(preview, "_run") as run, self.assertRaises(FileExistsError):
            preview.render(self.source, self.output)
        run.assert_not_called()
        self.assertEqual(stale.read_bytes(), b"previous")

    def test_success_code_without_pdf_is_a_failure(self):
        with patch.object(preview, "_run", return_value=""), self.assertRaises(RuntimeError):
            preview.render(self.source, self.output)
        self.assertFalse(self.output.exists())

    def test_partial_rasterization_is_not_published(self):
        def fake_run(work, tool, *args):
            if "--convert-to" in args:
                (work / self.source.with_suffix(".pdf").name).write_bytes(b"PDF")
            elif tool == "pdfinfo":
                return "Pages: 2\n"
            elif tool == "pdftoppm":
                Image.new("RGB", (3, 3)).save(work / "pages/page-1.png")

        with patch.object(preview, "_run", fake_run), self.assertRaisesRegex(RuntimeError, "2 pages"):
            preview.render(self.source, self.output)
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(POPPLER, "needs Poppler")
    def test_real_poppler_renders_both_pages_from_an_isolated_copy(self):
        run = preview._run

        def convert(work, tool, *args):
            if "--convert-to" not in args:
                return run(work, tool, *args)
            book = Path(args[-1])
            self.assertEqual(book.parent, work)
            self.assertEqual(book.name, self.source.name)
            self.assertEqual(book.read_bytes(), b"original")
            book.write_bytes(b"changed")
            white, black = (Image.new("RGB", (72, 72), c) for c in ("white", "black"))
            white.save(book.with_suffix(".pdf"), save_all=True, append_images=[black])
            return ""

        with patch.object(preview, "_run", convert):
            self.assertEqual(preview.render(self.source, self.output), 2)
        self.assertEqual(self.source.read_bytes(), b"original")
        pages = sorted(self.output.iterdir())
        self.assertEqual(len(pages), 2)
        for page, color in zip(pages, ((255, 255, 255), (0, 0, 0))):
            with Image.open(page) as image:
                self.assertEqual(image.size, (150, 150))
                self.assertEqual(image.getpixel((75, 75)), color)

    @unittest.skipUnless(OFFICE and POPPLER, "needs LibreOffice and Poppler")
    def test_cli_renders_two_printable_sheets(self):
        from openpyxl import Workbook

        book = Workbook()
        book.active["A1"] = "first"
        book.create_sheet()["A1"] = "second"
        book.save(self.source)
        original = self.source.read_bytes()
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "render_workbook.py"), self.source, self.output],
            capture_output=True, text=True, errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list(self.output.glob("page-*.png"))), 2)
        self.assertEqual(self.source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
