import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v30_owner_probe_admission_snapshot_decision import probe_admission

NOW = 500.0


def snap(stop=False, enabled=True, until=1000.0, epoch=7, turns=0, trials=0):
    return {
        "stop_present": stop,
        "policy": {"enabled": enabled, "until": until, "epoch": epoch},
        "busy_turns": turns,
        "busy_trials": trials,
    }


class TestNominal(unittest.TestCase):
    def test_admitted(self):
        epoch, reason = probe_admission(snap(), NOW)
        self.assertEqual(epoch, 7)
        self.assertEqual(reason, "ADMITTED")

    def test_epoch_one_boundary(self):
        epoch, reason = probe_admission(snap(epoch=1), NOW)
        self.assertEqual(epoch, 1)
        self.assertEqual(reason, "ADMITTED")

    def test_until_strictly_after_now(self):
        epoch, reason = probe_admission(snap(until=NOW + 0.001), NOW)
        self.assertEqual(epoch, 7)
        self.assertEqual(reason, "ADMITTED")


class TestBoundaries(unittest.TestCase):
    def test_until_equals_now_blocks(self):
        _, reason = probe_admission(snap(until=NOW), NOW)
        self.assertEqual(reason, "POLICY_EXPIRED")

    def test_until_before_now_blocks(self):
        _, reason = probe_admission(snap(until=NOW - 1), NOW)
        self.assertEqual(reason, "POLICY_EXPIRED")

    def test_stop_blocks(self):
        _, reason = probe_admission(snap(stop=True), NOW)
        self.assertEqual(reason, "STOP_PRESENT")

    def test_busy_turns_blocks(self):
        _, reason = probe_admission(snap(turns=1), NOW)
        self.assertEqual(reason, "BUSY_TURNS")

    def test_busy_trials_blocks(self):
        _, reason = probe_admission(snap(trials=1), NOW)
        self.assertEqual(reason, "BUSY_TRIALS")

    def test_both_busy_blocks_turns_first(self):
        _, reason = probe_admission(snap(turns=1, trials=1), NOW)
        self.assertEqual(reason, "BUSY_TURNS")


class TestInvalidInputs(unittest.TestCase):
    def test_missing_key(self):
        bad = snap()
        del bad["busy_turns"]
        _, reason = probe_admission(bad, NOW)
        self.assertEqual(reason, "SNAPSHOT_INCOMPLETE")

    def test_epoch_bool_true(self):
        _, reason = probe_admission(snap(epoch=True), NOW)
        self.assertEqual(reason, "EPOCH_TYPE")

    def test_epoch_none(self):
        _, reason = probe_admission(snap(epoch=None), NOW)
        self.assertEqual(reason, "EPOCH_TYPE")

    def test_epoch_zero(self):
        _, reason = probe_admission(snap(epoch=0), NOW)
        self.assertEqual(reason, "EPOCH_INVALID")

    def test_epoch_negative(self):
        _, reason = probe_admission(snap(epoch=-1), NOW)
        self.assertEqual(reason, "EPOCH_INVALID")

    def test_now_nan(self):
        _, reason = probe_admission(snap(), float("nan"))
        self.assertEqual(reason, "NOW_NOT_FINITE")

    def test_now_inf(self):
        _, reason = probe_admission(snap(), float("inf"))
        self.assertEqual(reason, "NOW_NOT_FINITE")

    def test_policy_not_dict(self):
        s = snap()
        s["policy"] = "bad"
        _, reason = probe_admission(s, NOW)
        self.assertEqual(reason, "POLICY_INVALID")

    def test_policy_disabled(self):
        _, reason = probe_admission(snap(enabled=False), NOW)
        self.assertEqual(reason, "POLICY_DISABLED")

    def test_snapshot_not_dict(self):
        _, reason = probe_admission(None, NOW)
        self.assertEqual(reason, "SNAPSHOT_TYPE")

    def test_until_nan(self):
        _, reason = probe_admission(snap(until=float("nan")), NOW)
        self.assertEqual(reason, "POLICY_UNTIL_NOT_FINITE")

    def test_busy_turns_negative(self):
        _, reason = probe_admission(snap(turns=-1), NOW)
        self.assertEqual(reason, "BUSY_TURNS_NEGATIVE")


if __name__ == "__main__":
    unittest.main()
