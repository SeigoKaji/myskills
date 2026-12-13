"""Exercise the staged workflow from an isolated repository root."""

from decimal import Decimal
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(".github/skills/experiment-report/scripts/stage_report.py")


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")


class StageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        (self.repo / SCRIPT.parent).mkdir(parents=True)
        shutil.copyfile(ROOT / "github-copilot/experiment-report/scripts/stage_report.py",
                        self.repo / SCRIPT)
        shutil.copyfile(ROOT / "github-copilot/experiment-report/scripts/figures.py",
                        self.repo / SCRIPT.with_name("figures.py"))
        shutil.copyfile(ROOT / "evaluation-report-workbook/scripts/layout.py",
                        self.repo / SCRIPT.with_name("layout.py"))
        self.work = self.repo / ".report-work"
        (self.work / "records").mkdir(parents=True)
        self.plan = self.work / "plan.json"
        self.output = self.work / "v1"
        (self.repo / "共通.py").write_text("raise RuntimeError('do not execute')", encoding="utf-8")
        self.entries = []
        for number in ("E02", "E01"):
            source = f"{number} 試験.csv"
            (self.repo / source).write_text("時刻,距離\n0,0.04", encoding="utf-8")
            self.entries.append({"番号": number, "資料": ["共通.py", source],
                                 "記録": f"records/{number}.json"})
        self.data = {"共通": "common.json", "実験": self.entries}
        write(self.plan, self.data)

    def run_stage(self, action, success=True):
        args = [sys.executable, "-B", "-X", "utf8", SCRIPT, action, ".report-work/plan.json"]
        if action == "assemble":
            args.append(".report-work/v1")
        result = subprocess.run(args, cwd=self.repo, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout if success else result.stderr

    def status(self):
        return [line.split("\t") for line in self.run_stage("status").splitlines()]

    def prepare(self):
        records = []
        for number, state, stamp, path in self.status():
            self.assertEqual(state, "未分析")
            self.assertEqual(len(stamp), 64)
            record = {
                "番号": number, "表題": "初期条件", "資料指紋": stamp,
                "目的": "初期値を比較する。", "方法": "ログを照合した。", "結果": "初期値は0だった。",
                "考察": None, "根拠": f"{number} 試験.csv 2行目",
                "実験条件": [[number, "seed", 1, None, None]],
                "実験結果": [[number, "初期値", 0, "m", None, None]],
            }
            write(self.work / path, record)
            records.append(record)
        write(self.work / "common.json", {"報告書名": "比較", "要約": [None, "2試行", None]})
        return records

    def test_reuse_changed_and_shared_sources(self):
        records = self.prepare()
        self.entries[1]["資料"].reverse()
        write(self.plan, self.data)
        self.assertEqual([r[1] for r in self.status()], ["再利用", "再利用"])
        (self.repo / "E01 試験.csv").write_bytes(b"revised")
        result = self.status()
        self.assertEqual([r[1] for r in result], ["再利用", "変更"])
        self.assertIn("E01", self.run_stage("assemble", success=False))
        self.assertFalse(self.output.exists())
        records[1]["資料指紋"] = result[1][2]
        write(self.work / result[1][3], records[1])
        self.assertEqual([r[1] for r in self.status()], ["再利用", "再利用"])
        (self.repo / "共通.py").write_bytes(b"changed")
        self.assertEqual([r[1] for r in self.status()], ["変更", "変更"])

    def test_assemble_keeps_order_precision_evidence_and_png(self):
        record, _ = self.prepare()
        image = self.work / "画像.png"
        Image.new("RGB", (3, 2), "red").save(image)
        record["図"] = [{"数式": "r_t=-2e_t", "説明": "共通.py の定義"},
                        {"画像": image.name, "説明": "a.gif の12コマ目"}]
        record["実験結果"].extend([["E02", "測定値", "exact", "秒", None, None],
                                   ["E02", "微小値", "tiny", "m", None, None]])
        raw = json.dumps(record, ensure_ascii=False).replace('"exact"', '1.0000000000000001')
        (self.work / "records/E02.json").write_text(raw.replace('"tiny"', '1e-400'), encoding="utf-8")
        originals = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        self.run_stage("assemble")
        report = json.loads((self.output / "report.json").read_text(encoding="utf-8"), parse_float=Decimal)
        self.assertEqual(report["要約"], [None, "2試行", None])
        self.assertEqual([r[0] for r in report["実験条件"]], ["E02", "E01"])
        self.assertEqual([r[2] for r in report["実験結果"]],
                         [0, Decimal("1.0000000000000001"), Decimal("1e-400"), 0])
        self.assertEqual([e["番号"] for e in report["実験別"]], ["E02", "E01"])
        self.assertNotIn("資料指紋", report["実験別"][0])
        figure = report["実験別"][0]["図"][1]["画像"]
        self.assertEqual(figure, "figures/0001-02.png")
        self.assertEqual((self.output / figure).read_bytes(), image.read_bytes())
        log = (self.output / "analysis/0001.md").read_text(encoding="utf-8")
        for item in ("初期条件", "E02 試験.csv", record["資料指紋"], "r_t=-2e_t", "a.gif", figure):
            self.assertIn(item, log)
        self.assertIn("```math\nr_t=-2e_t\n```", log)
        self.assertIn("実験結果（3件）", log)
        self.assertIn("../report.json", log)
        self.assertNotIn("1.0000000000000001", log)
        self.assertTrue((self.output / "analysis/0002.md").is_file())
        self.assertIn("未使用", self.run_stage("assemble", success=False))
        self.assertTrue(all(p.read_bytes() == original for p, original in originals.items()))

    def test_reject_missing_duplicate_and_crossed_records(self):
        self.assertIn("未分析", self.run_stage("assemble", success=False))
        records = self.prepare()
        for key in ("番号", "記録", "資料"):
            with self.subTest(key=key):
                old = self.entries[1][key]
                self.entries[1][key] = old * 2 if key == "資料" else self.entries[0][key]
                write(self.plan, self.data)
                self.assertIn("重複", self.run_stage("assemble", success=False))
                self.entries[1][key] = old
        write(self.plan, self.data)
        records[0]["実験条件"][0][0] = "E01"
        write(self.work / self.entries[0]["記録"], records[0])
        self.assertIn("実験条件", self.run_stage("assemble", success=False))
        self.assertFalse(self.output.exists())

    def test_reject_linked_png_before_copy(self):
        record, _ = self.prepare()
        original = self.work / "frame.png"
        Image.new("RGB", (3, 2), "blue").save(original)
        linked = self.work / "linked.png"
        linked.hardlink_to(original)
        record["図"] = [{"画像": linked.name, "説明": "確認"}]
        write(self.work / self.entries[0]["記録"], record)
        error = self.run_stage("assemble", success=False)
        self.assertIn("E02", error)
        self.assertIn("linked.png", error)
        self.assertFalse(self.output.exists())

    def test_reject_outside_and_invalid_png_without_partial_output(self):
        _, record = self.prepare()
        (self.work / "bad.png").write_bytes(b"not a PNG")
        for name in ("../outside.png", "bad.png", "missing.png"):
            with self.subTest(image=name):
                record["図"] = [{"画像": name, "説明": "確認"}]
                write(self.work / self.entries[1]["記録"], record)
                self.assertIn(name, self.run_stage("assemble", success=False))
                self.assertFalse(self.output.exists())
        self.entries[0]["資料"] = ["../outside.csv"]
        write(self.plan, self.data)
        self.assertIn("相対パス", self.run_stage("status", success=False))
        self.entries[0]["資料"] = ["missing.csv"]
        write(self.plan, self.data)
        self.assertIn("missing.csv", self.run_stage("status", success=False))


if __name__ == "__main__":
    unittest.main()
