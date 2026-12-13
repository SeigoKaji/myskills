"""Check the bundled workbook itself. All edits and round trips stay in memory."""
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import unittest

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates/template.xlsx"
spec = spec_from_file_location("layout", ROOT / "evaluation-report-workbook/scripts/layout.py")
layout = module_from_spec(spec)
spec.loader.exec_module(layout)

SHEETS = [
    "表紙", "変更履歴", "要約", "目的", "1.1 ソースコードの構成", "1.2 ソースコードの実行方法",
    "2.1 実験概要", "2.2 実験条件", "2.3 実験結果", "2.4 考察・結論", "付録",
]


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.book = load_workbook(BytesIO(TEMPLATE.read_bytes()))

    def test_sheet_order_and_cover_fields(self):
        self.assertEqual(self.book.sheetnames, SHEETS)
        for ws in self.book:
            self.assertEqual(ws.sheet_state, "visible", ws.title)
            self.assertTrue(ws.print_area, ws.title)
            self.assertEqual(str(ws.page_setup.paperSize), ws.PAPERSIZE_A4)
            self.assertEqual(ws.page_setup.orientation, "portrait")
        cover = self.book["表紙"]
        for address, field in (("M9", "報告書名"), ("M14", "版"), ("M16", "更新日")):
            self.assertIn(field, cover[address].value)
            self.assertFalse(cover[address].alignment.shrink_to_fit)

    def test_blank_tables_have_room_for_headings_and_keep_plain_body_rows(self):
        tables = [
            ("変更履歴", 2, "E12", ["Version", "日付", "内容", "変更箇所\n（sheet名）", "作成者"]),
            ("2.2 実験条件", 3, "E21", ["実験番号", "項目", "設定値", "単位", "備考"]),
            ("2.3 実験結果", 3, "F21", ["実験番号", "評価項目", "測定値", "単位", "判定", "備考"]),
        ]
        for name, header, last, labels in tables:
            with self.subTest(sheet=name):
                ws = self.book[name]
                self.assertEqual(ws["A1"].value, name)
                self.assertEqual([c.value for c in ws[header]], labels)
                self.assertFalse(ws.tables)
                self.assertFalse(ws.conditional_formatting)
                # The history heading alone has a grey fill and one two-line label.
                for c in ws[header]:
                    self.assertEqual(bool(c.alignment.wrap_text), "\n" in c.value)
                    if name == "変更履歴":
                        self.assertEqual(c.fill.fgColor.rgb[-6:], "E7E7E7")
                area = f"A{header}:{last}"
                self.assertEqual(layout.check_table(ws, area, ws if header == 2 else None), [])
                for row in ws[f"A{header + 1}:{last}"]:
                    self.assertGreaterEqual(ws.row_dimensions[row[0].row].height, 18)
                    for c in row:
                        self.assertIsNone(c.value)
                        self.assertIsNone(c.fill.patternType)
                        self.assertFalse(c.alignment.wrap_text or c.alignment.shrink_to_fit)
                        self.assertTrue(c.border.bottom.style)

    def test_grid_paragraphs_survive_round_trip_without_moving_headings(self):
        areas = {
            "D5:AJ12": "測定した時間と判定基準を照合し、同じ試験条件で全検体が基準を満たすかを確認した。"
                       "判定の対象には、開始時刻と終了時刻を記録できた検体だけを含めた。",
            "D15:AJ22": "最長の測定時間は10.2秒だった。",
            "D25:AJ32": "基準を超えた検体を再測定する。",
        }
        names = SHEETS[2:7] + SHEETS[9:]
        headings = ("B2", "C4", "C14", "C24")
        original = {}
        for name in names:
            ws = self.book[name]
            original[name] = [ws[a].value for a in headings]
            self.assertTrue(all(original[name]), name)
            self.assertGreater(ws["B2"].font.sz, ws["C4"].font.sz)
            self.assertGreater(ws["C4"].font.sz, ws["D5"].font.sz)
            for column in ws["D5:AJ5"][0]:
                self.assertAlmostEqual(ws.column_dimensions[column.column_letter].width, 2.15, places=2)
            for area, text in areas.items():
                for start, *_ in ws[area]:
                    self.assertFalse(start.alignment.wrap_text or start.alignment.shrink_to_fit)
                layout.write_grid(ws, area, text)
        output = BytesIO()
        self.book.save(output)
        saved = load_workbook(output)
        for name in names:
            with self.subTest(sheet=name):
                ws = saved[name]
                self.assertEqual([ws[a].value for a in headings], original[name])
                self.assertTrue(ws["D6"].value)
                for area, text in areas.items():
                    self.assertEqual(layout.check_grid(ws, area), [])
                    self.assertEqual("".join(row[0].value or "" for row in ws[area]), text)


if __name__ == "__main__":
    unittest.main()
