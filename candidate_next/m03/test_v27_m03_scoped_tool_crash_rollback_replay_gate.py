"""Acceptance tests for the M03 scoped-tool crash-safe rollback/replay gate.

Dimensions matching the SFD acceptance exactly:

* N1 nominal   -- the existing M01/M03 rollback receipt replay gate drives the
  real M03 scoped-tool caller and observes a durable rollback receipt after a
  partial side effect (PRODUCT:F03, PRODUCT:F04).
* N2 nominal   -- replaying the same request id after restart is idempotent,
  with a measurable regression assertion against the current candidate
  (PRODUCT:F04).
* X1 negative  -- a missing or malformed scope receipt is rejected before any
  tool side effect and no rollback receipt is fabricated (PRODUCT:F03).
* X2 negative  -- reusing an idempotency key with a changed payload is
  rejected at the schema boundary with no state mutation (PRODUCT:F04).
* B  boundary  -- epoch/key/effect-count/ttl/rollback-epoch bounds, invalid
  constructor inputs, schema constants.
* A  adversarial -- tampered scope receipts, tampered capabilities, tampered
  durable records, stale epochs, fabricated capabilities, hostile inputs.

Interfaces are matched against the real repository (read-only references):
``candidate_next/m03/v27_m03_m04_scoped_tool_restart_rollback_schema_gate``
(the real M03 scoped-tool caller) and
``candidate_next/m01/v27_m01_m03_rollback_receipt_replay_gate`` (the existing
M01/M03 rollback receipt replay gate).

Zero skips by design. DEV_CANDIDATE_ONLY: local fixture tests, not product
qualification.  No network, no secrets, no production mutation.
"""

import copy
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_scoped_tool_crash_rollback_replay_gate as m  # noqa: E402
import v27_m03_m04_scoped_tool_restart_rollback_schema_gate as real  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
M01_DIR = REPO_ROOT / "candidate_next" / "m01"
M01_GATE = M01_DIR / "v27_m01_m03_rollback_receipt_replay_gate.py"
M01_REPLAY_TEST = M01_DIR / "test_v27_m01_m03_rollback_receipt_replay_gate.py"
M01_RECONCILE_TEST = M01_DIR / "test_v27_crash_safe_release_reconcile.py"

INV = "e" * 64
EPOCH = 7
ROLLBACK_EPOCH = 0
KEY = "0123456789abcdef0123456789abcdef"  # chat.py valid_id shape
KEY2 = "fedcba9876543210fedcba9876543210"

THREE_EFFECTS = [
    {"op": "set", "key": "balance", "value": 99},
    {"op": "set", "key": "holder", "value": "moved"},
    {"op": "set", "key": "note", "value": "complete"},
]


def make_call(key=KEY, epoch=EPOCH, effects=None, tool="m04_write_state"):
    return m.build_call(key, epoch, tool=tool, effects=effects)


def scope_for(call, epoch=EPOCH):
    return m.issue_scope_receipt(call, epoch=epoch)


def observation_receipt_sha(observation):
    """receipt_sha256 as computed by the M01/M03 replay gate."""
    return observation["receipt_sha256"]


def rollback_receipt_sha(rollback_receipt):
    """receipt_sha256 as recomputed over the stored durable rollback receipt."""
    return m.m01_gate.receipt_digest(rollback_receipt)


def make_caller(epoch=EPOCH, rollback_epoch=ROLLBACK_EPOCH, ttl=300.0,
                 clock=None, fail_after=None, state=None):
    target = real.M04EffectTarget(state=state, fail_after=fail_after)
    return m.ScopedToolCaller(
        inventory_sha256=INV,
        epoch=epoch,
        rollback_epoch=rollback_epoch,
        ttl=ttl,
        clock=clock,
        target=target,
    )


def restart(caller_instance, ttl=300.0, clock=None):
    """Simulate a process restart from the durable snapshot."""
    return m.ScopedToolCaller.from_snapshot(
        caller_instance.snapshot(), ttl=ttl, clock=clock
    )


class NominalAcceptanceTests(unittest.TestCase):
    """N1: M01/M03 replay gate observes a durable rollback receipt (F03/F04)."""

    def test_m01_m03_replay_gate_observes_durable_rollback_receipt(self):
        call = make_call(effects=THREE_EFFECTS)
        outcome = m.partial_effect_scenario(
            INV,
            call,
            epoch=EPOCH,
            rollback_epoch=ROLLBACK_EPOCH,
            state={"balance": 10},
            fail_after=2,
        )
        self.assertTrue(outcome["observed"])
        rollback_receipt = outcome["rollback_receipt"]
        caller_instance = outcome["caller"]

        # Durable: the receipt is stored on the caller, hash-bound, and
        # produced by the real M01 receipt maker.
        self.assertEqual(
            rollback_receipt, caller_instance.rollback_receipts[KEY]
        )
        self.assertEqual(rollback_receipt["status"], m.STATUS_ROLLED_BACK)
        self.assertEqual(rollback_receipt["epoch"], ROLLBACK_EPOCH)
        self.assertEqual(rollback_receipt["inventory_sha256"], INV)
        self.assertEqual(rollback_receipt["idempotency_key"], KEY)
        self.assertIn("bind_sha256", rollback_receipt)
        # The observation carries the very digest of the stored receipt, so
        # the M01/M03 gate really consumed this durable rollback receipt.
        observation = outcome["observation"]
        self.assertEqual(
            observation_receipt_sha(observation), rollback_receipt_sha(rollback_receipt)
        )

        # Observed through the existing M01/M03 rollback receipt replay gate.
        self.assertEqual(observation["verdict"], m.m01_gate.VERDICT_ALLOW)
        self.assertTrue(observation["cockpit_projection"])
        self.assertEqual(
            caller_instance.observe_rollback(KEY)["verdict"],
            m.m01_gate.VERDICT_ALLOW,
        )
        self.assertEqual(
            m.replay_rollback_receipts([rollback_receipt], INV, ROLLBACK_EPOCH)[
                "verdict"
            ],
            m.m01_gate.VERDICT_ALLOW,
        )

        # The partial side effect was rolled back to the exact prior state.
        self.assertEqual(caller_instance.target.state, {"balance": 10})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.store.receipts, {})

        # The real M03 caller recorded its own durable negative receipt.
        negative = caller_instance.store.negative_receipts
        self.assertEqual(len(negative), 1)
        self.assertEqual(negative[0]["status"], "rolled_back")
        self.assertEqual(negative[0]["code"], "EFFECT_FAILED")
        self.assertEqual(negative[0]["idempotency_key"], KEY)

    def test_real_caller_dispatch_failed_carries_rollback_receipt(self):
        caller_instance = make_caller(fail_after=2, state={"balance": 10})
        call = make_call(effects=THREE_EFFECTS)
        auth = caller_instance.authorize(call, scope_for(call))
        with self.assertRaises(m.RollbackObserved) as ctx:
            caller_instance.dispatch(auth)
        # The real M03 scoped-tool caller is genuinely in the chain.
        self.assertIsInstance(ctx.exception, real.DispatchFailed)
        self.assertEqual(ctx.exception.code, "EFFECT_FAILED")
        self.assertEqual(ctx.exception.status, "rolled_back")
        self.assertEqual(
            ctx.exception.rollback_receipt,
            caller_instance.rollback_receipts[KEY],
        )
        self.assertEqual(
            ctx.exception.observation["verdict"], m.m01_gate.VERDICT_ALLOW
        )
        self.assertEqual(caller_instance.target.state, {"balance": 10})

    def test_applied_call_records_no_rollback_receipt(self):
        caller_instance = make_caller()
        call = make_call()
        result = caller_instance.invoke(call, scope_for(call))
        self.assertEqual(result["schema"], m.SCHEMA)
        self.assertEqual(result["status"], m.STATUS_APPLIED)
        self.assertEqual(result["effect_count"], 1)
        self.assertEqual(result["source_refs"], ["PRODUCT:F03", "PRODUCT:F04"])
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertIsNone(caller_instance.observe_rollback(KEY))
        self.assertEqual(caller_instance.target.state, {"alpha": 1})


class IdempotentReplayTests(unittest.TestCase):
    """N2: replay after restart is idempotent + measurable regression."""

    def test_replay_after_restart_is_idempotent_without_duplicate_effect(self):
        caller_instance = make_caller()
        call = make_call()
        first = caller_instance.invoke(call, scope_for(call))
        self.assertEqual(first["status"], m.STATUS_APPLIED)
        self.assertEqual(caller_instance.target.apply_count, 1)

        restarted = restart(caller_instance)
        second = restarted.dispatch(restarted.authorization(KEY))
        third = restarted.dispatch(restarted.authorization(KEY))

        self.assertEqual(second["status"], m.STATUS_REPLAYED)
        self.assertEqual(third["status"], m.STATUS_REPLAYED)
        # Byte-identical prior receipt: no second effect, no second receipt.
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(second["receipt"], third["receipt"])
        self.assertEqual(
            real.canonical_json(first["receipt"]),
            real.canonical_json(second["receipt"]),
        )
        self.assertEqual(restarted.target.apply_count, 1)
        self.assertEqual(len(restarted.target.log), 1)
        self.assertEqual(len(restarted.store.effects), 1)
        self.assertEqual(len(restarted.store.receipts), 1)
        self.assertEqual(restarted.store.negative_receipts, [])
        self.assertEqual(restarted.rollback_receipts, {})
        self.assertEqual(restarted.refusals, [])

        # Measurable regression assertion against the current candidate.
        self.assertEqual(m.replay_invariants(restarted.store), [])

        naive_target = real.M04EffectTarget()
        first_naive = m.current_candidate_naive_replay(naive_target, call)
        second_naive = m.current_candidate_naive_replay(naive_target, call)
        violations = real.dispatch_invariants(
            m.naive_trace([first_naive, second_naive])
        )
        self.assertIn(f"duplicate-side-effect:{KEY}", violations)
        self.assertIn(f"unstable-receipt:{KEY}", violations)
        self.assertEqual(naive_target.apply_count, 2)  # the side effect doubled

    def test_crash_between_authorization_and_dispatch_applies_exactly_once(self):
        caller_instance = make_caller()
        call = make_call()
        caller_instance.authorize(call, scope_for(call))
        self.assertEqual(caller_instance.store.effects, {})

        restarted = restart(caller_instance)
        first = restarted.dispatch(restarted.authorization(KEY))
        self.assertEqual(first["status"], m.STATUS_APPLIED)
        self.assertEqual(restarted.target.apply_count, 1)

        again = restarted.dispatch(restarted.authorization(KEY))
        self.assertEqual(again["receipt"], first["receipt"])
        self.assertEqual(restarted.target.apply_count, 1)
        self.assertEqual(m.replay_invariants(restarted.store), [])

    def test_rollback_receipt_survives_restart_and_stays_observable(self):
        caller_instance = make_caller(fail_after=2, state={"balance": 10})
        call = make_call(effects=THREE_EFFECTS)
        with self.assertRaises(m.RollbackObserved):
            caller_instance.dispatch(caller_instance.authorize(call, scope_for(call)))
        rollback_receipt = caller_instance.rollback_receipts[KEY]

        restarted = restart(caller_instance)
        self.assertEqual(restarted.rollback_receipts[KEY], rollback_receipt)
        self.assertEqual(
            restarted.observe_rollback(KEY)["verdict"], m.m01_gate.VERDICT_ALLOW
        )
        self.assertEqual(restarted.refusals, caller_instance.refusals)

    def test_retry_after_rollback_applies_exactly_once_then_replays(self):
        caller_instance = make_caller(fail_after=2, state={"balance": 10})
        call = make_call(effects=THREE_EFFECTS)
        auth = caller_instance.authorize(call, scope_for(call))
        with self.assertRaises(m.RollbackObserved):
            caller_instance.dispatch(auth)
        self.assertEqual(caller_instance.target.apply_count, 0)  # rolled back

        caller_instance.target.fail_after = None  # transient M04 fault is gone
        retried = caller_instance.dispatch(auth)
        self.assertEqual(retried["status"], m.STATUS_APPLIED)
        self.assertEqual(retried["effect_count"], 1)
        self.assertEqual(caller_instance.target.state["balance"], 99)
        self.assertEqual(len(caller_instance.target.log), 3)
        self.assertEqual(caller_instance.target.apply_count, 1)

        replayed = caller_instance.dispatch(auth)
        self.assertEqual(replayed["status"], m.STATUS_REPLAYED)
        self.assertEqual(replayed["receipt"], retried["receipt"])
        self.assertEqual(caller_instance.target.apply_count, 1)
        self.assertEqual(m.replay_invariants(caller_instance.store), [])

    def test_independent_instances_produce_identical_receipts(self):
        first_caller = make_caller()
        second_caller = make_caller()
        call = make_call()
        first = first_caller.invoke(call, scope_for(call))
        second = second_caller.invoke(call, scope_for(call))
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(
            first["receipt"]["receipt_sha256"], second["receipt"]["receipt_sha256"]
        )

    def test_receipt_sha256_binds_the_canonical_payload(self):
        caller_instance = make_caller()
        result = caller_instance.invoke(make_call(), scope_for(make_call()))
        receipt = result["receipt"]
        payload = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        self.assertEqual(
            receipt["receipt_sha256"], real.sha256_hex(real.canonical_json(payload))
        )


class ScopeReceiptNegativeTests(unittest.TestCase):
    """X1: missing/malformed scope receipts fail before any side effect."""

    def _assert_pristine(self, caller_instance):
        self.assertEqual(caller_instance.store.authorizations, {})
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.store.receipts, {})
        self.assertEqual(caller_instance.store.negative_receipts, [])
        self.assertEqual(caller_instance.target.state, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.target.apply_count, 0)
        # No rollback receipt may ever be fabricated for a refused call.
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertEqual(len(caller_instance.refusals), 1)
        self.assertEqual(caller_instance.refusals[0]["status"], "rejected")
        self.assertEqual(caller_instance.refusals[0]["code"], "SCOPE_RECEIPT_INVALID")

    def test_missing_scope_receipt_is_rejected_before_any_side_effect(self):
        caller_instance = make_caller()
        call = make_call()
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.authorize(call, None)
        self.assertEqual(ctx.exception.reason, m.REASON_MISSING_SCOPE_RECEIPT)
        self.assertEqual(ctx.exception.status, "rejected")
        self._assert_pristine(caller_instance)

    def test_malformed_scope_receipts_are_rejected(self):
        call = make_call()
        valid = scope_for(call)
        tampered = copy.deepcopy(valid)
        tampered["scope_receipt_sha256"] = "0" * 64
        wrong_schema = dict(valid)
        wrong_schema["schema"] = "v27.evil"
        wrong_hash_field = {"epoch": EPOCH}  # no scope_receipt_sha256
        wrong_call = scope_for(make_call(effects=[{"op": "set", "key": "x", "value": 1}]))
        cases = {
            "empty-dict": {},
            "string": "receipt",
            "int": 5,
            "list": ["scope_receipt_sha256"],
            "missing-hash": wrong_hash_field,
            "tampered-hash": tampered,
            "wrong-schema": wrong_schema,
            "wrong-call-sha": wrong_call,
        }
        for label, receipt in cases.items():
            caller_instance = make_caller()
            with self.subTest(case=label):
                with self.assertRaises(m.ScopeReceiptRefusal):
                    caller_instance.authorize(call, receipt)
                self._assert_pristine(caller_instance)

    def test_non_rerepresentable_scope_receipt_is_rejected(self):
        caller_instance = make_caller()
        call = make_call()
        hostile = {"schema": m.SCOPE_RECEIPT_SCHEMA, "epoch": EPOCH}
        hostile["scope_receipt_sha256"] = real.sha256_hex(
            real.canonical_json(hostile)
        )
        hostile["payload"] = {1, 2}  # not canonically representable
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.authorize(call, hostile)
        self.assertIn(ctx.exception.reason, (
            m.REASON_MALFORMED_SCOPE_RECEIPT,
            m.REASON_SCOPE_RECEIPT_HASH,
        ))
        self._assert_pristine(caller_instance)

    def test_scope_receipt_issued_for_another_key_is_rejected(self):
        caller_instance = make_caller()
        call = make_call(key=KEY)
        foreign_receipt = scope_for(make_call(key=KEY2))
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.authorize(call, foreign_receipt)
        self.assertEqual(
            ctx.exception.reason, m.REASON_SCOPE_RECEIPT_CALL_MISMATCH
        )
        self._assert_pristine(caller_instance)

    def test_missing_scope_record_at_dispatch_is_refused_before_effect(self):
        caller_instance = make_caller()
        call = make_call()
        auth = caller_instance.authorize(call, scope_for(call))
        del caller_instance.scope_records[KEY]
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.dispatch(auth)
        self.assertEqual(ctx.exception.reason, m.REASON_MISSING_SCOPE_RECORD)
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertEqual(len(caller_instance.refusals), 1)

    def test_sequential_refusals_never_fabricate_a_rollback_receipt(self):
        caller_instance = make_caller(state={"frozen": 1})
        before = caller_instance.target.snapshot()
        for receipt in (None, {}, "x", 42):
            call = make_call()
            with self.assertRaises(m.ScopeReceiptRefusal):
                caller_instance.authorize(call, receipt)
        self.assertEqual(caller_instance.target.snapshot(), before)
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertEqual(caller_instance.store.negative_receipts, [])
        self.assertEqual(len(caller_instance.refusals), 4)


class IdempotencyKeyConflictTests(unittest.TestCase):
    """X2: changed payload under the same key -> schema-boundary conflict."""

    def test_changed_payload_under_same_key_is_rejected_without_mutation(self):
        caller_instance = make_caller()
        call = make_call()
        first = caller_instance.invoke(call, scope_for(call))
        self.assertEqual(caller_instance.target.state, {"alpha": 1})

        changed = make_call(effects=[{"op": "set", "key": "alpha", "value": 999}])
        with self.assertRaises(real.DispatchConflict) as ctx:
            caller_instance.authorize(changed, scope_for(changed))
        self.assertEqual(ctx.exception.code, "DUPLICATE_KEY_CONFLICT")
        self.assertEqual(ctx.exception.status, "conflict")
        self.assertEqual(ctx.exception.receipt["status"], "conflict")

        # No state mutation: effect ledger, receipt and target untouched.
        self.assertEqual(len(caller_instance.store.effects), 1)
        self.assertEqual(len(caller_instance.store.receipts), 1)
        self.assertEqual(caller_instance.store.receipts[KEY], first["receipt"])
        self.assertEqual(caller_instance.target.state, {"alpha": 1})
        self.assertEqual(caller_instance.target.log, [{"op": "set", "key": "alpha", "value": 1}])
        self.assertEqual(caller_instance.target.apply_count, 1)
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertEqual(
            [r for r in caller_instance.store.negative_receipts
             if r["status"] == "rolled_back"],
            [],
        )
        self.assertEqual(
            caller_instance.store.negative_receipts[-1]["code"],
            "DUPLICATE_KEY_CONFLICT",
        )
        self.assertEqual(m.replay_invariants(caller_instance.store), [])

    def test_changed_tool_under_same_key_is_rejected(self):
        caller_instance = make_caller()
        call = make_call()
        caller_instance.invoke(call, scope_for(call))
        changed = make_call(tool="m04_other_tool")
        with self.assertRaises(real.DispatchConflict):
            caller_instance.authorize(changed, scope_for(changed))
        self.assertEqual(caller_instance.target.state, {"alpha": 1})
        self.assertEqual(len(caller_instance.store.effects), 1)

    def test_identical_replay_authorize_keeps_the_original_scope_record(self):
        caller_instance = make_caller()
        call = make_call()
        original = scope_for(call)
        caller_instance.invoke(call, original)
        record_before = copy.deepcopy(caller_instance.scope_records[KEY])
        caller_instance.authorize(call, scope_for(call))
        self.assertEqual(caller_instance.scope_records[KEY], record_before)
        self.assertEqual(len(caller_instance.scope_records), 1)
        self.assertEqual(len(caller_instance.store.authorizations), 1)


class BoundaryTests(unittest.TestCase):
    """B: bounds of every schema-controlled field and constructor input."""

    def test_effect_count_bounds(self):
        for count, allowed in ((0, False), (1, True), (16, True), (17, False)):
            effects = [{"op": "set", "key": f"k{i}", "value": i} for i in range(count)]
            with self.subTest(count=count):
                if allowed:
                    m.issue_scope_receipt(
                        make_call(effects=effects), epoch=EPOCH
                    )
                else:
                    with self.assertRaises(real.MalformedArguments):
                        m.issue_scope_receipt(make_call(effects=effects), epoch=EPOCH)

    def test_idempotency_key_shapes(self):
        bad_keys = ["", "0" * 31, "0" * 33, "A" * 32, "z" * 32, " " + "0" * 31]
        for key in bad_keys:
            with self.subTest(key=key):
                with self.assertRaises(real.SchemaViolation):
                    m.issue_scope_receipt(make_call(key=key), epoch=EPOCH)
        m.issue_scope_receipt(make_call(key=KEY), epoch=EPOCH)
        m.issue_scope_receipt(make_call(key=KEY2), epoch=EPOCH)

    def test_epoch_zero_is_admissible_end_to_end(self):
        caller_instance = make_caller(epoch=0, rollback_epoch=0)
        call = make_call(epoch=0)
        result = caller_instance.invoke(call, m.issue_scope_receipt(call, epoch=0))
        self.assertEqual(result["status"], m.STATUS_APPLIED)
        self.assertEqual(caller_instance.target.state, {"alpha": 1})

    def test_bool_and_negative_epochs_are_refused_at_construction(self):
        for kwargs in (
            {"epoch": True},
            {"epoch": -1},
            {"epoch": 1.0},
            {"rollback_epoch": -1},
            {"rollback_epoch": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    make_caller(**kwargs)

    def test_invalid_inventory_sha_is_refused_at_construction(self):
        for bad in ("xyz", "E" * 64, "e" * 63, "e" * 65, None, 42):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    m.ScopedToolCaller(inventory_sha256=bad)

    def test_scope_receipt_epoch_equality_boundary(self):
        call = make_call()
        receipt = m.issue_scope_receipt(call, epoch=EPOCH)
        # Equality at the active epoch validates...
        m.validate_scope_receipt(receipt, call, epoch=EPOCH)
        # ...one tick away is stale.
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            m.validate_scope_receipt(receipt, call, epoch=EPOCH + 1)
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_STALE)

    def test_rollback_receipt_epoch_equality_and_stale_boundary(self):
        caller_instance = make_caller(fail_after=2, state={"balance": 10})
        call = make_call(effects=THREE_EFFECTS)
        with self.assertRaises(m.RollbackObserved):
            caller_instance.dispatch(caller_instance.authorize(call, scope_for(call)))
        rollback_receipt = caller_instance.rollback_receipts[KEY]
        # Equal rollback epoch is the ALLOW boundary...
        observation = m.observe_rollback_receipt(
            rollback_receipt, INV, rollback_receipt["epoch"]
        )
        self.assertEqual(observation["verdict"], m.m01_gate.VERDICT_ALLOW)
        # ...a newer rollback epoch makes the receipt stale, never allowed.
        stale = m.observe_rollback_receipt(
            rollback_receipt, INV, rollback_receipt["epoch"] + 1
        )
        self.assertEqual(stale["verdict"], m.m01_gate.VERDICT_DENY)
        self.assertIn(
            m.m01_gate.REASON_STALE_EPOCH, stale["reasons"]
        )

    def test_dispatch_exactly_at_the_authorization_deadline(self):
        clock = [1000.0]
        caller_instance = make_caller(ttl=300.0, clock=lambda: clock[0])
        call = make_call()
        auth = caller_instance.authorize(call, scope_for(call))
        clock[0] = 1300.0  # deadline == now: still admissible
        result = caller_instance.dispatch(auth)
        self.assertEqual(result["status"], m.STATUS_APPLIED)

    def test_dispatch_past_the_authorization_deadline_fails_closed(self):
        clock = [1000.0]
        caller_instance = make_caller(ttl=300.0, clock=lambda: clock[0])
        call = make_call()
        auth = caller_instance.authorize(call, scope_for(call))
        clock[0] = 1301.0
        with self.assertRaises(real.StaleAuthorization) as ctx:
            caller_instance.dispatch(auth)
        self.assertEqual(ctx.exception.code, "AUTH_STALE")
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})

    def test_issue_rejects_mismatched_issuing_epoch(self):
        call = make_call()
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            m.issue_scope_receipt(call, epoch=EPOCH + 1)
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_STALE)
        with self.assertRaises(m.ScopeReceiptRefusal):
            m.issue_scope_receipt(call, epoch=True)
        with self.assertRaises(m.ScopeReceiptRefusal):
            m.issue_scope_receipt(call, epoch=-1)


class AdversarialTests(unittest.TestCase):
    """A: tampering and hostile inputs around the durable boundary."""

    def test_tampered_capability_after_execution_never_reaches_m04(self):
        caller_instance = make_caller()
        call = make_call()
        first = caller_instance.invoke(call, scope_for(call))
        auth = caller_instance.authorization(KEY)
        auth.call["arguments"]["effects"][0]["value"] = 999
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.dispatch(auth)
        self.assertEqual(
            ctx.exception.reason, m.REASON_SCOPE_RECEIPT_CALL_MISMATCH
        )
        self.assertEqual(len(caller_instance.store.effects), 1)
        self.assertEqual(caller_instance.store.receipts[KEY], first["receipt"])
        self.assertEqual(caller_instance.target.state, {"alpha": 1})
        self.assertEqual(caller_instance.target.apply_count, 1)
        self.assertEqual(caller_instance.refusals[-1]["status"], "rejected")

    def test_tampered_stored_scope_record_is_detected_on_dispatch(self):
        caller_instance = make_caller()
        call = make_call()
        auth = caller_instance.authorize(call, scope_for(call))
        caller_instance.scope_records[KEY]["receipt"][
            "scope_receipt_sha256"
        ] = "0" * 64
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.dispatch(auth)
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_HASH)
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})

    def test_tampered_stored_scope_record_detected_after_restart(self):
        caller_instance = make_caller()
        call = make_call()
        caller_instance.invoke(call, scope_for(call))
        snapshot = caller_instance.snapshot()
        snapshot["scope_records"][KEY]["receipt"]["call_sha256"] = "f" * 64
        restarted = m.ScopedToolCaller.from_snapshot(snapshot)
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            restarted.dispatch(restarted.authorization(KEY))
        # Any body tamper breaks the seal: refused, no new effect.
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_HASH)
        self.assertEqual(len(restarted.store.effects), 1)  # original only
        self.assertEqual(len(restarted.store.receipts), 1)
        self.assertEqual(restarted.target.apply_count, 1)  # no new effect
        self.assertEqual(restarted.rollback_receipts, {})

    def test_stale_epoch_scope_receipt_fails_closed_before_effect(self):
        caller_instance = make_caller(epoch=EPOCH)
        foreign_call = make_call(key=KEY, epoch=EPOCH + 1)
        foreign_receipt = m.issue_scope_receipt(foreign_call, epoch=EPOCH + 1)
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.authorize(foreign_call, foreign_receipt)
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_STALE)
        self.assertEqual(caller_instance.store.authorizations, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})

    def test_epoch_rotation_after_authorization_fails_closed(self):
        caller_instance = make_caller(epoch=EPOCH, state={"frozen": 1})
        call = make_call()
        auth = caller_instance.authorize(call, scope_for(call))
        snapshot = caller_instance.snapshot()
        snapshot["epoch"] = EPOCH + 1
        snapshot["rollback_epoch"] = EPOCH + 1
        rotated = m.ScopedToolCaller.from_snapshot(snapshot)
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            rotated.dispatch(auth)
        self.assertEqual(ctx.exception.reason, m.REASON_SCOPE_RECEIPT_STALE)
        self.assertEqual(rotated.store.effects, {})
        self.assertEqual(rotated.target.state, {"frozen": 1})
        self.assertEqual(rotated.target.log, [])
        self.assertEqual(rotated.rollback_receipts, {})

    def test_fabricated_capability_without_scope_record_fails_closed(self):
        caller_instance = make_caller()
        call = make_call()
        fabricated = real.Authorization(KEY, call, EPOCH, time.time() + 300)
        with self.assertRaises(m.ScopeReceiptRefusal) as ctx:
            caller_instance.dispatch(fabricated)
        self.assertEqual(ctx.exception.reason, m.REASON_MISSING_SCOPE_RECORD)
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})

    def test_bogus_dispatch_input_is_refused_by_the_real_gate(self):
        caller_instance = make_caller()
        for bogus in (None, {}, "auth", 7):
            with self.subTest(auth=bogus):
                with self.assertRaises(real.GateRefusal) as ctx:
                    caller_instance.dispatch(bogus)
                self.assertEqual(ctx.exception.code, "GATE_REFUSAL")
        self.assertEqual(caller_instance.store.effects, {})
        self.assertEqual(caller_instance.target.log, [])
        self.assertEqual(caller_instance.rollback_receipts, {})
        self.assertEqual(len(caller_instance.store.negative_receipts), 4)

    def test_non_mapping_and_hostile_calls_are_refused_before_scoping(self):
        for call in (None, [], (), "call", 42):
            with self.subTest(call=call):
                with self.assertRaises(real.SchemaViolation):
                    m.issue_scope_receipt(call, epoch=EPOCH)
        hostile = make_call()
        hostile["arguments"] = {"effects": [{"op": "set", "key": "a", "value": {1, 2}}]}
        with self.assertRaises(real.MalformedArguments):
            m.issue_scope_receipt(hostile, epoch=EPOCH)

    def test_distinct_keys_stay_isolated(self):
        caller_instance = make_caller()
        first = caller_instance.invoke(make_call(key=KEY), scope_for(make_call(key=KEY)))
        second_call = make_call(
            key=KEY2, effects=[{"op": "set", "key": "alpha", "value": 7}]
        )
        second = caller_instance.invoke(second_call, scope_for(second_call))
        self.assertNotEqual(
            first["receipt"]["receipt_sha256"], second["receipt"]["receipt_sha256"]
        )
        self.assertNotEqual(
            first["receipt"]["effect_id"], second["receipt"]["effect_id"]
        )
        self.assertEqual(len(caller_instance.store.effects), 2)
        self.assertEqual(caller_instance.target.state["alpha"], 7)
        self.assertEqual(m.replay_invariants(caller_instance.store), [])


class RepoInterfaceTests(unittest.TestCase):
    """Read-only anchors tying the candidate to the real repository."""

    def test_source_refs_and_schema_constants(self):
        self.assertEqual(m.SOURCE_REFS, ("PRODUCT:F03", "PRODUCT:F04"))
        self.assertEqual(
            m.SCHEMA, "v27.m03.scoped_tool_crash_rollback_replay_gate.v1"
        )
        self.assertEqual(
            m.SCOPE_RECEIPT_SCHEMA, "v27.m03.scoped_tool_scope_receipt.v1"
        )
        self.assertEqual(m.STATUS_ROLLED_BACK, "rolled_back")
        self.assertEqual(real.SCOPE, "M03->M04")

    def test_reuses_the_real_m03_caller_and_existing_m01_m03_gate(self):
        self.assertIs(m.caller, real)
        self.assertEqual(m.caller.__name__, "v27_m03_m04_scoped_tool_restart_rollback_schema_gate")
        self.assertTrue(
            m.m01_gate.SCHEMA.startswith("v27.m01.m03.rollback_receipt_replay_gate")
        )
        self.assertEqual(m.m01_gate.SOURCE_REFS, ("PRODUCT:F02",))
        # Real classes sit in this candidate's inheritance chain.
        self.assertTrue(issubclass(m.ScopeReceiptRefusal, real.GateRefusal))
        self.assertTrue(issubclass(m.RollbackObserved, real.DispatchFailed))

    def test_reference_integration_targets_are_present_read_only(self):
        for path in (M01_GATE, M01_REPLAY_TEST, M01_RECONCILE_TEST):
            with self.subTest(path=path.name):
                self.assertTrue(path.is_file(), f"missing reference: {path}")

    def test_module_is_stdlib_only_without_network_or_subprocess_surface(self):
        source = pathlib.Path(m.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "import socket",
            "urllib",
            "import requests",
            "subprocess",
            "http.client",
            "ftplib",
            "open(",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)
        self.assertIn("import copy", source)
        self.assertIn("import re", source)

    def test_this_test_file_contains_zero_skips(self):
        own_source = pathlib.Path(__file__).read_text(encoding="utf-8")
        # Concatenated so the literals cannot appear in this source file.
        forbidden_names = (
            "skip" + "Test",
            "skip" + "Unless",
            "skip" + "If",
            "@unittest." + "skip",
        )
        for forbidden in forbidden_names:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, own_source)


if __name__ == "__main__":
    unittest.main()
