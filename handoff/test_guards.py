"""Isolated invariants. No Codex invocation, project installation or scheduled jobs."""
import argparse
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bridge


def task(phase):
    return dict(id="a", updated=bridge.now(), request="private feedback", paused=False, history=[],
                mode="inspect", limit=1, round=1, phase=phase, evidence={}, ticket_hash=None)


class HandoffGuards(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = self.root / "evidence.txt"
        self.data.write_text("first", encoding="utf-8")

    def apply(self, state, cmd, **kwargs):
        return bridge.transition(state, argparse.Namespace(cmd=cmd, **kwargs), self.root, "reason")

    def test_file_allowlist(self):
        (self.root / "link").symlink_to(self.data)
        for path in ["../evidence.txt", str(self.data), ".git/config", "link", ".env",
                     "auth.json", ".outcome-control/journal.json", ".", "token.pem"]:
            with self.subTest(path=path), self.assertRaises((ValueError, OSError)):
                bridge.evidence(self.root, [path])

    def test_input_length(self):
        with self.assertRaises(ValueError):
            bridge.note("a" * bridge.MAX_TEXT + " ")
        with self.assertRaises(ValueError):
            bridge.note("\n")

    def test_atomic_storage(self):
        p = self.root / "journal.json"
        bridge.save(p, {"rev": 1})
        with patch.object(bridge.os, "replace", side_effect=OSError):
            with self.assertRaises(OSError):
                bridge.save(p, {"rev": 2})
        self.assertEqual(bridge.decode(p), {"rev": 1})
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)

    def test_duplicate_poll(self):
        for phase in bridge.ACTIVE:
            for role in ("developer", "reviewer"):
                state = task(phase)
                self.assertEqual(self.apply(state, "take", role=role)["action"], "WAIT")
                self.assertFalse(state["history"])
                self.assertEqual(state["round"], 1)

    def test_ticket_rotation(self):
        s = task("FINALIZING")
        previous, current = bridge.ticket(s), bridge.ticket(s)
        with self.assertRaises(ValueError):
            bridge.valid_ticket(s, previous)
        bridge.valid_ticket(s, current)
        self.assertNotIn("ticket_hash", bridge.public(s))

    def test_role_order(self):
        s = task("REVIEWING")
        with self.assertRaises(ValueError):
            self.apply(s, "decide", ticket=bridge.ticket(s), verdict="APPROVE")
        self.assertFalse(s["history"])

    def test_evidence_drift_stops_approval(self):
        s = task("FINALIZING")
        s["blind"] = "PASS"
        s["evidence"] = bridge.evidence(self.root, ["evidence.txt"])
        self.data.write_text("second", encoding="utf-8")
        reply = self.apply(s, "decide", ticket=bridge.ticket(s), verdict="APPROVE")
        self.assertEqual(reply["phase"], "STALE")
        self.assertIsNone(s["ticket_hash"])

    def test_blind_fields(self):
        control = self.root / bridge.CONTROL
        control.mkdir()
        (control / "OBJECTIVE.md").write_text("objective", encoding="utf-8")
        s = task("READY_FOR_REVIEW")
        s["history"].append(dict(event="submit", summary="confidential conclusion"))
        s["evidence"] = bridge.evidence(self.root, ["evidence.txt"])
        view = self.apply(s, "take", role="reviewer")
        self.assertEqual(view["goal"], "objective")
        self.assertEqual(view["evidence"], s["evidence"])
        for field in ("summary", "request", "history"):
            self.assertNotIn(field, view)

    def test_no_override_of_adverse_review(self):
        for verdict in ["REVISE", "BLOCKED"]:
            s = task("FINALIZING")
            s["evidence"] = bridge.evidence(self.root, ["evidence.txt"])
            s["blind"] = verdict
            with self.assertRaises(ValueError):
                self.apply(s, "decide", ticket=bridge.ticket(s), verdict="APPROVE")

    def test_return_cannot_reset_cap(self):
        s = task("FINALIZING")
        s["evidence"] = bridge.evidence(self.root, ["evidence.txt"])
        self.assertEqual(self.apply(s, "decide", ticket=bridge.ticket(s),
                                    verdict="REVISE")["phase"], "EXHAUSTED")
        self.assertEqual(s["round"], 1)

    def test_pause_and_terminal(self):
        for phase in bridge.STOP | {"READY"}:
            s = task(phase)
            s["paused"] = phase == "READY"
            self.assertEqual(self.apply(s, "take", role="developer")["action"], "STOP")

    def test_wrong_recovery_and_wrong_ticket(self):
        s = task("DEVELOPING")
        with self.assertRaises(ValueError):
            self.apply(s, "recover", round=1)
        s["paused"] = True
        with self.assertRaises(ValueError):
            self.apply(s, "recover", round=2)
        with self.assertRaises(ValueError):
            self.apply(s, "block", ticket="invalid")

    def test_one_stuck_warning(self):
        s = task("DEVELOPING")
        s["updated"] = "2001-01-01T00:00:00+00:00"
        self.assertIn("warning", self.apply(s, "take", role="reviewer"))
        self.assertNotIn("warning", self.apply(s, "take", role="reviewer"))
        self.assertEqual(s["phase"], "DEVELOPING")

    def test_preexisting_control_directory(self):
        path = self.root / bridge.CONTROL
        path.mkdir()
        with self.assertRaises(ValueError):
            bridge.install(argparse.Namespace(project=self.root, limit=3, goal="x", mode="inspect"))
        self.assertFalse(list(path.iterdir()))


if __name__ == "__main__":
    unittest.main()
