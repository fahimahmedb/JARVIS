"""Tests for the M03 -> M04 scoped tool schema boundary and idempotency collision gate.

Nominal: duplicate idempotency key after restart replays the original receipt
without re-executing the M04 effect; the exact schema boundary rejects missing
or extra fields before M04 acceptance with a deterministic negative receipt.
Regression: the ungated current candidate re-executes and overwrites on a
duplicate key while the gated path preserves the original receipt.
Negative: a colliding key with a different payload is rejected and quarantined
without ever overwriting the prior receipt, and a crash between M03 dispatch
and M04 commit leaves no partial acceptance and resumes from the last durable
checkpoint.
"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import copy
import json
import unittest

from v27_m03_m04_scoped_tool_schema_idempotency_gate import (
    CRASH_POINTS,
    GATE_VERSION,
    SCOPE,
    TOOL_CALL_FIELDS,
    EffectFailed,
    GateRefusal,
    GateStore,
    MalformedArguments,
    M04Target,
    PayloadCollision,
    SchemaRejected,
    ScopedToolIdempotencyGate,
    SimulatedCrash,
    UngatedDispatcher,
    call_sha256,
    canonical_json,
    dispatch_invariants,
    sha256_hex,
    trace_from_store,
    trace_from_ungated,
    validate_tool_call,
)

KEY = "0" * 32
KEY_B = "1" * 32
CONTROL_RESULT = {
    "operations": 1,
    "keys": ["note"],
    "state_sha256": sha256_hex(canonical_json({"note": "v1"})),
}


def build_call(key=KEY, value="v1", epoch=1, tool="set_note", effects=None):
    """A schema-valid scoped tool call (chat.py-shaped idempotency key)."""
    if effects is None:
        effects = [{"op": "set", "key": "note", "value": value}]
    return {
        "scope": SCOPE,
        "tool": tool,
        "arguments": {"effects": effects},
        "idempotency_key": key,
        "epoch": epoch,
    }


def make_gate(**kwargs):
    return ScopedToolIdempotencyGate(GateStore(), M04Target(), **kwargs)


def restart_gate(gate, **kwargs):
    """Simulate a process restart from the durable snapshots only."""
    store = GateStore.from_snapshot(gate.store.snapshot())
    target = M04Target.from_snapshot(gate.target.snapshot())
    return ScopedToolIdempotencyGate(store, target, **kwargs)


def invalid_payloads():
    """Every way a caller can present a call that must not reach M04."""
    payloads = {"non_dict": ["not", "a", "dict"]}
    base = build_call()
    for field in TOOL_CALL_FIELDS:
        payloads["missing_" + field] = {k: v for k, v in base.items() if k != field}
    extra = build_call()
    extra["debug"] = True
    payloads["extra_field"] = extra
    wrong_scope = build_call()
    wrong_scope["scope"] = "M03->M05"
    payloads["wrong_scope"] = wrong_scope
    payloads["tool_upper"] = build_call(tool="Set_note")
    payloads["tool_empty"] = build_call(tool="")
    payloads["tool_long"] = build_call(tool="a" * 65)
    payloads["tool_non_str"] = build_call()
    payloads["tool_non_str"]["tool"] = 42
    payloads["key_upper"] = build_call(key="A" * 32)
    payloads["key_short"] = build_call(key="0" * 31)
    payloads["key_non_str"] = build_call()
    payloads["key_non_str"]["idempotency_key"] = 7
    payloads["epoch_bool"] = build_call(epoch=True)
    payloads["epoch_negative"] = build_call(epoch=-1)
    payloads["epoch_float"] = build_call(epoch=1.0)
    payloads["epoch_str"] = build_call(epoch="1")
    payloads["arguments_not_object"] = build_call()
    payloads["arguments_not_object"]["arguments"] = []
    payloads["missing_effects"] = build_call()
    payloads["missing_effects"]["arguments"] = {}
    extra_argument = build_call()
    extra_argument["arguments"] = {"effects": extra_argument["arguments"]["effects"],
                                   "dry_run": True}
    payloads["extra_argument_field"] = extra_argument
    payloads["effects_not_list"] = build_call()
    payloads["effects_not_list"]["arguments"] = {"effects": "set"}
    payloads["effects_empty"] = build_call(effects=[])
    payloads["effects_too_many"] = build_call(
        effects=[{"op": "set", "key": "k%02d" % i, "value": i} for i in range(17)]
    )
    payloads["effect_not_object"] = build_call(effects=[1])
    payloads["effect_missing_value"] = build_call(effects=[{"op": "set", "key": "n"}])
    payloads["effect_extra_field"] = build_call(
        effects=[{"op": "set", "key": "n", "value": 1, "ttl": 5}]
    )
    payloads["effect_bad_op"] = build_call(effects=[{"op": "append", "key": "n", "value": 1}])
    payloads["effect_empty_key"] = build_call(effects=[{"op": "set", "key": "", "value": 1}])
    payloads["effect_long_key"] = build_call(
        effects=[{"op": "set", "key": "k" * 129, "value": 1}]
    )
    payloads["value_not_round_trip"] = build_call(
        effects=[{"op": "set", "key": "n", "value": {1: "a"}}]
    )
    payloads["value_not_serializable"] = build_call(
        effects=[{"op": "set", "key": "n", "value": float("nan")}]
    )
    payloads["dict_with_int_key"] = build_call()
    payloads["dict_with_int_key"][5] = "surprise"
    return payloads


class TestSchemaBoundary(unittest.TestCase):
    """Acceptance A2: missing/extra fields rejected before M04 acceptance."""

    def test_valid_call_passes_boundary(self):
        call = build_call()
        self.assertIs(validate_tool_call(call), call)
        self.assertEqual(validate_tool_call(build_call(effects=[
            {"op": "set", "key": "k%02d" % i, "value": i} for i in range(16)
        ]))["arguments"]["effects"][15]["key"], "k15")

    def test_every_invalid_payload_is_refused_at_the_boundary(self):
        for label, payload in sorted(invalid_payloads().items()):
            with self.subTest(payload=label):
                with self.assertRaises(GateRefusal):
                    validate_tool_call(payload)

    def test_invalid_payload_never_reaches_m04_and_records_one_negative_receipt(self):
        for label, payload in sorted(invalid_payloads().items()):
            with self.subTest(payload=label):
                gate = make_gate()
                with self.assertRaises(GateRefusal) as ctx:
                    gate.dispatch(payload)
                self.assertIsInstance(ctx.exception, (SchemaRejected, MalformedArguments))
                self.assertIsNotNone(ctx.exception.receipt)
                self.assertEqual(gate.target.apply_count, 0)
                self.assertEqual(gate.store.receipts, {})
                self.assertEqual(gate.store.effects, {})
                self.assertEqual(gate.store.checkpoints, {})
                self.assertEqual(len(gate.store.negative_receipts), 1)
                negative = gate.store.negative_receipts[0]
                self.assertIs(negative, ctx.exception.receipt)
                self.assertIn(negative["code"], ("SCHEMA_INVALID", "ARGUMENTS_MALFORMED"))
                self.assertEqual(negative["status"], "rejected")
                self.assertEqual(negative["schema"], GATE_VERSION)
                self.assertEqual(negative["scope"], SCOPE)

    def test_missing_field_message_names_exactly_the_missing_field(self):
        for field in TOOL_CALL_FIELDS:
            with self.subTest(field=field):
                gate = make_gate()
                payload = {k: v for k, v in build_call().items() if k != field}
                with self.assertRaises(SchemaRejected) as ctx:
                    gate.dispatch(payload)
                self.assertIn("missing=[" + repr(field) + "]", str(ctx.exception))
                self.assertIn("extra=[]", str(ctx.exception))

    def test_extra_field_message_names_exactly_the_extra_field(self):
        gate = make_gate()
        payload = build_call()
        payload["debug"] = True
        with self.assertRaises(SchemaRejected) as ctx:
            gate.dispatch(payload)
        self.assertIn("missing=[]", str(ctx.exception))
        self.assertIn("extra=['debug']", str(ctx.exception))

    def test_negative_receipt_is_deterministic_across_gates(self):
        payload = build_call()
        payload["debug"] = True
        receipts = []
        for _ in range(3):
            gate = make_gate()
            with self.assertRaises(SchemaRejected) as ctx:
                gate.dispatch(payload)
            receipts.append(gate.store.negative_receipts[0])
            self.assertEqual(ctx.exception.receipt, gate.store.negative_receipts[0])
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(receipts[1], receipts[2])
        digest = receipts[0]["receipt_sha256"]
        body = dict(receipts[0])
        del body["receipt_sha256"]
        self.assertEqual(sha256_hex(canonical_json(body)), digest)

    def test_identical_refusal_is_recorded_only_once(self):
        gate = make_gate()
        payload = build_call()
        payload["debug"] = True
        with self.assertRaises(SchemaRejected) as first:
            gate.dispatch(payload)
        with self.assertRaises(SchemaRejected) as second:
            gate.dispatch(payload)
        self.assertEqual(len(gate.store.negative_receipts), 1)
        self.assertIs(first.exception.receipt, second.exception.receipt)

    def test_schema_refusal_never_disturbs_a_prior_ledger(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        target_state = copy.deepcopy(gate.target.state)
        invalid = build_call(key=KEY_B)
        invalid["debug"] = True
        with self.assertRaises(SchemaRejected):
            gate.dispatch(invalid)
        self.assertEqual(gate.store.receipts, {KEY: receipt})
        self.assertEqual(gate.store.effects[KEY]["call_sha256"], call_sha256(build_call()))
        self.assertEqual(gate.target.state, target_state)
        self.assertEqual(gate.target.apply_count, 1)
        self.assertEqual(len(gate.store.negative_receipts), 1)
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_shape_boundaries_of_key_tool_scope_and_epoch(self):
        # a chat.py-shaped key of the right shape and length passes...
        self.assertIsNotNone(validate_tool_call(build_call(epoch=0))["idempotency_key"])
        # ...a longer or differently shaped one does not.
        too_long = build_call()
        too_long["idempotency_key"] = "0" * 33
        with self.assertRaises(SchemaRejected):
            validate_tool_call(too_long)
        bool_epoch = build_call()
        bool_epoch["epoch"] = True
        with self.assertRaises(SchemaRejected):
            validate_tool_call(bool_epoch)

    def test_effect_count_boundary(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call(effects=[
            {"op": "set", "key": "k%02d" % i, "value": i} for i in range(16)
        ]))
        self.assertEqual(receipt["result"]["operations"], 16)
        self.assertEqual(len(gate.target.state), 16)
        for count in (0, 17):
            with self.subTest(count=count):
                payload = build_call(effects=[
                    {"op": "set", "key": "k%02d" % i, "value": i} for i in range(count)
                ])
                with self.assertRaises(MalformedArguments):
                    validate_tool_call(payload)
                fresh = make_gate()
                with self.assertRaises(MalformedArguments):
                    fresh.dispatch(payload)
                self.assertEqual(fresh.target.apply_count, 0)
                self.assertEqual(len(fresh.store.negative_receipts), 1)

    def test_canonical_fingerprint_ignores_key_order(self):
        call = build_call()
        reordered = dict(reversed(list(call.items())))
        self.assertEqual(call_sha256(call), call_sha256(reordered))


class TestDuplicateReplayAfterRestart(unittest.TestCase):
    """Acceptance A1: duplicate key after restart returns the original receipt."""

    def test_first_dispatch_commits_once(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["idempotency_key"], KEY)
        self.assertEqual(receipt["epoch"], 1)
        self.assertEqual(receipt["result"], CONTROL_RESULT)
        self.assertEqual(gate.target.apply_count, 1)
        self.assertEqual(len(gate.target.effect_log), 1)
        self.assertEqual(gate.target.state, {"note": "v1"})
        self.assertEqual(gate.store.checkpoints[KEY]["phase"], "committed")
        self.assertIn(KEY, gate.store.effects)

    def test_duplicate_key_returns_original_receipt_without_reexecution(self):
        gate = make_gate()
        first = gate.dispatch(build_call())
        second = gate.dispatch(build_call())
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(gate.target.apply_count, 1)
        self.assertEqual(len(gate.target.effect_log), 1)
        self.assertEqual(len(gate.store.receipts), 1)
        self.assertEqual(gate.store.negative_receipts, [])

    def test_duplicate_key_after_restart_returns_original_receipt(self):
        gate = make_gate()
        first = gate.dispatch(build_call())
        revived = restart_gate(gate)
        again = revived.dispatch(build_call())
        self.assertEqual(json.dumps(again, sort_keys=True), json.dumps(first, sort_keys=True))
        self.assertEqual(revived.target.apply_count, 0)
        self.assertEqual(len(revived.target.effect_log), 1)
        self.assertEqual(len(revived.store.receipts), 1)
        self.assertEqual(revived.store.negative_receipts, [])
        self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])

    def test_replayed_receipt_is_an_isolated_copy(self):
        gate = make_gate()
        original = gate.dispatch(build_call())
        mutated = gate.dispatch(build_call())
        mutated["result"]["state_sha256"] = "tampered"
        mutated["status"] = "rewritten"
        replayed = gate.dispatch(build_call())
        self.assertEqual(replayed, original)
        self.assertEqual(gate.store.receipts[KEY], original)
        self.assertNotEqual(replayed["result"]["state_sha256"], "tampered")

    def test_receipt_is_self_hashed(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        body = dict(receipt)
        digest = body.pop("receipt_sha256")
        self.assertEqual(sha256_hex(canonical_json(body)), digest)

    def test_receipt_carries_the_full_dispatch_identity(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        self.assertEqual(receipt["schema"], GATE_VERSION)
        self.assertEqual(receipt["scope"], SCOPE)
        self.assertEqual(receipt["tool"], "set_note")
        self.assertEqual(receipt["call_sha256"], call_sha256(build_call()))
        self.assertEqual(receipt["effect_id"], "eff-" + sha256_hex(
            KEY + ":" + call_sha256(build_call()))[:16])
        self.assertEqual(receipt["kind"], "applied")

    def test_distinct_keys_dispatch_independently(self):
        gate = make_gate()
        first = gate.dispatch(build_call())
        second = gate.dispatch(build_call(key=KEY_B, value="v2"))
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertEqual(gate.target.apply_count, 2)
        self.assertEqual(gate.target.state, {"note": "v2"})
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_store_snapshot_round_trip_is_lossless(self):
        gate = make_gate()
        gate.dispatch(build_call())
        with self.assertRaises(SchemaRejected):
            gate.dispatch(build_call() | {"debug": True})
        snapshot = gate.store.snapshot()
        rebuilt = GateStore.from_snapshot(snapshot)
        self.assertEqual(rebuilt.snapshot(), snapshot)
        self.assertEqual(rebuilt.receipts, gate.store.receipts)
        self.assertEqual(rebuilt.negative_receipts, gate.store.negative_receipts)
        self.assertEqual(rebuilt.checkpoints, gate.store.checkpoints)

    def test_target_snapshot_round_trip_keeps_durable_effect_only(self):
        target = M04Target()
        target.apply(build_call())
        snapshot = target.snapshot()
        rebuilt = M04Target.from_snapshot(snapshot)
        self.assertEqual(rebuilt.snapshot(), snapshot)
        self.assertEqual(rebuilt.apply_count, 0)
        self.assertEqual(rebuilt.result_for(build_call()), CONTROL_RESULT)


class TestCollisionQuarantine(unittest.TestCase):
    """Negative N1: colliding payload quarantined, prior receipt never overwritten."""

    def test_collision_is_rejected_and_quarantined(self):
        gate = make_gate()
        gate.dispatch(build_call(value="v1"))
        with self.assertRaises(PayloadCollision) as ctx:
            gate.dispatch(build_call(value="v2"))
        self.assertEqual(len(gate.store.quarantine), 1)
        entry = gate.store.quarantine[0]
        self.assertEqual(entry["code"], "IDEMPOTENCY_COLLISION")
        self.assertEqual(entry["idempotency_key"], KEY)
        self.assertEqual(entry["stored_call_sha256"], call_sha256(build_call(value="v1")))
        self.assertEqual(entry["incoming_call_sha256"], call_sha256(build_call(value="v2")))
        self.assertIsNotNone(entry["record_sha256"])
        self.assertIsNotNone(ctx.exception.receipt)

    def test_collision_never_overwrites_the_prior_receipt(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call(value="v1"))
        before = json.dumps(gate.store.receipts[KEY], sort_keys=True)
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(value="v2"))
        after = json.dumps(gate.store.receipts[KEY], sort_keys=True)
        self.assertEqual(before, after)
        self.assertEqual(gate.store.receipts[KEY], receipt)
        self.assertEqual(gate.target.apply_count, 1)
        self.assertEqual(gate.target.state, {"note": "v1"})
        self.assertEqual(list(gate.store.receipts), [KEY])
        self.assertEqual(list(gate.store.effects), [KEY])

    def test_repeated_collision_records_nothing_new(self):
        gate = make_gate()
        gate.dispatch(build_call(value="v1"))
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(value="v2"))
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(value="v2"))
        self.assertEqual(len(gate.store.quarantine), 1)
        self.assertEqual(len(gate.store.negative_receipts), 1)
        self.assertEqual(gate.target.apply_count, 1)

    def test_collision_receipt_is_deterministic_across_gates(self):
        receipts = []
        for _ in range(2):
            gate = make_gate()
            gate.dispatch(build_call(value="v1"))
            with self.assertRaises(PayloadCollision):
                gate.dispatch(build_call(value="v2"))
            receipts.append(gate.store.negative_receipts[0])
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(receipts[0]["code"], "IDEMPOTENCY_COLLISION")
        self.assertEqual(receipts[0]["status"], "quarantined")
        self.assertEqual(receipts[0]["idempotency_key"], KEY)
        self.assertEqual(receipts[0]["call_sha256"], call_sha256(build_call(value="v2")))

    def test_collision_survives_restart(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call(value="v1"))
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(value="v2"))
        revived = restart_gate(gate)
        self.assertEqual(len(revived.store.quarantine), 1)
        self.assertEqual(len(revived.store.negative_receipts), 1)
        replayed = revived.dispatch(build_call(value="v1"))
        self.assertEqual(replayed["receipt_sha256"], receipt["receipt_sha256"])
        with self.assertRaises(PayloadCollision):
            revived.dispatch(build_call(value="v2"))
        self.assertEqual(len(revived.store.quarantine), 1)
        self.assertEqual(len(revived.store.negative_receipts), 1)
        self.assertEqual(revived.target.apply_count, 0)
        self.assertEqual(revived.store.receipts[KEY], receipt)
        self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])

    def test_epoch_rotation_is_a_collision_not_a_silent_absorb(self):
        gate = make_gate()
        gate.dispatch(build_call(epoch=1))
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(epoch=2))
        self.assertEqual(len(gate.store.quarantine), 1)
        self.assertEqual(gate.store.receipts[KEY]["epoch"], 1)
        self.assertEqual(gate.target.apply_count, 1)

    def test_collision_against_an_inflight_checkpoint_is_quarantined(self):
        gate = make_gate(crash_at="after_dispatch")
        with self.assertRaises(SimulatedCrash):
            gate.dispatch(build_call(value="v1"))
        with self.assertRaises(PayloadCollision):
            gate.dispatch(build_call(value="v2"))
        self.assertEqual(len(gate.store.quarantine), 1)
        self.assertEqual(gate.store.receipts, {})
        checkpoint = gate.store.checkpoints[KEY]
        self.assertEqual(checkpoint["phase"], "dispatched")
        self.assertEqual(checkpoint["call_sha256"], call_sha256(build_call(value="v1")))
        receipt = gate.dispatch(build_call(value="v1"))
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["result"], CONTROL_RESULT)
        self.assertEqual(len(gate.target.effect_log), 1)
        self.assertEqual(len(gate.store.quarantine), 1)


class TestCrashRecovery(unittest.TestCase):
    """Negative N2: crash between M03 dispatch and M04 commit."""

    def test_unknown_crash_point_is_refused(self):
        with self.assertRaises(ValueError):
            ScopedToolIdempotencyGate(GateStore(), M04Target(), crash_at="never")
        for point in CRASH_POINTS:
            with self.subTest(point=point):
                ScopedToolIdempotencyGate(GateStore(), M04Target(), crash_at=point)

    def test_crash_leaves_no_partial_acceptance(self):
        for point in CRASH_POINTS:
            with self.subTest(point=point):
                gate = make_gate(crash_at=point)
                with self.assertRaises(SimulatedCrash):
                    gate.dispatch(build_call())
                self.assertEqual(gate.store.receipts, {})
                self.assertEqual(gate.store.effects, {})
                self.assertEqual(gate.store.negative_receipts, [])
                self.assertEqual(gate.store.quarantine, [])
                self.assertEqual(gate.target.state,
                                 {} if point != "before_receipt" else {"note": "v1"})
                self.assertEqual(len(gate.target.effect_log),
                                 0 if point != "before_receipt" else 1)
                checkpoint = gate.store.checkpoints[KEY]
                self.assertEqual(checkpoint["phase"], "dispatched")
                self.assertEqual(checkpoint["call_sha256"], call_sha256(build_call()))
                self.assertEqual(checkpoint["call"], build_call())

    def test_recovery_resumes_from_the_last_durable_checkpoint(self):
        control = make_gate().dispatch(build_call())
        for point in CRASH_POINTS:
            with self.subTest(point=point):
                gate = make_gate(crash_at=point)
                with self.assertRaises(SimulatedCrash):
                    gate.dispatch(build_call())
                revived = restart_gate(gate)
                receipt = revived.dispatch(build_call())
                self.assertEqual(json.dumps(receipt, sort_keys=True),
                                 json.dumps(control, sort_keys=True))
                self.assertEqual(len(revived.target.effect_log), 1)
                self.assertEqual(len(revived.store.receipts), 1)
                self.assertEqual(len(revived.store.effects), 1)
                self.assertEqual(revived.store.negative_receipts, [])
                self.assertEqual(revived.store.checkpoints[KEY]["phase"], "committed")
                # the effect ran exactly once overall: a pre-receipt crash must
                # not re-apply the durable effect it already committed.
                self.assertEqual(revived.target.apply_count,
                                 0 if point == "before_receipt" else 1)
                self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])
                again = revived.dispatch(build_call())
                self.assertEqual(again, receipt)
                self.assertEqual(len(revived.target.effect_log), 1)

    def test_crash_fires_once_then_the_gate_keeps_working(self):
        gate = make_gate(crash_at="during_apply")
        with self.assertRaises(SimulatedCrash):
            gate.dispatch(build_call())
        self.assertIsNone(gate.crash_at)
        receipt = gate.dispatch(build_call())
        self.assertEqual(receipt["result"], CONTROL_RESULT)
        self.assertEqual(gate.target.apply_count, 2)
        self.assertEqual(len(gate.target.effect_log), 1)
        self.assertEqual(gate.store.checkpoints[KEY]["phase"], "committed")

    def test_interleaved_keys_recover_independently(self):
        gate = make_gate(crash_at="after_dispatch")
        with self.assertRaises(SimulatedCrash):
            gate.dispatch(build_call(key=KEY, value="v1"))
        revived = restart_gate(gate)
        other = revived.dispatch(build_call(key=KEY_B, value="other"))
        resumed = revived.dispatch(build_call(key=KEY, value="v1"))
        self.assertEqual(other["result"]["state_sha256"],
                        sha256_hex(canonical_json({"note": "other"})))
        self.assertEqual(resumed["result"], CONTROL_RESULT)
        self.assertEqual(sorted(revived.store.receipts), [KEY, KEY_B])
        self.assertEqual(len(revived.target.effect_log), 2)
        self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])


class TestEffectFailure(unittest.TestCase):
    """An M04 effect that never becomes durable records no acceptance."""

    def test_failed_effect_records_a_failed_negative_receipt(self):
        gate = make_gate()
        gate.target.fail = True
        with self.assertRaises(EffectFailed) as ctx:
            gate.dispatch(build_call())
        self.assertEqual(gate.store.receipts, {})
        self.assertEqual(gate.store.effects, {})
        self.assertEqual(gate.target.state, {})
        self.assertEqual(gate.store.checkpoints[KEY]["phase"], "dispatched")
        negative = gate.store.negative_receipts[0]
        self.assertIs(negative, ctx.exception.receipt)
        self.assertEqual(negative["code"], "EFFECT_FAILED")
        self.assertEqual(negative["status"], "failed")
        self.assertEqual(negative["idempotency_key"], KEY)

    def test_identical_failure_is_recorded_once_and_recovers(self):
        gate = make_gate()
        gate.target.fail = True
        with self.assertRaises(EffectFailed):
            gate.dispatch(build_call())
        with self.assertRaises(EffectFailed):
            gate.dispatch(build_call())
        self.assertEqual(len(gate.store.negative_receipts), 1)
        gate.target.fail = False
        receipt = gate.dispatch(build_call())
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(receipt["result"], CONTROL_RESULT)
        self.assertEqual(len(gate.store.effects), 1)
        self.assertEqual(len(gate.target.effect_log), 1)
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_failure_never_touches_an_existing_receipt(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        gate.target.fail = True
        with self.assertRaises(EffectFailed):
            gate.dispatch(build_call(key=KEY_B, value="v2"))
        self.assertEqual(gate.store.receipts[KEY], receipt)
        self.assertNotIn(KEY_B, gate.store.receipts)
        self.assertEqual(gate.target.state, {"note": "v1"})


class TestRegressionUngatedCandidate(unittest.TestCase):
    """Acceptance A3: ungated re-executes/overwrites, gated preserves."""

    def test_ungated_reexecutes_and_overwrites_on_duplicate_key(self):
        target = M04Target()
        ungated = UngatedDispatcher(target)
        first = ungated.dispatch(build_call())
        second = ungated.dispatch(build_call())
        self.assertEqual(target.apply_count, 2)
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertEqual(len(ungated.history), 2)
        self.assertEqual(ungated.receipts[KEY], second)
        self.assertNotEqual(ungated.receipts[KEY], first)
        violations = dispatch_invariants(trace_from_ungated(ungated))
        self.assertIn("duplicate-side-effect:" + KEY, violations)
        self.assertIn("unstable-receipt:" + KEY, violations)
        self.assertNotEqual(violations, [])

    def test_gated_path_preserves_the_original_receipt(self):
        gate = make_gate()
        first = gate.dispatch(build_call())
        second = gate.dispatch(build_call())
        self.assertEqual(gate.target.apply_count, 1)
        self.assertEqual(len(gate.store.receipts), 1)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_side_by_side_regression_of_the_same_two_dispatches(self):
        ungated = UngatedDispatcher(M04Target())
        u_first = ungated.dispatch(build_call())
        u_second = ungated.dispatch(build_call())
        gate = make_gate()
        g_first = gate.dispatch(build_call())
        g_second = gate.dispatch(build_call())
        self.assertEqual(len(ungated.effect_log), 2)
        self.assertEqual(len(gate.store.effects), 1)
        self.assertNotEqual(u_first, u_second)
        self.assertEqual(g_first, g_second)
        self.assertEqual(u_second["result"]["state_sha256"],
                         g_second["result"]["state_sha256"])
        self.assertNotEqual(dispatch_invariants(trace_from_ungated(ungated)), [])
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_ungated_admits_a_schema_invalid_call_the_gate_rejects(self):
        invalid = {k: v for k, v in build_call().items() if k != "epoch"}
        ungated = UngatedDispatcher(M04Target())
        ungated.dispatch(invalid)
        self.assertEqual(ungated.target.apply_count, 1)
        gate = make_gate()
        with self.assertRaises(SchemaRejected) as ctx:
            gate.dispatch(invalid)
        self.assertEqual(gate.target.apply_count, 0)
        self.assertEqual(gate.store.receipts, {})
        self.assertEqual(gate.store.negative_receipts[0], ctx.exception.receipt)
        self.assertEqual(gate.store.negative_receipts[0]["code"], "SCHEMA_INVALID")

    def test_store_round_trip_refusal_is_also_preserved(self):
        gate = make_gate()
        invalid = build_call()
        invalid["debug"] = True
        with self.assertRaises(SchemaRejected):
            gate.dispatch(invalid)
        revived = restart_gate(gate)
        self.assertEqual(revived.store.snapshot(), gate.store.snapshot())
        self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])

    def test_gated_duplicate_survives_a_restart_ungated_reexecutes(self):
        gate = make_gate()
        receipt = gate.dispatch(build_call())
        revived = restart_gate(gate)
        self.assertEqual(revived.dispatch(build_call()), receipt)
        self.assertEqual(revived.target.apply_count, 0)
        self.assertEqual(dispatch_invariants(trace_from_store(revived.store)), [])
        # the current candidate has no durable ledger at all: after a restart
        # the caller re-dispatches and the side effect runs a second time.
        target = M04Target()
        ungated = UngatedDispatcher(target)
        first = ungated.dispatch(build_call())
        restarted = UngatedDispatcher(target)
        second = restarted.dispatch(build_call())
        self.assertEqual(target.apply_count, 2)
        self.assertEqual(len(restarted.history), 1)  # the first receipt is not preserved
        self.assertEqual(restarted.receipts[KEY], second)
        combined = trace_from_ungated(ungated) + trace_from_ungated(restarted)
        self.assertIn("duplicate-side-effect:" + KEY, dispatch_invariants(combined))


class TestTraceInvariants(unittest.TestCase):
    """The measurable checker itself."""

    def test_clean_store_trace_has_no_violation(self):
        gate = make_gate()
        gate.dispatch(build_call())
        gate.dispatch(build_call(key=KEY_B, value="v2"))
        self.assertEqual(dispatch_invariants(trace_from_store(gate.store)), [])

    def test_trace_from_store_is_sorted_and_complete(self):
        gate = make_gate()
        gate.dispatch(build_call(key=KEY_B, value="v2"))
        gate.dispatch(build_call())
        trace = trace_from_store(gate.store)
        self.assertEqual([e["idempotency_key"] for e in trace if e["event"] == "effect"],
                         sorted([KEY, KEY_B]))
        self.assertEqual([e["idempotency_key"] for e in trace if e["event"] == "receipt"],
                         sorted([KEY, KEY_B]))
        self.assertEqual(len(trace), 4)

    def test_duplicate_effect_execution_is_flagged(self):
        trace = [
            {"event": "effect", "idempotency_key": KEY, "effect_id": "a"},
            {"event": "effect", "idempotency_key": KEY, "effect_id": "b"},
            {"event": "receipt", "idempotency_key": KEY, "receipt_sha256": "h"},
        ]
        violations = dispatch_invariants(trace)
        self.assertIn("duplicate-side-effect:" + KEY, violations)
        self.assertIn("reissued-effect-id:" + KEY, violations)

    def test_unstable_receipt_and_receipt_without_effect_are_flagged(self):
        self.assertIn("unstable-receipt:" + KEY, dispatch_invariants([
            {"event": "receipt", "idempotency_key": KEY, "receipt_sha256": "h1"},
            {"event": "receipt", "idempotency_key": KEY, "receipt_sha256": "h2"},
        ]))
        self.assertIn("receipt-without-effect:" + KEY, dispatch_invariants([
            {"event": "receipt", "idempotency_key": KEY, "receipt_sha256": "h"},
        ]))

    def test_malformed_events_are_flagged(self):
        self.assertIn("malformed-trace-event", dispatch_invariants(["not a dict"]))
        self.assertIn("malformed-trace-event", dispatch_invariants([{"event": "bogus"}]))
        self.assertIn("trace-event-without-idempotency-key",
                      dispatch_invariants([{"event": "receipt"}]))
        self.assertEqual(dispatch_invariants([]), [])


if __name__ == "__main__":
    unittest.main()
