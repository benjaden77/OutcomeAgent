"""Black-box checks of the local as-of opening report."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "opening.py"
DEMO = ROOT / "examples" / "opening_demo.jsonl"
CUTOFF = "2025-05-06T09:00:01+08:00"


class TestOpening(unittest.TestCase):
    def setUp(self):
        self.rows = [json.loads(line) for line in DEMO.read_text(encoding="utf8").splitlines()]
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.file = Path(holder.name) / "行情.jsonl"

    def run_tool(self, cutoff=CUTOFF, depth=5, fail=False):
        data = "\n".join(json.dumps(row) for row in self.rows)
        self.file.write_text(data, encoding="utf8")
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), str(self.file),
                               "--as-of", cutoff, "--depth", str(depth)],
                              cwd=self.file.parent, capture_output=True, encoding="utf8")
        self.assertEqual(proc.returncode, int(fail), proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(self.file.read_text(encoding="utf8"), data)
        self.assertEqual(list(self.file.parent.iterdir()), [self.file])
        if fail:
            self.assertEqual(proc.stdout, "")
            return proc.stderr
        return proc.stdout

    def test_example_late_and_future(self):
        output = self.run_tool()
        self.assertIn("可见 3 行，排除 2 行", output)
        self.assertIn("实际开盘价 100，成交 4000 股", output)
        self.assertIn("买 6000 股、卖 4000 股，不平衡 +20.00%", output)
        self.assertNotIn("09:00:00.950", output)
        self.assertIn("深度不足", output)

    def test_delayed_opening_does_not_leak(self):
        output = self.run_tool("2025-05-06T09:00:00+08:00")
        self.assertIn("实际开盘未知", output)
        self.assertIn("盘前试撮", output)
        self.assertNotIn("成交 4000 股", output)
        self.assertIn("实际开盘价 100", self.run_tool("2025-05-06T01:00:00.030Z"))

    def test_no_rows_yet(self):
        output = self.run_tool("2025-05-06T08:00:00+08:00")
        self.assertIn("可见 0 行", output)
        self.assertNotIn("100.5", output)
        self.assertNotIn("+20.00%", output)

    def test_latest_overrides_richer_book(self):
        output = self.run_tool("2025-05-06T09:00:01.250+08:00")
        self.assertIn("09:00:00.950", output)
        self.assertNotIn("+20.00%", output)

    def test_zero_volume_no_ratio(self):
        for pair in self.rows[2]["bids"] + self.rows[2]["asks"]:
            pair[1] = 0
        self.assertIn("分母为零", self.run_tool())
        self.assertNotIn("%", self.run_tool())

    def test_crossed_continuous_book(self):
        self.rows[2]["bids"][0][0] = 102
        self.assertIn("连续盘锁价或交叉", self.run_tool())

    def test_us_local_session_and_visible_gap(self):
        self.rows = self.rows[:3]
        for i, row in enumerate(self.rows):
            row.update(market="US", venue="SYN-N", seq=(1, 3, 4)[i],
                       event_at=f"2025-05-06T13:30:0{i}Z",
                       available_at=f"2025-05-06T13:30:0{i}.180Z")
        output = self.run_tool("2025-05-06T09:30:03-04:00", depth=1)
        self.assertIn("有 1 处跳号", output)
        self.assertIn("不平衡 +33.33%", output)

    def test_identity_or_time_errors(self):
        for k, v in [("market", "US"), ("instrument_id", "BBB"), ("venue", "SYN-X"),
                     ("session", "2025-05-07"), ("seq", 40), ("event_at", "2025-05-06T09:00:00"),
                     ("available_at", "2025-05-06T08:59:59+08:00"), ("open_shares", 0)]:
            with self.subTest(k=k, v=v):
                old = self.rows[1][k]
                self.rows[1][k] = v
                self.run_tool(fail=True)
                self.rows[1][k] = old

    def test_invalid_books_or_depth(self):
        for value in ([[100, 2], [101, 1]], [[100, 1], [100, 1]], [[100, -1]], [[5]], [[True, 5]]):
            with self.subTest(value=value):
                self.rows[2]["bids"] = value
                self.run_tool(fail=True)
        self.assertIn("深度", self.run_tool(depth=0, fail=True))

    def test_open_requires_actual_trade(self):
        del self.rows[1]["open_price"]
        self.run_tool(fail=True)


if __name__ == "__main__":
    unittest.main()
