"""Exercise the installed GitHub skill entry point against the shipped template."""

from datetime import date
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import load_workbook
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
NOTE = "記録装置の交換前の値は取り消し、交換後に再測定した値を採用した。超過の原因はまだ特定できていない。"


DETAIL = {"番号": "E01", "表題": "基準条件", "目的": "基準を満たすか確認した。",
          "方法": None, "結果": "所要時間は10.2秒だった。", "考察": None, "根拠": "run.log 2行目"}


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

    def run_report(self, data, *options):
        return self.run_json(json.dumps(data, ensure_ascii=False), *options)

    def run_json(self, raw, *options):
        self.request.write_text(raw, encoding="utf-8-sig")
        return subprocess.run([sys.executable, "-B", "-X", "utf8", self.script, self.request, self.output, *options],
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

    def test_individual_experiments_keep_shared_sheets_and_appendix(self):
        base = load_workbook(self.template)
        title = "記録装置の交換後に実施した各種試験条件および試験結果の評価"
        result = self.run_report({
            "報告書名": "測定", "実験概要": ["全実験の共通事項", None, None],
            "実験条件": [["E01", "回数", 1, "回", None]],
            "実験結果": [["E01", "時間", 10.2, "秒", None, None]],
            "実験別": [DETAIL, {**DETAIL, "番号": "E02", "表題": title, "方法": NOTE, "結果": None}],
            "付録": ["参照資料の一覧", None, None],
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("E02 の結果", result.stdout)
        book = load_workbook(self.output)
        self.assertEqual(book.sheetnames, base.sheetnames[:-1] + ["3.1 実験別", "3.2 実験別", "付録"])
        self.assertEqual(book["2.1 実験概要"]["D5"].value, "全実験の共通事項")
        self.assertEqual(book["2.2 実験条件"]["A4"].value, "E01")
        self.assertEqual(book["2.3 実験結果"]["C4"].value, 10.2)
        self.assertEqual(book["付録"]["D5"].value, "参照資料の一覧")
        one, two = book["3.1 実験別"], book["3.2 実験別"]
        self.assertEqual(one["D5"].value, DETAIL["目的"])
        self.assertEqual(one["D10"].value, DETAIL["結果"])
        self.assertEqual(one["D15"].value, DETAIL["根拠"])
        self.assertEqual(one["C7"].value, "3.1.2　方法")
        self.assertIsNone(one["D8"].value)
        self.assertIsNone(two["D12"].value)
        self.assertIn(title, two["B2"].value + two["B3"].value)
        self.assertEqual("".join(row[0].value or "" for row in two["D8:D9"]), NOTE)
        self.assertEqual(two["C11"].value, "3.2.3　結果")
        self.assertIsNone(two["C14"].value)
        self.assertFalse(two["D8"].alignment.wrap_text)
        self.assertEqual(two["C11"]._style, book["2.1 実験概要"]["C4"]._style)
        self.assertFalse(two.sheet_view.showGridLines)
        self.assertIn("$A$1:$AL$33", two.print_area)
        self.assertEqual(two.page_setup.fitToHeight, 1)

    def test_five_full_sections_fit_on_one_print_page(self):
        body = "試験結果" * 40
        item = {**DETAIL, **dict.fromkeys(("目的", "方法", "結果", "考察", "根拠"), body)}
        result = self.run_report({"報告書名": "実験", "実験別": [item]})
        self.assertEqual(result.returncode, 0, result.stderr)
        ws = load_workbook(self.output)["3.1 実験別"]
        for start in (5, 11, 17, 23, 29):
            self.assertEqual("".join(row[0].value for row in ws[f"D{start}:D{start + 4}"]), body)
        self.assertEqual(ws.max_row, 33)

    def install_figures(self):
        shutil.copyfile(ROOT / "github-copilot/experiment-report/scripts/figures.py",
                        self.script.with_name("figures.py"))

    def test_figure_is_relative_to_json_and_follows_its_experiment(self):
        self.install_figures()
        self.request = self.folder / "input/report.json"
        directory = self.request.parent / "figures"
        directory.mkdir(parents=True)
        Image.new("RGB", (40, 25), "white").save(directory / "frame.png")
        figure = {"画像": "../figures/frame.png", "説明": "E01の記録を確認した。"}
        report = {"報告書名": "測定", "実験別": [
            {**DETAIL, "図": [figure]}, {**DETAIL, "番号": "E02"}
        ]}
        rejected = self.run_report(report)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("E01", rejected.stderr)
        self.assertFalse(self.output.exists())
        figure["画像"] = "figures/frame.png"
        result = self.run_report(report)
        self.assertEqual(result.returncode, 0, result.stderr)
        book = load_workbook(self.output)
        self.assertEqual(book.sheetnames[-4:], ["3.1 実験別", "3.1 図 1", "3.2 実験別", "付録"])
        self.assertEqual(len(book["3.1 図 1"]._images), 1)
        self.assertEqual(book["3.1 図 1"]["D5"].value, figure["説明"])

    def test_animated_assets_still_open_after_moving_bundle(self):
        self.install_figures()
        self.request = self.folder / "work/report.json"
        media = self.request.parent / "media"
        media.mkdir(parents=True)
        original = media / "run.gif"
        Image.new("RGB", (50, 30), "green").save(
            original, save_all=True, append_images=[Image.new("RGB", (50, 30), "red")])
        before = original.read_bytes()
        Image.new("RGB", (50, 30), "yellow").save(media / "unused.gif")
        first = {"GIF": "media/run.gif", "フレーム": 0, "説明": "試験開始"}
        second = {**first, "フレーム": 1, "説明": "試験終了"}
        report = {"報告書名": "動作確認", "実験別": [
            {**DETAIL, "図": [first]}, {**DETAIL, "番号": "E02", "図": [second]}
        ]}
        rejected = self.run_report(report)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("--bundle", rejected.stderr)
        self.assertFalse(self.output.exists())
        self.output = self.folder / "成果物/実験.xlsx"
        second["フレーム"] = 999
        rejected = self.run_report(report, "--bundle")
        self.assertNotEqual(rejected.returncode, 0)
        self.assertFalse(self.output.parent.exists())
        second["フレーム"] = 1
        result = self.run_report(report, "--bundle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(original.read_bytes(), before)
        moved = self.folder / "移動先"
        self.output.parent.rename(moved)
        target = "assets/clip-001.gif"
        self.assertCountEqual([p.relative_to(moved).as_posix() for p in moved.rglob("*") if p.is_file()],
                              ["実験.xlsx", target])
        path = moved / "実験.xlsx"
        book = load_workbook(path)
        self.assertEqual(book.sheetnames[-1], "付録")
        for name in ("3.1 図 1", "3.2 図 1"):
            self.assertEqual(len(book[name]._images), 1)
            link = book[name]["C4"].hyperlink.target
            self.assertEqual(link, target)
            self.assertEqual((moved / link).read_bytes(), before)
        with ZipFile(path) as archive:
            links = [rel.get("Target") for part in archive.namelist()
                     if part.startswith("xl/drawings/_rels/") and part.endswith(".rels")
                     for rel in ElementTree.fromstring(archive.read(part))
                     if rel.get("Type").endswith("/hyperlink")]
            self.assertEqual(links, [target, target])

    def test_bundle_requires_new_folder_and_omits_unused_assets(self):
        data = {"報告書名": "本文のみ"}
        self.output = self.folder / "未作成/報告書/本文.xlsx"
        self.assertNotEqual(self.run_report(data, "--bundle").returncode, 0)
        self.assertFalse((self.folder / "未作成").exists())
        self.output = self.folder / "既存/本文.xlsx"
        self.output.parent.mkdir()
        self.assertNotEqual(self.run_report(data, "--bundle").returncode, 0)
        self.assertFalse(self.output.exists())
        self.output = self.folder / "新規/本文.xlsx"
        result = self.run_report(data, "--bundle")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])
        self.assertEqual(load_workbook(self.output)["表紙"]["M9"].value, "本文のみ")

    def test_reject_wrong_experiment_keys_duplicates_and_overflow(self):
        cases = [
            ([DETAIL, DETAIL], "重複"),
            ([{**DETAIL, "説明": "追加"}], "説明"),
            ([{k: v for k, v in DETAIL.items() if k != "結果"}], "結果"),
            ([{**DETAIL, "表題": ""}], "表題"),
            ([{**DETAIL, "根拠": "長文" * 200}], "根拠"),
        ]
        for items, diagnostic in cases:
            with self.subTest(diagnostic=diagnostic):
                result = self.run_report({"報告書名": "測定", "実験別": items})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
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
