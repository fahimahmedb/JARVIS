import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest  # noqa: E402

from v27_m03_m05_turn_schema_boundary_cockpit_binding import (  # noqa: E402
    BindingPreservingGate,
)
from v27_m03_conversation_turn_crash_idempotent_rollback import (  # noqa: E402
    TurnRefusal,
    SimulatedCrash,
)

try:
    from v27_m03_conversation_turn_crash_idempotent_rollback import (  # noqa: E402
        SCHEMA as _SCHEMA,
    )
except ImportError:  # pragma: no cover
    _SCHEMA = "jarvis.m03.conversation-turn-crash-idempotent-rollback.v1"


def _valid_turn(conv="a" * 32, turn="b" * 32):
    return {
        "schema": _SCHEMA,
        "conversation_id": conv,
        "idempotency_key": turn,
        "epoch": 0,
        "request": {"text": "hi"},
    }


class TestBindingPreservation(unittest.TestCase):
    def setUp(self):
        self.gate = BindingPreservingGate()

    def test_valid_turn_creates_binding(self):
        r = self.gate.process_turn(_valid_turn())
        self.assertEqual(r["status"], "BOUND")
        self.assertEqual(len(self.gate.bindings), 1)
        self.assertIn("confirmation", r["binding"])
        conf = r["binding"]["confirmation"]
        self.assertEqual(conf["turn"], "b" * 32)
        self.assertEqual(conf["conversation"], "a" * 32)

    def test_missing_field_rejected_zero_bindings(self):
        bad = {
            "schema": _SCHEMA,
            "conversation_id": "a" * 32,
            "idempotency_key": "b" * 32,
            "epoch": 0,
        }  # no 'request'
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)
        self.assertEqual(self.gate.rejection_count, 1)

    def test_extra_field_rejected(self):
        bad = _valid_turn()
        bad["junk"] = 1
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)

    def test_wrong_schema_rejected(self):
        bad = _valid_turn()
        bad["schema"] = "turn.v1"
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)

    def test_bool_epoch_rejected(self):
        bad = _valid_turn()
        bad["epoch"] = True
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)

    def test_pre_existing_binding_preserved_after_invalid_turn(self):
        valid = _valid_turn(conv="1" * 32, turn="2" * 32)
        self.gate.process_turn(valid)
        self.assertEqual(len(self.gate.bindings), 1)
        bad = {
            "schema": _SCHEMA,
            "conversation_id": "3" * 32,
            "idempotency_key": "4" * 32,
            "epoch": -1,
            "request": {},
        }
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 1)
        self.assertIn(f"{'1' * 32}:{'2' * 32}", self.gate.bindings)

    def test_replay_valid_turn_idempotent(self):
        t = _valid_turn()
        r1 = self.gate.process_turn(t)
        r2 = self.gate.process_turn(t)
        self.assertEqual(r1["status"], "BOUND")
        self.assertEqual(r2["status"], "ALREADY_BOUND")
        self.assertEqual(len(self.gate.bindings), 1)

    def test_replay_invalid_turn_idempotent_no_binding(self):
        bad = _valid_turn()
        bad["schema"] = "x"
        for _ in range(3):
            with self.assertRaises(TurnRefusal):
                self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)
        self.assertEqual(self.gate.rejection_count, 3)

    def test_non_dict_rejected(self):
        for val in [None, 42, [], "str"]:
            with self.assertRaises(TurnRefusal):
                self.gate.process_turn(val)
        self.assertEqual(len(self.gate.bindings), 0)

    def test_invalid_hex_id_rejected(self):
        bad = _valid_turn(conv="ZZZ")
        with self.assertRaises(TurnRefusal):
            self.gate.process_turn(bad)
        self.assertEqual(len(self.gate.bindings), 0)

    def test_crash_rolls_back_and_blocks_partial_binding(self):
        self.gate._state.crash_after_effect = True
        with self.assertRaises(SimulatedCrash):
            self.gate.process_turn(_valid_turn())
        self.assertEqual(len(self.gate.bindings), 0)
        self.gate._state.crash_after_effect = False
        r = self.gate.process_turn(_valid_turn())
        self.assertEqual(r["status"], "BOUND")
        self.assertEqual(len(self.gate.bindings), 1)


if __name__ == "__main__":
    unittest.main()
