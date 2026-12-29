"""Run the read-only simulation report as a standalone command."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "attribution.py"
EXAMPLE = ROOT / "examples" / "portfolio_demo.json"


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.demo = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        self.source = self.folder / "模拟 复盘.json"

    def invoke(self, expected=0, raw=None):
        data = raw if raw is not None else json.dumps(self.demo, ensure_ascii=False)
        self.source.write_text(data, encoding="utf-8")
        run = subprocess.run([sys.executable, "-I", "-B", str(TOOL), str(self.source)],
                             cwd=str(self.folder), capture_output=True, encoding="utf-8")
        self.assertEqual(run.returncode, expected, run.stderr + run.stdout)
        self.assertEqual(self.source.read_text(encoding="utf-8"), data)
        self.assertEqual(list(self.folder.iterdir()), [self.source])
        if expected == 1:
            self.assertEqual(run.stdout, "")
            self.assertNotIn("Traceback", run.stderr)
            self.assertIn("输入无效", run.stderr)
            return run.stderr
        self.assertEqual(run.stderr, "")
        return run.stdout

    def test_demo(self):
        report = self.invoke()
        for value in ("-1.2000%", "+0.8000%", "-2.0000 个百分点", "-1,400.00",
                      "-1,200.00", "违规但获利", "缺失事前记录", "纪律待核", "落后"):
            self.assertIn(value, report)
        self.assertLess(report.index("D02"), report.index("D01"))

    def test_rounding_difference_never_silently_accepted(self):
        self.demo["portfolio"]["closing"] = 98800.00000001
        report = self.invoke(2)
        self.assertIn("未通过", report)
        self.assertIn("0.00000001", report)

    def test_zero_records(self):
        self.demo["decisions"] = []
        self.demo["portfolio"]["closing"] = 100000
        self.assertIn("没有决策记录", self.invoke())
        self.demo["portfolio"]["closing"] = 99999
        self.assertIn("未通过", self.invoke(2))

    def test_partial_costs_and_earlier_position(self):
        d = self.demo["decisions"][0]
        d.update(decision_at="2024-12-25T12:00:00Z", realized_pnl=0.1,
                 unrealized_change=0.2, extra_costs=0.3)
        self.demo["portfolio"]["closing"] = 99100
        self.demo["benchmark"]["end"] = "2025-03-31T10:00:00Z"
        self.assertIn("| D01 | SYN-A | 0.30 | 0.30 | 0.00 |", self.invoke())

    def test_mismatched_period_or_invalid_balances(self):
        for k, v in [("start", "2025-03-01T04:00:00Z"), ("end", "2025-03-29"),
                     ("currency", "USD"), ("opening", 0), ("closing", -1),
                     ("opening", True), ("basis", "price")]:
            with self.subTest(k=k, v=v):
                self.demo["benchmark"][k] = v
                self.invoke(1)
                self.demo["benchmark"][k] = json.loads(EXAMPLE.read_text(encoding="utf8"))["benchmark"][k]

    def test_cutoffs_and_unsupported_modes(self):
        for k, v in [("as_of", "2025-03-02T00:00:00Z"), ("mode", "production"),
                     ("external_flows", True), ("external_flows", 0)]:
            with self.subTest(k=k, v=v):
                old = self.demo[k]
                self.demo[k] = v
                self.invoke(1)
                self.demo[k] = old

    def test_decision_data(self):
        d = self.demo["decisions"][0]
        for k, v in [("decision_id", "D02"), ("extra_costs", -5), ("realized_pnl", "40"),
                     ("process_violation", 1), ("unrealized_change", float("nan")),
                     ("decision_at", "2025-04-01T00:00:00Z"), ("action", "  ")]:
            with self.subTest(k=k, v=v):
                old = d[k]
                d[k] = v
                self.invoke(1)
                d[k] = old

    def test_backdated_thesis_rejected(self):
        self.demo["decisions"][1]["plan"]["captured_at"] = "2025-03-11T15:00:00Z"
        self.assertIn("晚于决策", self.invoke(1))

    def test_duplicate_keys_and_unknown_fields(self):
        self.assertIn("重复字段", self.invoke(1, '{"a":1,"a":2}'))
        self.demo["not_in_schema"] = 1
        self.invoke(1)

    def test_untrusted_text(self):
        self.demo["decisions"][0]["action"] = "<b>模拟</b> | ![x](x)"
        out = self.invoke()
        self.assertNotIn("<b>", out)
        self.assertNotIn("![x]", out)
        self.assertIn("&#124;", out)


if __name__ == "__main__":
    unittest.main()
