"""Exercise the installed GitHub skill entry point against the shipped template."""

from datetime import date
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
NOTE = "記録装置の交換前の値は取り消し、交換後に再測定した値を採用した。超過の原因はまだ特定できていない。"


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        skill = self.folder / ".github/skills/experiment-report"
        self.script = skill / "scripts/build_report.py"
        self.template = skill / "assets/template.xlsx"
        self.template.parent.mkdir(parents=True)
        self.script.parent.mkdir()
        shutil.copyfile(ROOT / "templates/template.xlsx", self.template)
        shutil.copyfile(ROOT / "github-copilot/experiment-report/scripts/build_report.py", self.script)
        shutil.copyfile(ROOT / "evaluation-report-workbook/scripts/layout.py", self.script.with_name("layout.py"))
        self.request = self.folder / "実験記録.json"
        self.output = self.folder / "実験 下書き.xlsx"

    def run_report(self, data):
        return self.run_json(json.dumps(data, ensure_ascii=False))

    def run_json(self, raw):
        self.request.write_text(raw, encoding="utf-8-sig")
        return subprocess.run([sys.executable, "-B", "-X", "utf8", self.script, self.request, self.output],
                              cwd=self.folder, capture_output=True, encoding="utf-8")

    def test_fill_copy_with_gif_observation_reward_and_missing_measurement(self):
        original = self.template.read_bytes()
        base = load_workbook(self.template)
        title = "走行条件と報酬関数の変更による交差点での車両の挙動の評価"
        reward = "= -2 * e + bonus"
        note = "trial.gif のフレーム0と5では、交差点内の車両の位置が異なった。"
        result = self.run_report({
            "報告書名": title, "版": "1.0", "更新日": "2026-12-13",
            "変更履歴": [["1.0", "2026-12-13", "初版", "全体", None]],
            "実験概要": ["経路を比較した。", None, reward],
            "実験条件": [["001", "位置誤差の係数", -2, "点/m", "=raw"]],
            "実験結果": [["001", "失敗回数", 0, "回", "保留", NOTE],
                       ["002", "失敗回数", None, "回", "保留", None]],
            "付録": [note, None, "結果は results.csv の2行目を参照。"],
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("C5", result.stdout)
        self.assertEqual(self.template.read_bytes(), original)
        book = load_workbook(self.output)
        self.assertEqual(book.sheetnames, base.sheetnames)
        self.assertEqual(book["表紙"]["M9"].value + book["表紙"]["M10"].value, title)
        self.assertEqual(book["表紙"]["M16"].value, "Last update: 2026/12/13")
        self.assertEqual(book["変更履歴"]["B3"].value, date(2026, 12, 13))
        self.assertEqual(book["2.1 実験概要"]["D25"].value, reward)
        self.assertEqual(book["2.1 実験概要"]["D25"].data_type, "s")
        self.assertEqual(book["2.2 実験条件"]["E4"].data_type, "s")
        ws = book["2.3 実験結果"]
        self.assertEqual(ws["A4"].value, "001")
        self.assertEqual((ws["C4"].value, ws["C5"].value), (0, None))
        self.assertEqual(ws["F4"].value, NOTE)
        self.assertTrue(ws["F4"].alignment.wrap_text)
        self.assertGreater(ws.row_dimensions[4].height, 54)
        self.assertEqual(ws.print_area, base[ws.title].print_area)
        self.assertEqual(ws.page_setup.fitToHeight, 1)
        self.assertEqual("".join(row[0].value or "" for row in book["付録"]["D5:D12"]), note)

    def test_long_notes_keep_one_page_wide_and_repeat_headers(self):
        result = self.run_report({"報告書名": "測定", "実験結果": [
            [i, "誤差", 0.1, "m", None, NOTE] for i in range(12)
        ]})
        self.assertEqual(result.returncode, 0, result.stderr)
        ws = load_workbook(self.output)["2.3 実験結果"]
        self.assertEqual((ws.page_setup.fitToWidth, ws.page_setup.fitToHeight), (1, 0))
        self.assertEqual(ws.print_title_rows, "$1:$3")
        self.assertIn("$F$15", ws.print_area)

    def test_extend_both_detail_tables_without_copying_notes(self):
        rows = [[str(i), "誤差", i / 100, "m", None] for i in range(19)]
        rows[17][-1] = NOTE
        result = self.run_report({"報告書名": "測定", "実験条件": rows,
                                  "実験結果": [row[:-1] + ["保留", row[-1]] for row in rows]})
        self.assertEqual(result.returncode, 0, result.stderr)
        book = load_workbook(self.output)
        for name, last in [("2.2 実験条件", "E"), ("2.3 実験結果", "F")]:
            ws = book[name]
            self.assertEqual(ws["C22"].value, 0.18)
            self.assertEqual(ws["C22"]._style, ws["C4"]._style)
            self.assertIsNone(ws[last + "22"].value)
            self.assertFalse(ws[last + "22"].alignment.wrap_text)
            self.assertLess(ws.row_dimensions[22].height, ws.row_dimensions[21].height)
            self.assertEqual(ws.print_title_rows, "$1:$3")
            self.assertEqual(ws.page_setup.fitToHeight, 0)
            self.assertIn(f"${last}$22", ws.print_area)
        self.assertEqual(book.sheetnames[-1], "付録")

    def test_reject_invalid_inputs_without_publishing_file(self):
        cases = [
            ({"実験結論": []}, "実験結論"),
            ({"目的": ["上限" * 400, None, None]}, "目的"),
            ({"実験結果": [["1", "時間", "10.2秒", "秒", None, None]]}, "C4"),
            ({"変更履歴": [[None] * 5] * 11}, "10行"),
            ({"実験条件": [[None] * 5] * 18 + [["019", "項目", 1, "m", "長" * 500]]}, "E22"),
            ({"変更履歴": [["1.0", "2026-02-30", None, None, None]]}, "B3"),
        ]
        for fields, diagnostic in cases:
            with self.subTest(fields=list(fields)):
                result = self.run_report({"報告書名": "測定", **fields})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr)
                self.assertFalse(self.output.exists())

    def test_unrepresentable_numbers_fail_before_float_rounding(self):
        # A Python float or json.dumps would lose the distinguishing digits.
        for number in ("1.0000000000000001", "1e-400", "-1e-310", "1e308", "1e400"):
            with self.subTest(number=number):
                result = self.run_json('{"報告書名":"精度試験","実験結果":[[1,"距離",'
                                       + number + ',"m",null,null]]}')
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("2.3 実験結果!C4", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(self.output.exists())

    def test_preserve_decimal_values_integer_ids_and_exact_zero(self):
        result = self.run_json('{"報告書名":"精度試験","実験条件":[[42,"係数",-1.25e-1,null,null]],'
                               '"実験結果":[[42,"距離",0.0000000000000000,"m",null,null]]}')
        self.assertEqual(result.returncode, 0, result.stderr)
        book = load_workbook(self.output)
        self.assertEqual(book["2.2 実験条件"]["A4"].value, "42")
        self.assertEqual(book["2.2 実験条件"]["C4"].value, -0.125)
        self.assertEqual(book["2.3 実験結果"]["C4"].value, 0)

    def test_do_not_overwrite_existing_output(self):
        self.output.write_bytes(b"existing")
        result = self.run_report({"報告書名": "測定"})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
