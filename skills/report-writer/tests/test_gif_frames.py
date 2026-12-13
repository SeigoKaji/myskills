"""Exercise GIF sampling through the command used by the GitHub Copilot skill."""

import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).resolve().parents[1] / "github-copilot/experiment-report/scripts/gif_frames.py"


class GifFramesTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.source = Path(workspace.name) / "実験 1.gif"
        self.output = self.source.parent / "frames"

    def make_gif(self, delays):
        images = [Image.new("RGB", (40, 20), (i * 10, 0, 0)) for i in range(len(delays))]
        images[0].save(self.source, save_all=True, append_images=images[1:], duration=delays)

    def extract(self, *options, success=True):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPT, self.source, self.output, *options],
            capture_output=True, encoding="utf-8",
        )
        if not success:
            self.assertNotEqual(result.returncode, 0)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        with (self.output / "frames.csv").open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_sampling_preserves_endpoints_and_counts_skipped_time(self):
        self.make_gif([20, 40, 60, 80, 100, 120, 140])
        original = self.source.read_bytes()
        rows = self.extract("--limit", "3")
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual([row["frame"] for row in rows], ["0", "3", "6"])
        self.assertEqual([row["elapsed_ms"] for row in rows], ["0", "120", "420"])
        self.assertEqual([row["duration_ms"] for row in rows], ["20", "80", "140"])
        with Image.open(self.output / "sheet.png") as sheet:
            sheet.verify()
        for row in rows:
            with Image.open(self.output / row["png"]) as image:
                self.assertEqual(image.size, (40, 20))
                self.assertEqual((row["width"], row["height"]), ("40", "20"))
                self.assertEqual(image.getpixel((0, 0))[0], 10 * int(row["frame"]))

    def test_specific_frames_do_not_invent_missing_timing(self):
        self.make_gif([50, 0, 100, 200])
        rows = self.extract("--frames", "3", "1", "1")
        self.assertEqual([row["frame"] for row in rows], ["1", "3"])
        self.assertEqual([row["elapsed_ms"] for row in rows], ["50", ""])
        self.assertEqual([row["duration_ms"] for row in rows], ["", "200"])
        self.assertFalse((self.output / "frame-0.png").exists())

    def test_default_limit_and_no_overwrite(self):
        self.make_gif([50] * 15)
        rows = self.extract()
        self.assertEqual(len(rows), 12)
        self.assertEqual((rows[0]["frame"], rows[-1]["frame"]), ("0", "14"))
        before = (self.output / "frames.csv").read_bytes()
        self.extract("--frames", "1", success=False)
        self.assertEqual((self.output / "frames.csv").read_bytes(), before)

    def test_invalid_input_and_bad_selection_leave_no_output(self):
        self.source.write_bytes(b"not a GIF")
        self.extract(success=False)
        self.assertFalse(self.output.exists())
        self.make_gif([10, 20])
        for options in (("--frames", "-1"), ("--frames", "2"), ("--limit", "1")):
            self.extract(*options, success=False)
            self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
