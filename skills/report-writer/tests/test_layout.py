"""Exercise layout checks with synthetic worksheets, kept entirely in memory."""
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
from pathlib import Path
import unittest

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("layout", ROOT / "evaluation-report-workbook/scripts/layout.py")
layout = module_from_spec(spec)
spec.loader.exec_module(layout)


def reopen(ws):
    data = BytesIO()
    ws.parent.save(data)
    data.seek(0)
    return load_workbook(data).active


class GridTests(unittest.TestCase):
    def setUp(self):
        self.ws = Workbook().active
        self.ws.column_dimensions.group("B", "K", hidden=False)
        self.ws.column_dimensions["B"].width = 2

    def test_saved_paragraph_preserves_styles_and_next_section(self):
        ws = self.ws
        ws["B8"] = "2.2 次節"
        ws["B3"].alignment = Alignment(wrap_text=True, shrink_to_fit=True, vertical="top")
        ws["B3"].font = Font(name="Yu Gothic", size=11, bold=True)
        ws.row_dimensions[3].height = 18
        text = "速度を10.5km/hにした。測定区間を通過した。"
        layout.write_grid(ws, "B3:K7", text)
        out = reopen(ws)
        self.assertEqual(layout.check_grid(out, "B3:K7"), [])
        lines = [c.value for c in out["B"][2:7] if c.value]
        self.assertGreater(len(lines), 1)
        self.assertEqual("".join(lines), text)
        self.assertTrue(any("10.5km/h" in s for s in lines))
        self.assertFalse(any(s.startswith(("、", "。")) for s in lines))
        self.assertTrue(out["B3"].font.bold)
        self.assertEqual(out["B3"].alignment.vertical, "top")
        self.assertEqual(out["B8"].value, "2.2 次節")
        self.assertEqual(out.column_dimensions["B"].width, 2)

    def test_ms_gothic_template_keeps_compact_rows_and_original_style(self):
        ws = self.ws
        ws["B3"].font = Font(name="ＭＳ Ｐゴシック", size=11)
        ws.row_dimensions[3].height = 13.5
        original_style = ws["B3"].style_id
        layout.write_grid(ws, "B3:K3", "本文")
        self.assertEqual(ws["B3"].style_id, original_style)
        self.assertIsNone(ws["B3"].alignment.wrap_text)
        layout.write_grid(ws, "B4:K4", "書式なし")
        self.assertEqual(ws["B4"].style_id, 0)
        out = reopen(ws)
        self.assertEqual(out.row_dimensions[3].height, 13.5)
        self.assertEqual(layout.check_grid(out, "B3:K4"), [])

    def test_grid_line_pt_override_controls_only_the_minimum_height(self):
        ws = self.ws
        ws["B3"].font = Font(name="游ゴシック", size=11)
        ws.row_dimensions[3].height = 16.5
        for pt in (None, 0, -1, float("nan"), True):
            with self.assertRaises(ValueError):
                layout.write_grid(ws, "B3:K3", "本文", line_pt=pt)
            self.assertIsNone(ws["B3"].value)
        layout.write_grid(ws, "B3:K3", "本文", line_pt=16.5)
        out = reopen(ws)
        self.assertEqual(out.row_dimensions[3].height, 16.5)
        self.assertTrue(layout.check_grid(out, "B3:K3"))
        self.assertEqual(layout.check_grid(out, "B3:K3", line_pt=16.5), [])
        self.assertTrue(layout.check_grid(out, "B3:B3", line_pt=16.5))

    def test_overflow_and_obstacles_do_not_partially_write(self):
        ws = self.ws
        for text in ("手動\n改行", "長文" * 60, "識別子" + "A" * 80):
            with self.assertRaises(ValueError):
                layout.write_grid(ws, "B3:K4", text)
            self.assertIsNone(ws["B3"].value)
        ws["G4"] = '=""'
        with self.assertRaises(ValueError):
            layout.write_grid(ws, "B3:K4", "確認")
        self.assertEqual(ws["G4"].value, '=""')
        self.assertIsNone(ws["B3"].value)
        ws.merge_cells("J5:L5")
        with self.assertRaises(ValueError):
            layout.write_grid(ws, "B5:K6", "確認")
        ws.row_dimensions[7].height = 8
        with self.assertRaises(ValueError):
            layout.write_grid(ws, "B7:K7", "確認")

    def test_saved_grid_flags_clipping_even_with_empty_looking_formula(self):
        ws = self.ws
        ws["B3"] = "長い文章が途中で\n切れてしまう例。"
        ws["B3"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[3].height = 10
        ws["D3"] = '=""'
        problems = layout.check_grid(reopen(ws), "B3:K3")
        for fragment in ("D3", "B3 行高", "B3 折り返し", "B3 1行", "B3 右端"):
            self.assertTrue(any(fragment in p for p in problems), problems)

    def test_disallow_other_sheets_and_illegal_later_text(self):
        ws = self.ws
        for area, text in (("Other!B3:K5", "確認"), ("B3:K5", "最初の行に収まらない文の後に\x00")):
            with self.assertRaises(ValueError):
                layout.write_grid(ws, area, text)
            self.assertIsNone(ws["B3"].value)
        layout.write_grid(ws, "Sheet!B3:K3", "確認")
        self.assertEqual(layout.check_grid(ws, "B3:K3"), [])
        with self.assertRaises(ValueError):
            layout.check_table(ws, "Other!B3:K3", None)

    def test_use_an_earlier_clause_break_only_when_it_costs_no_extra_row(self):
        ws = Workbook().active
        ws.column_dimensions.group("D", "AJ", hidden=False)
        ws.column_dimensions["D"].width = 2.15
        first = "測定した時間と判定基準を照合し、"
        second = "同じ試験条件で全検体が基準を満たすかを確認した。"
        layout.write_grid(ws, "D3:AJ4", first + second)
        self.assertEqual((ws["D3"].value, ws["D4"].value), (first, second))
        longer = first + "い" * 49
        layout.write_grid(ws, "D6:AJ7", longer)
        self.assertEqual(ws["D6"].value + ws["D7"].value, longer)
        self.assertGreater(len(ws["D6"].value), len(first))
        self.assertEqual(layout.check_grid(reopen(ws), "D6:AJ7"), [])

    def test_measurements_stay_together_across_grid_rows(self):
        for value in ("10.2秒", "10.2 ミリ秒", "10.2％", "10.2 %", "10.2 km/h", "１０．２秒"):
            with self.subTest(value=value):
                ws = Workbook().active
                ws.column_dimensions["B"].width = 17  # Effective capacity of 16.
                text = "測定の結果は" + value + "であった。"
                layout.write_grid(ws, "B3:B5", text)
                out = reopen(ws)
                lines = [out.cell(i, 2).value or "" for i in range(3, 6)]
                self.assertEqual("".join(lines), text)
                self.assertEqual(lines[0], "測定の結果は")
                self.assertTrue(lines[1].startswith(value))
                self.assertEqual(layout.check_grid(out, "B3:B5"), [])

    def test_quantity_wider_than_grid_does_not_partially_write(self):
        ws = self.ws
        ws.column_dimensions["B"].width = 7
        ws["B3"].alignment = Alignment(wrap_text=True)
        ws["B6"] = "次節"
        with self.assertRaises(ValueError):
            layout.write_grid(ws, "B3:B5", "結果は10.2 ミリ秒")
        self.assertTrue(all(ws.cell(i, 2).value is None for i in range(3, 6)))
        self.assertTrue(ws["B3"].alignment.wrap_text)
        self.assertEqual(ws["B6"].value, "次節")

    def test_do_not_stack_one_character_per_row(self):
        ws = self.ws
        ws.column_dimensions["B"].width = 3.5
        with self.assertRaises(ValueError):
            layout.write_grid(ws, "B3:B8", "実験結果")
        ws["B3"], ws["B4"] = "実", "験"
        self.assertTrue(layout.check_grid(reopen(ws), "B3:B8"))

    def test_literal_and_hidden_column(self):
        layout.write_grid(self.ws, "B3:K3", "=1+1")
        self.assertEqual(reopen(self.ws)["B3"].data_type, "s")
        self.ws.column_dimensions["B"].hidden = True
        self.assertTrue(layout.check_grid(self.ws, "B3:K3"))


class TableTests(unittest.TestCase):
    def test_three_lines_use_the_font_and_size_unless_measured(self):
        ws = Workbook().active
        ws["A1"] = "一\n二\n三"
        ws["A1"].alignment = Alignment(wrap_text=True)
        for font, heights in (("ＭＳ ゴシック", (36, 39, 42)), ("MS PMincho", (36, 39, 42)),
                              ("游ゴシック", (49.5, 54, 60)), ("Yu Gothic", (49.5, 54, 60)),
                              ("游ゴシック Medium", (49.5, 54, 60)),
                              ("Yu Gothic Medium", (49.5, 54, 60)),
                              ("游ゴシック UI", (48, 49.5, 52.5)),
                              ("Yu Gothic UI", (48, 49.5, 52.5)),
                              ("メイリオ", (48, 52.5, 57)), ("Meiryo UI", (40.5, 45, 48))):
            for size, required in enumerate(heights, 10):
                with self.subTest(font=font, size=size):
                    ws["A1"].font = Font(name=font, size=size)
                    ws.row_dimensions[1].height = required - 0.5
                    self.assertTrue(layout.check_table(ws, "A1", None))
                    ws.row_dimensions[1].height = required
                    self.assertEqual(layout.check_table(ws, "A1", None), [])
        ws["A1"].font = Font(name="Yu Gothic", size=11)
        ws.row_dimensions[1].height = 45
        out = reopen(ws)
        self.assertTrue(layout.check_table(out, "A1", None))
        self.assertEqual(layout.check_table(out, "A1", None, line_pt=15), [])
        self.assertTrue(layout.check_table(out, "A1", None, line_pt=15.5))
        self.assertEqual(out.row_dimensions[1].height, 45)

    def test_merged_width_and_row_height(self):
        ws = Workbook().active
        ws.merge_cells("B2:C2")
        ws["B2"] = "実験の条件"
        ws["B3"] = "あいうえおか"
        ws["B3"].alignment = Alignment(wrap_text=True)
        ws["C3"] = 123.4
        self.assertEqual(len(layout.check_table(ws, "B2:C3", None)), 1)
        ws.row_dimensions[3].height = 32
        self.assertEqual(layout.check_table(reopen(ws), "B2:C3", None), [])
        ws.column_dimensions["B"].width = 3.5
        ws.row_dimensions[3].height = 160
        problems = layout.check_table(ws, "B2:C3", None)
        self.assertTrue(any("B3 列幅" in p for p in problems), problems)

    def test_japanese_width_rounds_per_line_and_numbers_do_not_wrap(self):
        ws = Workbook().active
        ws.column_dimensions["A"].width = 8
        ws["A1"] = "あいうえおかき"  # Only three full-width characters fit on each line.
        ws["A1"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[1].height = 30
        ws["A2"] = 12345678
        ws["A2"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[2].height = 70
        ws["A3"] = "短い"
        ws["A3"].alignment = Alignment(wrap_text=True)
        problems = layout.check_table(reopen(ws), "A1:A3", None)
        for fragment in ("A1 行高不足", "A2 列幅不足", "A3 1行"):
            self.assertTrue(any(fragment in p for p in problems), problems)
        ws.row_dimensions[1].height = 45
        ws["A2"] = 123
        self.assertEqual(layout.check_table(reopen(ws), "A1:A3", ws), [])

    def test_preserve_plain_style_and_detect_new_excel_table(self):
        original = Workbook().active
        original.append(["条件", "結果"])
        original.append(["低速", 2])
        original["A1"].fill = PatternFill("solid", fgColor="008080")
        ws = reopen(original)
        self.assertEqual(layout.check_table(ws, "A1:B2", original), [])
        ws["B1"].fill = PatternFill("solid", fgColor="0000FF")
        ws["A2"].font = Font(color="FF0000")
        ws["B2"].alignment = Alignment(shrink_to_fit=True)
        ws["E1"].fill = PatternFill("solid", fgColor="FF0000")
        table = Table(displayName="Results", ref="A1:B2")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(table)
        out = reopen(ws)
        problems = layout.check_table(out, "A1:B2", original)
        self.assertEqual(len(problems), 4, problems)
        for fragment in ("Excelテーブル", "B1 塗り", "A2 塗り", "B2 縮小"):
            self.assertTrue(any(fragment in p for p in problems), problems)
        ws["B2"].alignment = Alignment()
        self.assertEqual(layout.check_table(ws, "A1:B2", out), [])
        ws.tables["Results"].tableStyleInfo.showRowStripes = False
        self.assertEqual(len(layout.check_table(ws, "A1:B2", out)), 1)


if __name__ == "__main__":
    unittest.main()
