"""Nominal, restart/crash, regression, negative, boundary, adversarial tests.

Dimensions matching the SFD acceptance exactly
(``V27-AI-M03-M03-SCOPED-TOOL-SCHEMA-QUA-07e6c770``):

* N1 nominal   -- an unknown schema version is quarantined before any M04
  handoff and exactly one stable, hash-bound quarantine receipt is recorded
  (PRODUCT:F03).
* N2 nominal   -- restart replay of the same quarantine receipt is idempotent:
  byte-identical original receipt, no second handoff, no turn advance, no
  side effect (PRODUCT:F03).
* R  regression -- the ungated "current candidate" hands the unknown schema
  version to M04 and advances the turn, while the patched gate quarantines
  it; the invariant checker flags the naive trace and stays clean for the
  gate (PRODUCT:F03).
* X1 negative  -- a malformed schema version or a missing required field is
  rejected with no M04 commit and no partial receipt (PRODUCT:F03).
* X2 negative  -- duplicate quarantine replay after a crash returns the
  original receipt and leaves the turn state unchanged (PRODUCT:F03).
* B  boundary  -- version grammar, tool/key/turn shapes, epoch values,
  result byte limits, supported-set configuration, crash one-shot semantics.
* A  adversarial -- tampered durable receipts, corrupted snapshots,
  key/payload conflicts, non-round-trippable payloads, NaN, oversized
  results, crash-then-conflict sequences.

All persistence is an in-memory snapshot fixture; no network, no filesystem
write, no subprocess, no clock, no secrets, no production mutation.  Zero
skips by design.  DEV_CANDIDATE_ONLY: fixture tests, not product
qualification.
"""

import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_scoped_tool_schema_quarantine_restart_gate as m  # noqa: E402

KEY = "0123456789abcdef0123456789abcdef"
KEY2 = "fedcba9876543210fedcba9876543210"
KEY3 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa1"
TURN = "b" * 32
TURN2 = "c" * 32
EPOCH = 7
KNOWN_VERSION = m.SUPPORTED_SCHEMA_VERSIONS[0]  # jarvis.tool-result.v1
UNKNOWN_VERSION = "jarvis.tool-result.v2"
_DEFAULT_RESULT = object()


def make_result(
    key=KEY,
    turn=TURN,
    epoch=EPOCH,
    version=UNKNOWN_VERSION,
    tool="m04_consume_result",
    result=_DEFAULT_RESULT,
):
    if result is _DEFAULT_RESULT:
        result = {"alpha": 1, "beta": [1, 2, 3]}
    return {
        "schema_version": version,
        "tool": tool,
        "idempotency_key": key,
        "epoch": epoch,
        "turn_id": turn,
        "result": result,
    }


def make_gate(supported=m.SUPPORTED_SCHEMA_VERSIONS, crash=False):
    store = m.QuarantineStore()
    target = m.M04HandoffTarget()
    turn_state = m.ConversationTurnState()
    gate = m.ScopedToolResultQuarantineGate(
        store,
        target,
        turn_state,
        supported_versions=supported,
        crash_after_quarantine_receipt=crash,
    )
    return gate, store, target, turn_state


def restart(store, target, turn_state, supported=m.SUPPORTED_SCHEMA_VERSIONS, crash=False):
    """Simulate a process restart: rebuild every durable component from snapshots."""
    gate = m.ScopedToolResultQuarantineGate(
        m.QuarantineStore.from_snapshot(store.snapshot()),
        m.M04HandoffTarget.from_snapshot(target.snapshot()),
        m.ConversationTurnState.from_snapshot(turn_state.snapshot()),
        supported_versions=supported,
        crash_after_quarantine_receipt=crash,
    )
    return gate, gate.store, gate.target, gate.turn_state


def submit_pure_rejection(test, raw, expected_key=None, expected_reason=m.REASON_SCHEMA_INVALID):
    """Assert a rejection mutates nothing: no receipt, no commit, no advance."""
    gate, store, target, turn_state = make_gate()
    before = store.snapshot()
    outcome = gate.submit(raw)
    test.assertEqual(outcome["status"], m.STATUS_REJECTED)
    test.assertEqual(outcome["reason"], expected_reason)
    test.assertIsNone(outcome["receipt"])
    test.assertEqual(outcome["idempotency_key"], expected_key)
    test.assertEqual(store.snapshot(), before)  # byte-identical store: no partial receipt
    test.assertEqual(target.commit_count, 0)
    test.assertEqual(target.commits, [])
    test.assertEqual(turn_state.advance_count, 0)
    test.assertEqual(store.quarantine_receipts, {})
    test.assertEqual(store.handoff_receipts, {})
    return outcome


class NominalQuarantineTests(unittest.TestCase):
    """N1: unknown schema version quarantined before any M04 handoff."""

    def test_unknown_schema_version_is_quarantined_before_any_m04_handoff(self):
        gate, store, target, turn_state = make_gate()
        outcome = gate.submit(make_result())
        self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        self.assertFalse(outcome["replay"])
        receipt = outcome["receipt"]
        self.assertEqual(receipt["schema"], m.RECEIPT_SCHEMA)
        self.assertEqual(receipt["kind"], "SCOPED_TOOL_RESULT_QUARANTINE_RECEIPT")
        self.assertEqual(receipt["status"], m.STATUS_QUARANTINED)
        self.assertEqual(receipt["reason"], m.REASON_UNKNOWN_SCHEMA_VERSION)
        self.assertEqual(receipt["idempotency_key"], KEY)
        self.assertEqual(receipt["schema_version"], UNKNOWN_VERSION)
        self.assertIn(KNOWN_VERSION, receipt["supported_schema_versions"])
        self.assertFalse(receipt["turn_advanced"])
        self.assertFalse(receipt["m04_committed"])
        self.assertEqual(receipt["source_refs"], list(m.SOURCE_REFS))
        # Quarantine precedes and precludes any M04 handoff or turn advance.
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(target.commits, [])
        self.assertEqual(turn_state.advance_count, 0)
        self.assertEqual(list(store.quarantine_receipts), [KEY])
        self.assertEqual(store.handoff_receipts, {})
        self.assertEqual(
            [event["event"] for event in store.events], ["quarantine_receipt"]
        )

    def test_quarantine_receipt_is_stable_and_hash_bound(self):
        gate, store, _, _ = make_gate()
        outcome = gate.submit(make_result())
        receipt = outcome["receipt"]
        body = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        self.assertEqual(receipt["receipt_sha256"], m._receipt_digest(body))
        self.assertRegex(receipt["receipt_sha256"], r"[0-9a-f]{64}")
        # A second submission is a replay of the same stable receipt.
        replay = gate.submit(make_result())
        self.assertTrue(replay["replay"])
        self.assertEqual(m.canonical_json(replay["receipt"]), m.canonical_json(receipt))
        self.assertEqual(len(store.quarantine_receipts), 1)
        self.assertEqual(store.replay_count, 1)

    def test_fresh_instances_produce_byte_identical_receipts(self):
        first, _, _, _ = make_gate()
        second, _, _, _ = make_gate()
        first_outcome = first.submit(make_result())
        second_outcome = second.submit(make_result())
        self.assertEqual(
            m.canonical_json(first_outcome["receipt"]),
            m.canonical_json(second_outcome["receipt"]),
        )

    def test_supported_version_is_handed_off_exactly_once(self):
        gate, store, target, turn_state = make_gate()
        outcome = gate.submit(make_result(version=KNOWN_VERSION))
        self.assertEqual(outcome["status"], m.STATUS_HANDED_OFF)
        self.assertFalse(outcome["replay"])
        receipt = outcome["receipt"]
        self.assertEqual(receipt["schema"], m.HANDOFF_RECEIPT_SCHEMA)
        self.assertEqual(receipt["status"], m.STATUS_HANDED_OFF)
        self.assertTrue(receipt["turn_advanced"])
        self.assertTrue(receipt["m04_committed"])
        self.assertTrue(receipt["commit_id"].startswith("hnd-"))
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)
        self.assertEqual(list(store.handoff_receipts), [KEY])
        self.assertEqual(store.quarantine_receipts, {})

    def test_custom_supported_set_controls_admission(self):
        gate, store, target, turn_state = make_gate(supported=(UNKNOWN_VERSION,))
        handed = gate.submit(make_result(key=KEY, turn=TURN, version=UNKNOWN_VERSION))
        quarantined = gate.submit(make_result(key=KEY2, turn=TURN2, version=KNOWN_VERSION))
        self.assertEqual(handed["status"], m.STATUS_HANDED_OFF)
        self.assertEqual(quarantined["status"], m.STATUS_QUARANTINED)
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)
        self.assertEqual(list(store.quarantine_receipts), [KEY2])
        self.assertEqual(list(store.handoff_receipts), [KEY])


class RestartReplayTests(unittest.TestCase):
    """N2/X2: restart replay is idempotent; crash replay returns the original."""

    def test_crash_after_receipt_then_replay_returns_original_receipt(self):
        gate, store, target, turn_state = make_gate(crash=True)
        turn_before = turn_state.snapshot()
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_result())
        # The receipt is already durable, nothing else happened.
        self.assertEqual(len(store.quarantine_receipts), 1)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.snapshot(), turn_before)
        original = copy.deepcopy(store.quarantine_receipts[KEY])

        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        outcome = gate2.submit(make_result())
        self.assertTrue(outcome["replay"])
        self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        self.assertEqual(
            m.canonical_json(outcome["receipt"]), m.canonical_json(original)
        )
        self.assertEqual(len(store2.quarantine_receipts), 1)
        self.assertEqual(store2.replay_count, 1)
        self.assertEqual(target2.commit_count, 0)
        self.assertEqual(turn_state2.snapshot(), turn_before)
        self.assertEqual(
            [event["event"] for event in store2.events],
            ["quarantine_receipt", "quarantine_replay"],
        )

    def test_duplicate_replay_after_crash_leaves_turn_state_unchanged(self):
        gate, store, target, turn_state = make_gate(crash=True)
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_result())
        turn_before = turn_state.snapshot()
        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        first = gate2.submit(make_result())
        second = gate2.submit(make_result())
        third = gate2.submit(make_result())
        for outcome in (first, second, third):
            self.assertTrue(outcome["replay"])
            self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        self.assertEqual(
            len({m.canonical_json(o["receipt"]) for o in (first, second, third)}), 1
        )
        self.assertEqual(len(store2.quarantine_receipts), 1)
        self.assertEqual(store2.replay_count, 3)
        self.assertEqual(target2.commit_count, 0)
        self.assertEqual(target2.commits, [])
        self.assertEqual(turn_state2.snapshot(), turn_before)
        self.assertEqual(turn_state2.advance_count, 0)
        self.assertEqual(
            [event["event"] for event in store2.events],
            ["quarantine_receipt", "quarantine_replay", "quarantine_replay", "quarantine_replay"],
        )
        self.assertEqual(m.quarantine_invariants(store2, target2, turn_state2), [])

    def test_supported_version_restart_replay_has_no_second_handoff_or_advance(self):
        gate, store, target, turn_state = make_gate()
        first = gate.submit(make_result(version=KNOWN_VERSION, key=KEY, turn=TURN))
        self.assertEqual(first["status"], m.STATUS_HANDED_OFF)
        turn_before = turn_state.snapshot()
        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        second = gate2.submit(make_result(version=KNOWN_VERSION, key=KEY, turn=TURN))
        third = gate2.submit(make_result(version=KNOWN_VERSION, key=KEY, turn=TURN))
        self.assertTrue(second["replay"])
        self.assertTrue(third["replay"])
        self.assertEqual(
            m.canonical_json(second["receipt"]), m.canonical_json(first["receipt"])
        )
        self.assertEqual(
            m.canonical_json(third["receipt"]), m.canonical_json(first["receipt"])
        )
        self.assertEqual(target2.commit_count, 1)  # one M04 execution, ever
        self.assertEqual(len(target2.commits), 1)
        self.assertEqual(turn_state2.advance_count, 1)
        self.assertEqual(turn_state2.snapshot(), turn_before)
        self.assertEqual(len(store2.handoff_receipts), 1)
        self.assertEqual(store2.quarantine_receipts, {})
        self.assertEqual(m.quarantine_invariants(store2, target2, turn_state2), [])

    def test_crash_is_one_shot_and_restart_continues_normally(self):
        gate, store, target, turn_state = make_gate(crash=True)
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_result(key=KEY, turn=TURN))
        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        outcome = gate2.submit(make_result(key=KEY2, turn=TURN2))
        self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        self.assertFalse(outcome["replay"])  # fresh quarantine, not a replay
        self.assertEqual(len(store2.quarantine_receipts), 2)
        self.assertEqual(sorted(store2.quarantine_receipts), sorted([KEY, KEY2]))
        self.assertEqual(target2.commit_count, 0)
        self.assertEqual(turn_state2.advance_count, 0)
        self.assertEqual(m.quarantine_invariants(store2, target2, turn_state2), [])

    def test_crash_window_is_quarantine_specific(self):
        # The crash injection must never fire on the supported handoff path.
        gate, store, target, turn_state = make_gate(crash=True)
        outcome = gate.submit(make_result(version=KNOWN_VERSION))
        self.assertEqual(outcome["status"], m.STATUS_HANDED_OFF)
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)
        self.assertEqual(len(store.handoff_receipts), 1)

    def test_snapshot_round_trip_fidelity(self):
        gate, store, target, turn_state = make_gate()
        gate.submit(make_result(key=KEY, turn=TURN))
        gate.submit(make_result(key=KEY2, turn=TURN2, version=KNOWN_VERSION))
        store2 = m.QuarantineStore.from_snapshot(store.snapshot())
        target2 = m.M04HandoffTarget.from_snapshot(target.snapshot())
        turns2 = m.ConversationTurnState.from_snapshot(turn_state.snapshot())
        self.assertEqual(store2.snapshot(), store.snapshot())
        self.assertEqual(target2.snapshot(), target.snapshot())
        self.assertEqual(turns2.snapshot(), turn_state.snapshot())


class RegressionTests(unittest.TestCase):
    """R: the current candidate hands off; the patched gate blocks."""

    def test_current_candidate_hands_off_unknown_version_while_gate_blocks_it(self):
        # Ungated current candidate: straight to M04, turn advanced, no receipt.
        naive_target = m.M04HandoffTarget()
        naive_turns = m.ConversationTurnState()
        naive = m.current_candidate_naive_handoff(
            make_result(), naive_target, naive_turns
        )
        self.assertEqual(naive["status"], m.STATUS_HANDED_OFF)
        self.assertEqual(naive_target.commit_count, 1)
        self.assertEqual(naive_turns.advance_count, 1)

        # Patched gate: same envelope, quarantined before any M04 commit.
        gate, store, target, turn_state = make_gate()
        outcome = gate.submit(make_result())
        self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.advance_count, 0)
        self.assertEqual(len(store.quarantine_receipts), 1)

    def test_invariants_flag_naive_trace_and_stay_clean_for_gate(self):
        naive_target = m.M04HandoffTarget()
        naive_turns = m.ConversationTurnState()
        m.current_candidate_naive_handoff(make_result(), naive_target, naive_turns)
        naive_violations = m.quarantine_invariants(
            m.QuarantineStore(), naive_target, naive_turns
        )
        self.assertIn("turn-advance-without-handoff-receipt", naive_violations)
        self.assertTrue(
            any(v.startswith("commit-without-handoff-receipt:") for v in naive_violations)
        )

        gate, store, target, turn_state = make_gate()
        gate.submit(make_result())
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])

    def test_naive_replay_duplicates_side_effect_and_turn_advance(self):
        naive_target = m.M04HandoffTarget()
        naive_turns = m.ConversationTurnState()
        envelope = make_result()
        m.current_candidate_naive_handoff(envelope, naive_target, naive_turns)
        m.current_candidate_naive_handoff(envelope, naive_target, naive_turns)
        self.assertEqual(naive_target.commit_count, 2)
        self.assertEqual(naive_turns.advance_count, 2)
        violations = m.quarantine_invariants(m.QuarantineStore(), naive_target, naive_turns)
        self.assertTrue(any(v.startswith("duplicate-side-effect:") for v in violations))
        self.assertIn("duplicate-turn-advance", violations)
        self.assertIn("turn-advance-without-handoff-receipt", violations)

    def test_gated_replay_does_not_duplicate_side_effect_or_turn_advance(self):
        gate, store, target, turn_state = make_gate()
        envelope = make_result(version=KNOWN_VERSION)
        gate.submit(envelope)
        gate.submit(envelope)
        gate.submit(envelope)
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])

    def test_gated_trace_after_crash_and_restart_stays_clean(self):
        gate, store, target, turn_state = make_gate(crash=True)
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_result(key=KEY, turn=TURN))
        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        gate2.submit(make_result(key=KEY, turn=TURN))
        self.assertEqual(m.quarantine_invariants(store2, target2, turn_state2), [])


class NegativeRejectionTests(unittest.TestCase):
    """X1: malformed versions and missing fields -> no commit, no receipt."""

    def test_malformed_schema_version_is_rejected_with_no_receipt(self):
        malformed = [
            7,
            None,
            "",
            "v1",
            "1",
            "jarvis.tool-result.V1",
            "JARVIS.tool-result.v1",
            "jarvis.tool-result.v",
            "jarvis.tool-result.v1.extra",
            "tool-result.v1",
            "jarvis.tool-result.vX",
            ["jarvis.tool-result.v1"],
            {"version": "jarvis.tool-result.v1"},
            True,
        ]
        for version in malformed:
            with self.subTest(version=version):
                outcome = submit_pure_rejection(
                    self, make_result(version=version), expected_key=KEY
                )
                self.assertIn("schema_version", outcome["detail"])

    def test_missing_required_field_is_rejected_with_no_m04_commit_and_no_partial_receipt(self):
        for field in m.RESULT_FIELDS:
            with self.subTest(missing=field):
                envelope = make_result()
                del envelope[field]
                expected_key = KEY if field != "idempotency_key" else None
                outcome = submit_pure_rejection(self, envelope, expected_key=expected_key)
                self.assertIn("missing", outcome["detail"])

    def test_extra_field_is_rejected(self):
        envelope = make_result()
        envelope["unexpected"] = True
        outcome = submit_pure_rejection(self, envelope, expected_key=KEY)
        self.assertIn("extra", outcome["detail"])

    def test_non_object_envelope_is_rejected(self):
        for raw in (None, 5, "envelope", [], (), True, 3.14):
            with self.subTest(raw=raw):
                submit_pure_rejection(self, raw, expected_key=None)

    def test_non_object_result_payload_is_rejected(self):
        for payload in ([1, 2], "result", 42, None, True):
            with self.subTest(payload=payload):
                submit_pure_rejection(self, make_result(result=payload), expected_key=KEY)

    def test_non_round_trippable_result_payload_is_rejected(self):
        submit_pure_rejection(self, make_result(result={1: "x"}), expected_key=KEY)
        submit_pure_rejection(
            self, make_result(result={"nested": ({1, 2},)}), expected_key=KEY
        )

    def test_nan_and_infinity_result_payload_is_rejected(self):
        submit_pure_rejection(
            self, make_result(result={"value": float("nan")}), expected_key=KEY
        )
        submit_pure_rejection(
            self, make_result(result={"value": float("inf")}), expected_key=KEY
        )

    def test_bad_identity_shapes_are_rejected(self):
        for key in ("XYZ", KEY.upper(), KEY[:-1], KEY + "0", 12345, None):
            with self.subTest(key=key):
                submit_pure_rejection(self, make_result(key=key), expected_key=None)
        for turn in ("XYZ", TURN.upper(), TURN[:-1], 99, None):
            with self.subTest(turn=turn):
                submit_pure_rejection(self, make_result(turn=turn), expected_key=KEY)

    def test_bad_epoch_and_tool_shapes_are_rejected(self):
        for epoch in (True, False, -1, "7", 7.0, None, [7]):
            with self.subTest(epoch=epoch):
                submit_pure_rejection(self, make_result(epoch=epoch), expected_key=KEY)
        for tool in ("", "M04_tool", "1tool", "bad-tool", "a" * 65, None, 9):
            with self.subTest(tool=tool):
                submit_pure_rejection(self, make_result(tool=tool), expected_key=KEY)


class ConflictTests(unittest.TestCase):
    """Same key bound to a different payload is an explicit conflict."""

    def test_same_key_different_payload_is_explicit_conflict(self):
        gate, store, target, turn_state = make_gate()
        first = gate.submit(make_result(result={"alpha": 1}))
        self.assertEqual(first["status"], m.STATUS_QUARANTINED)
        before = store.snapshot()
        conflict = gate.submit(make_result(result={"alpha": 2}))
        self.assertEqual(conflict["status"], m.STATUS_REJECTED)
        self.assertEqual(conflict["reason"], m.REASON_KEY_CONFLICT)
        self.assertIsNone(conflict["receipt"])
        # The original receipt is preserved; nothing else changed.
        self.assertEqual(store.snapshot(), before)
        self.assertEqual(store.replay_count, 0)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.advance_count, 0)

    def test_conflict_after_crash_preserves_original_receipt(self):
        gate, store, target, turn_state = make_gate(crash=True)
        with self.assertRaises(m.SimulatedCrash):
            gate.submit(make_result(key=KEY, turn=TURN, result={"alpha": 1}))
        gate2, store2, target2, turn_state2 = restart(store, target, turn_state)
        original = copy.deepcopy(store2.quarantine_receipts[KEY])
        conflict = gate2.submit(make_result(key=KEY, turn=TURN, result={"alpha": 2}))
        self.assertEqual(conflict["status"], m.STATUS_REJECTED)
        self.assertEqual(conflict["reason"], m.REASON_KEY_CONFLICT)
        self.assertEqual(len(store2.quarantine_receipts), 1)
        self.assertEqual(
            m.canonical_json(store2.quarantine_receipts[KEY]), m.canonical_json(original)
        )
        # The original payload still replays to the original receipt.
        replay = gate2.submit(make_result(key=KEY, turn=TURN, result={"alpha": 1}))
        self.assertTrue(replay["replay"])
        self.assertEqual(
            m.canonical_json(replay["receipt"]), m.canonical_json(original)
        )
        self.assertEqual(target2.commit_count, 0)
        self.assertEqual(turn_state2.advance_count, 0)

    def test_conflict_on_supported_handoff_path(self):
        gate, store, target, turn_state = make_gate()
        handed = gate.submit(make_result(version=KNOWN_VERSION, result={"alpha": 1}))
        self.assertEqual(handed["status"], m.STATUS_HANDED_OFF)
        before = store.snapshot()
        conflict = gate.submit(make_result(version=KNOWN_VERSION, result={"alpha": 2}))
        self.assertEqual(conflict["status"], m.STATUS_REJECTED)
        self.assertEqual(conflict["reason"], m.REASON_KEY_CONFLICT)
        self.assertEqual(store.snapshot(), before)
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)

    def test_same_payload_under_different_keys_is_independent(self):
        gate, store, target, turn_state = make_gate()
        first = gate.submit(make_result(key=KEY, turn=TURN))
        second = gate.submit(make_result(key=KEY2, turn=TURN2))
        self.assertEqual(first["status"], m.STATUS_QUARANTINED)
        self.assertEqual(second["status"], m.STATUS_QUARANTINED)
        self.assertEqual(len(store.quarantine_receipts), 2)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.advance_count, 0)
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])


class BoundaryTests(unittest.TestCase):
    """Version grammar, shapes, sizes and configuration bounds."""

    def test_well_formed_unknown_versions_are_quarantined(self):
        for version in (
            "jarvis.tool-result.v0",
            "jarvis.tool-result.v10",
            "jarvis.tool-result.v99",
            "jarvis.tool-result.v99999999999999999999",
            "jarvis.tool-result.v01",
        ):
            with self.subTest(version=version):
                gate, store, target, turn_state = make_gate()
                outcome = gate.submit(make_result(version=version))
                self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
                self.assertEqual(outcome["receipt"]["schema_version"], version)
                self.assertEqual(target.commit_count, 0)
                self.assertEqual(turn_state.advance_count, 0)
                self.assertEqual(len(store.quarantine_receipts), 1)

    def test_epoch_boundaries(self):
        gate, store, target, turn_state = make_gate()
        self.assertEqual(gate.submit(make_result(key=KEY, turn=TURN, epoch=0))["status"],
                         m.STATUS_QUARANTINED)
        self.assertEqual(gate.submit(make_result(key=KEY2, turn=TURN2, epoch=2**31))["status"],
                         m.STATUS_QUARANTINED)
        self.assertEqual(store.quarantine_receipts[KEY]["epoch"], 0)
        self.assertEqual(store.quarantine_receipts[KEY2]["epoch"], 2**31)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.advance_count, 0)

    def test_tool_name_boundaries(self):
        gate, store, target, turn_state = make_gate()
        self.assertEqual(gate.submit(make_result(key=KEY, turn=TURN, tool="a"))["status"],
                         m.STATUS_QUARANTINED)
        self.assertEqual(
            gate.submit(make_result(key=KEY2, turn=TURN2, tool="t" * 64))["status"],
            m.STATUS_QUARANTINED,
        )
        self.assertEqual(len(store.quarantine_receipts), 2)
        submit_pure_rejection(self, make_result(key=KEY3, tool="t" * 65), expected_key=KEY3)

    def test_result_size_boundary(self):
        # '{"blob":"' + payload + '"}' -> 11 bytes of JSON overhead.
        overhead = len(m.canonical_json({"blob": ""}))
        exact = m.MAX_RESULT_BYTES - overhead
        gate, store, _, _ = make_gate()
        outcome = gate.submit(make_result(key=KEY, result={"blob": "x" * exact}))
        self.assertEqual(outcome["status"], m.STATUS_QUARANTINED)
        submit_pure_rejection(
            self, make_result(key=KEY2, result={"blob": "x" * (exact + 1)}), expected_key=KEY2
        )

    def test_supported_versions_configuration_boundaries(self):
        for bad in ((), None, ("x", 5), (None,), [7]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    make_gate(supported=bad)

    def test_invariants_on_empty_fixtures_are_clean(self):
        store = m.QuarantineStore()
        target = m.M04HandoffTarget()
        turn_state = m.ConversationTurnState()
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])
        self.assertEqual(store.replay_count, 0)
        self.assertEqual(target.commit_count, 0)
        self.assertEqual(turn_state.advance_count, 0)


class AdversarialTests(unittest.TestCase):
    """Tampered durable state and corrupted snapshots fail closed."""

    def test_tampered_stored_quarantine_receipt_fails_closed(self):
        gate, store, target, turn_state = make_gate()
        gate.submit(make_result())
        original = copy.deepcopy(store.quarantine_receipts[KEY])
        original_body = {k: v for k, v in original.items() if k != "receipt_sha256"}
        for tamper in (
            {"result_sha256": "0" * 64},
            {"tool": "other_tool"},
            {"status": "HANDED_OFF"},
            {"turn_advanced": True},
        ):
            with self.subTest(tamper=tamper):
                store.quarantine_receipts[KEY].update(tamper)
                outcome = gate.submit(make_result())
                self.assertEqual(outcome["status"], m.STATUS_REJECTED)
                self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
                self.assertIsNone(outcome["receipt"])
                self.assertEqual(target.commit_count, 0)
                self.assertEqual(turn_state.advance_count, 0)
                # Restoring the tampered fields restores the exact original
                # body, so its digest binds again and the replay succeeds.
                store.quarantine_receipts[KEY] = copy.deepcopy(original_body)
                store.quarantine_receipts[KEY]["receipt_sha256"] = original["receipt_sha256"]
                outcome = gate.submit(make_result())
                self.assertTrue(outcome["replay"])
                self.assertEqual(
                    m.canonical_json(outcome["receipt"]), m.canonical_json(original)
                )

    def test_invariants_detect_tampered_receipts(self):
        gate, store, target, turn_state = make_gate()
        gate.submit(make_result(key=KEY, turn=TURN))
        gate.submit(make_result(key=KEY2, turn=TURN2, version=KNOWN_VERSION))
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])
        store.quarantine_receipts[KEY]["tool"] = "tampered"
        violations = m.quarantine_invariants(store, target, turn_state)
        self.assertIn("tampered-quarantine-receipt:%s" % KEY, violations)
        store.handoff_receipts[KEY2]["commit_id"] = "hnd-forged"
        violations = m.quarantine_invariants(store, target, turn_state)
        self.assertIn("tampered-handoff-receipt:%s" % KEY2, violations)
        self.assertIn(
            "handoff-receipt-without-commit:hnd-forged", violations
        )

    def test_corrupted_store_snapshots_are_rejected(self):
        base = m.QuarantineStore().snapshot()
        for corrupt in (
            "not-a-mapping",
            {**base, "quarantine_receipts": []},
            {**base, "handoff_receipts": 5},
            {**base, "events": {}},
            {**base, "replay_count": -1},
            {**base, "replay_count": "many"},
        ):
            with self.subTest(corrupt=corrupt):
                with self.assertRaises(m.QuarantineRefusal) as ctx:
                    m.QuarantineStore.from_snapshot(corrupt)
                self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)

    def test_corrupted_target_and_turn_snapshots_are_rejected(self):
        for corrupt in ("x", 5, [], {**m.M04HandoffTarget().snapshot(), "commits": 3},
                        {**m.M04HandoffTarget().snapshot(), "commit_count": -2}):
            with self.subTest(target=corrupt):
                with self.assertRaises(m.QuarantineRefusal) as ctx:
                    m.M04HandoffTarget.from_snapshot(corrupt)
                self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)
        for corrupt in ("x", 5, [], {**m.ConversationTurnState().snapshot(), "turns": []},
                        {**m.ConversationTurnState().snapshot(), "advance_count": -1}):
            with self.subTest(turn=corrupt):
                with self.assertRaises(m.QuarantineRefusal) as ctx:
                    m.ConversationTurnState.from_snapshot(corrupt)
                self.assertEqual(ctx.exception.reason, m.REASON_STORE_INTEGRITY)

    def test_tampered_handoff_receipt_replay_fails_closed(self):
        gate, store, target, turn_state = make_gate()
        gate.submit(make_result(key=KEY, turn=TURN, version=KNOWN_VERSION))
        store.handoff_receipts[KEY]["result_sha256"] = "f" * 64
        outcome = gate.submit(make_result(key=KEY, turn=TURN, version=KNOWN_VERSION))
        self.assertEqual(outcome["status"], m.STATUS_REJECTED)
        self.assertEqual(outcome["reason"], m.REASON_STORE_INTEGRITY)
        self.assertEqual(target.commit_count, 1)  # no second commit on failure

    def test_events_journal_distinguishes_receipt_from_replay(self):
        gate, store, _, _ = make_gate()
        gate.submit(make_result())
        for _ in range(4):
            gate.submit(make_result())
        events = [event["event"] for event in store.events]
        self.assertEqual(events.count("quarantine_receipt"), 1)
        self.assertEqual(events.count("quarantine_replay"), 4)
        self.assertEqual(store.replay_count, 4)

    def test_mixed_trace_invariants_and_stability(self):
        gate, store, target, turn_state = make_gate()
        gate.submit(make_result(key=KEY, turn=TURN))  # quarantined (unknown)
        gate.submit(make_result(key=KEY2, turn=TURN2, version=KNOWN_VERSION))  # handed off
        gate.submit(make_result(key=KEY, turn=TURN))  # quarantine replay
        gate.submit(make_result(key=KEY2, turn=TURN2, version=KNOWN_VERSION))  # handoff replay
        self.assertEqual(len(store.quarantine_receipts), 1)
        self.assertEqual(len(store.handoff_receipts), 1)
        self.assertEqual(target.commit_count, 1)
        self.assertEqual(turn_state.advance_count, 1)
        self.assertEqual(store.replay_count, 2)
        self.assertEqual(m.quarantine_invariants(store, target, turn_state), [])
        # The quarantined and handed-off keys never overlap.
        self.assertFalse(set(store.quarantine_receipts) & set(store.handoff_receipts))


if __name__ == "__main__":
    unittest.main()
