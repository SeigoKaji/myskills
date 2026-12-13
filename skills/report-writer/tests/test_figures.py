"""Exercise the shipped grid and verify embedded drawings after a workbook round trip."""

from importlib.util import find_spec
from io import BytesIO
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl import load_workbook
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [ROOT / "github-copilot/experiment-report/scripts", ROOT / "evaluation-report-workbook/scripts"]
with patch.object(sys, "path", [*map(str, SCRIPTS), *sys.path]):
    from figures import add_figures, link_gifs


class FigureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "報告"
        self.file = self.root / "frames/1.png"
        self.file.parent.mkdir(parents=True)
        Image.new("RGB", (600, 900), "green").save(self.file)
        self.book = load_workbook(ROOT / "templates/template.xlsx")

    def insert(self, entries):
        add_figures(self.book, "3.1", "A", entries, self.root)

    def saved(self):
        stream = BytesIO()
        self.book.save(stream)
        return load_workbook(stream)

    def test_four_line_captions_and_portrait_images_fit_two_slots(self):
        self.book["2.1 実験概要"]["D5"] = "既存の本文"
        caption = "=入力" + "あ" * 105
        figure = {"画像": "frames/1.png", "説明": caption}
        self.insert([figure] * 3)
        self.file.unlink()  # The saved report must not depend on the original image.
        book = self.saved()
        self.assertEqual(book.sheetnames[-2:], ["3.1 図 1", "3.1 図 2"])
        ws = book["3.1 図 1"]
        self.assertEqual(ws["D5"].data_type, "s")
        self.assertEqual(ws["D5"].font.name, book["2.1 実験概要"]["D5"].font.name)
        self.assertEqual(ws["B2"].style_id, book["2.1 実験概要"]["B2"].style_id)
        self.assertEqual(book["2.1 実験概要"]["D5"].value, "既存の本文")
        self.assertIn("$A$1:$AL$33", ws.print_area)
        self.assertEqual(len(ws._images), 2)
        self.assertEqual(len(book["3.1 図 2"]._images), 1)
        for image, start in zip(ws._images, (4, 19)):
            with self.subTest(start=start):
                lines = ws[f"D{start + 1}:D{start + 4}"]
                self.assertEqual("".join(cell.value for (cell,) in lines), caption)
                self.assertFalse(any(cell.alignment.wrap_text for (cell,) in lines))
                anchor = image.anchor
                self.assertEqual(anchor._from.col, 3)
                self.assertGreater(anchor._from.row, start + 4)
                self.assertLessEqual(anchor._from.row + anchor.ext.cy / 9525 / 28, start + 13)
                self.assertAlmostEqual(anchor.ext.cx / anchor.ext.cy, 600 / 900, places=5)

    def test_reject_paths_bad_png_and_bad_entries(self):
        invalid = self.root / "bad.png"
        Image.new("RGB", (10, 10)).save(invalid, format="JPEG")
        (self.root.parent / "outside.png").write_bytes(self.file.read_bytes())
        cases = [{"画像": name, "説明": "説明"} for name in (
            "bad.png", "../outside.png", str(self.file), "https://host/img.png",
            "C:/img.png", "./frames/1.png", "frames//1.png", r"frames\1.png",
        )]
        cases.extend([{"画像": "frames/1.png"}, {"画像": "frames/1.png", "説明": "あ" * 200},
                      {"画像": "frames/1.png", "数式": "x", "説明": "説明"},
                      {"数式": "x", "説明": " "}, {"数式": "\frac{a}{b}", "説明": "制御文字"}])
        for entry in cases:
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.insert([entry])

    def test_reject_links_even_within_folder(self):
        link = self.root / "linked.png"
        try:
            os.link(self.file, link)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            self.insert([{"画像": "linked.png", "説明": "リンク"}])

    def test_bundle_preserves_the_selected_frames_and_both_link_types(self):
        gif = self.root / "a.gif"
        Image.new("RGB", (90, 45), "red").save(
            gif, save_all=True, append_images=[Image.new("RGB", (90, 45), "blue")])
        (self.root / "b.gif").write_bytes(gif.read_bytes())
        other = self.root / "c.gif"
        Image.new("RGB", (60, 45), "green").save(other)
        entries = [{"GIF": "a.gif", "フレーム": 1, "説明": "試行1"},
                   {"GIF": "b.gif", "フレーム": 0, "説明": "試行2"},
                   {"GIF": "c.gif", "フレーム": 0, "説明": "試行3"},
                   {"画像": "frames/1.png", "説明": "静止画"}]
        assets = {}
        add_figures(self.book, "3.1", "A", entries, self.root, assets)
        self.assertEqual(assets, {"clip-001.gif": gif.read_bytes(), "clip-002.gif": other.read_bytes()})
        stream = BytesIO()
        self.book.save(stream)
        content = link_gifs(stream.getvalue(), assets)
        book = load_workbook(BytesIO(content))
        first, second = book.worksheets[-2:]
        self.assertEqual(first["C4"].hyperlink.target, "assets/clip-001.gif")
        self.assertIn("clip-001.gif（#1）", first["C4"].value)
        self.assertEqual(second["C4"].hyperlink.target, "assets/clip-002.gif")
        for preview, expected in zip(first._images, ((0, 0, 255), (255, 0, 0))):
            with Image.open(BytesIO(preview._data())) as png:
                self.assertEqual(png.getpixel((0, 0))[:3], expected)
        self.assertIsNone(second._images[1].anchor.pic.nvPicPr.cNvPr.hlinkClick)
        with ZipFile(BytesIO(content)) as result, ZipFile(stream) as original:
            for part in original.namelist():
                if not part.startswith("xl/drawings/_rels/"):
                    self.assertEqual(original.read(part), result.read(part))
            for i, ws in enumerate((first, second), 1):
                relationships = ET.fromstring(result.read(f"xl/drawings/_rels/drawing{i}.xml.rels"))
                links = {rel.get("Id"): rel for rel in relationships if rel.get("Type").endswith("/hyperlink")}
                self.assertEqual(len(links), 1)
                for preview in ws._images[:2 if i == 1 else 1]:
                    link = links[preview.anchor.pic.nvPicPr.cNvPr.hlinkClick.id]
                    self.assertEqual(link.get("Target"), f"assets/clip-{i:03}.gif")
                    self.assertEqual(link.get("TargetMode"), "External")

    def test_reject_bad_gifs_and_missing_bundle(self):
        gif = self.root / "a.gif"
        Image.new("RGB", (4, 4), "white").save(gif)
        (self.root / "fake.gif").write_bytes(self.file.read_bytes())
        entry = {"GIF": "a.gif", "フレーム": 0, "説明": "試行1"}
        with self.assertRaisesRegex(ValueError, "--bundle"):
            self.insert([entry])
        invalid = [{"フレーム": x} for x in (1, -1, True, "0", None)]
        invalid.extend({"GIF": x} for x in ("fake.gif", str(gif), "../a.gif", "file:///a.gif", "https://host/a.gif"))
        for change in invalid:
            assets = {}
            with self.subTest(change=change), self.assertRaises(ValueError):
                add_figures(self.book, "3.1", "A", [{**entry, **change}], self.root, assets)
            self.assertEqual(assets, {})

    def test_png_does_not_require_matplotlib(self):
        with patch.dict(sys.modules, {"matplotlib.font_manager": None}):
            self.insert([{"画像": "frames/1.png", "説明": "試行 A のコマ1"}])
            with self.assertRaisesRegex(ValueError, "matplotlib"):
                self.insert([{"数式": "r_t", "説明": "報酬"}])

    @unittest.skipUnless(find_spec("matplotlib"), "math rendering needs matplotlib")
    def test_mathtext_legacy_pixel_buffer(self):
        from matplotlib.mathtext import MathTextParser

        parse = MathTextParser.parse

        def buffer_only(*args, **kwargs):
            parsed = parse(*args, **kwargs)
            if hasattr(parsed, "image"):
                # Matplotlib 3.9 exposed the buffer protocol but no __array_interface__.
                return SimpleNamespace(image=memoryview(parsed.image))
            return parsed

        with patch.object(MathTextParser, "parse", buffer_only):
            self.insert([{"数式": "E=mc^2", "説明": "エネルギー"}])
        drawing, = self.saved()["3.1 図 1"]._images
        with Image.open(BytesIO(drawing._data())) as png:
            self.assertEqual(png.getchannel("A").getextrema(), (0, 255))

    @unittest.skipUnless(find_spec("matplotlib"), "math rendering needs matplotlib")
    def test_formula_is_transparent_supersampled_and_mathtext_only(self):
        self.insert([{"数式": r"r_t = \sum_{i=1}^{n} w_i r_{t,i} - \frac{v_t^2}{\Delta t}",
                      "説明": "各項の和から、速度の二乗を時間間隔で割った値を引く。"}])
        drawing, = self.saved()["3.1 図 1"]._images
        with Image.open(BytesIO(drawing._data())) as png:
            self.assertEqual(png.mode, "RGBA")
            self.assertEqual(png.getchannel("A").getextrema(), (0, 255))
            self.assertGreaterEqual(png.width, 4 * drawing.anchor.ext.cx / 9525)
        for invalid in (r"\input{data}", "$r_t$", "x+" * 100):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                self.insert([{"数式": invalid, "説明": "式"}])


if __name__ == "__main__":
    unittest.main()
