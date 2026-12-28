"""Acceptance tests for the M03 -> M04 scoped tool restart/rollback/schema gate.

Dimensions matching the SFD acceptance exactly:

* N1 nominal   -- the chat.py tool dispatch caller replays an M03 -> M04
  scoped tool call after restart with the same idempotency key and observes
  one effect plus a byte-stable receipt (PRODUCT:F04).
* N2 nominal   -- schema-boundary validation rejects missing or extra
  required tool fields before M04 dispatch and records a negative receipt
  without mutating state (PRODUCT:F04, PRODUCT:F05).
* X1 negative  -- a restart between M03 authorization and M04 execution never
  duplicates side effects; a duplicate key returns the prior receipt or an
  explicit conflict (PRODUCT:F05).
* X2 negative  -- malformed arguments, stale authorization, or rollback after
  a partial M04 effect fail closed and leave no unrolled-back mutation; the
  regression checker fails on the ungated "current candidate" behaviour
  (PRODUCT:F06).
* B  boundary  -- idempotency-key / epoch / tool-name shapes, effect-count
  bounds, unknown keys, empty stores, non-mapping calls.
* A  adversarial -- tampered capabilities, tampered durable records,
  unserializable values, non-round-trippable values, epoch rotation, TTL
  expiry, fabricated authorizations.

Interfaces are matched against the real repository, inspected read-only:
``deploy/conversation/chat.py`` (idempotent ``submit`` lost-ack resend,
``receipt_stage`` before the effect append, ``reconcile_interrupted`` restart
recovery, chat.py ``valid_id`` = ``[a-f0-9]{32}`` reused as the idempotency
key shape).  The M04 tool surface is absent at base SHA ``8a341233b51d``, so
the module under test states the contract it must satisfy and provides the
in-memory DEV fixture for it.

Zero skips by design. DEV_CANDIDATE_ONLY: local fixture tests, not product
qualification.  No network, no secrets, no production mutation.
"""

import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m04_scoped_tool_restart_rollback_schema_gate as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAT_PY = REPO_ROOT / "deploy" / "conversation" / "chat.py"

EPOCH = 7
KEY = "0123456789abcdef0123456789abcdef"  # chat.py valid_id shape
KEY2 = "fedcba9876543210fedcba9876543210"


def make_call(key=KEY, epoch=EPOCH, tool="m04_write_state", effects="auto"):
    if effects == "auto":
        effects = [{"op": "set", "key": "alpha", "value": 1}]
    return {
        "scope": m.SCOPE,
        "tool": tool,
        "arguments": {"effects": effects},
        "idempotency_key": key,
        "epoch": epoch,
    }


def make_gate(state=None, epoch=EPOCH, ttl=300.0, clock=None, fail_after=None):
    store = m.GateStore()
    target = m.M04EffectTarget(state=state, fail_after=fail_after)
    gate = m.ScopedToolGate(store, target, epoch=epoch, ttl=ttl, clock=clock)
    return gate, store, target


def restart(store, target, epoch=EPOCH, ttl=300.0, clock=None):
    """Simulate a process restart: rebuild gate, store and target from snapshots."""
    gate = m.ScopedToolGate(
        m.GateStore.from_snapshot(store.snapshot()),
        m.M04EffectTarget.from_snapshot(target.snapshot()),
        epoch=epoch,
        ttl=ttl,
        clock=clock,
    )
    return gate, gate.store, gate.target


class NominalReplayTests(unittest.TestCase):
    """N1: replay after restart -> one effect, stable receipt (PRODUCT:F04)."""

    def test_replay_after_restart_yields_one_effect_and_stable_receipt(self):
        gate, store, target = make_gate()
        auth = gate.authorize(make_call())
        first = gate.dispatch(auth)
        self.assertEqual(first["status"], "applied")
        self.assertTrue(first["effect_id"].startswith("eff-"))
        self.assertEqual(len(target.log), 1)

        gate2, store2, target2 = restart(store, target)
        second = gate2.dispatch(gate2.authorization(KEY))
        third = gate2.dispatch(gate2.authorization(KEY))

        self.assertEqual(first, second)
        self.assertEqual(second, third)
        self.assertEqual(m.canonical_json(first), m.canonical_json(second))
        self.assertEqual(len(store2.effects), 1)
        self.assertEqual(len(store2.receipts), 1)
        self.assertEqual(target2.apply_count, 1)  # one M04 execution, ever
        self.assertEqual(len(target2.log), 1)
        self.assertEqual(store2.negative_receipts, [])
        self.assertEqual(target.log, target2.log)

    def test_replay_on_same_gate_returns_identical_receipt_without_new_effect(self):
        gate, store, target = make_gate()
        first = gate.dispatch(gate.authorize(make_call()))
        second = gate.dispatch(gate.authorize(make_call()))
        self.assertEqual(first, second)
        self.assertEqual(len(store.effects), 1)
        self.assertEqual(target.apply_count, 1)
        self.assertEqual(store.negative_receipts, [])

    def test_receipt_sha256_binds_the_canonical_payload(self):
        gate, _, _ = make_gate()
        receipt = gate.dispatch(gate.authorize(make_call()))
        payload = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
        self.assertEqual(
            receipt["receipt_sha256"], m.sha256_hex(m.canonical_json(payload))
        )

    def test_independent_fresh_instances_produce_an_identical_receipt(self):
        first_gate, _, _ = make_gate()
        second_gate, _, _ = make_gate()
        first = first_gate.dispatch(first_gate.authorize(make_call()))
        second = second_gate.dispatch(second_gate.authorize(make_call()))
        self.assertEqual(first, second)  # fully deterministic receipt + effect id

    def test_fresh_dispatch_applies_every_operation_and_reports_the_result(self):
        effects = [
            {"op": "set", "key": "alpha", "value": 1},
            {"op": "set", "key": "beta", "value": {"nested": [1, 2]}},
            {"op": "remove", "key": "alpha", "value": None},
        ]
        gate, store, target = make_gate(state={"kept": "yes"})
        receipt = gate.dispatch(gate.authorize(make_call(effects=effects)))
        self.assertEqual(receipt["result"]["operations"], 3)
        self.assertEqual(target.state, {"kept": "yes", "beta": {"nested": [1, 2]}})
        self.assertEqual(len(target.log), 3)
        self.assertEqual(sorted(store.effects), [KEY])
        self.assertEqual(store.negative_receipts, [])


class SchemaBoundaryTests(unittest.TestCase):
    """N2: schema gate rejects before dispatch, negative receipt, no mutation."""

    def test_missing_required_field_is_rejected_before_dispatch(self):
        gate, store, target = make_gate()
        for field in m.TOOL_CALL_FIELDS:
            call = make_call()
            del call[field]
            with self.subTest(missing=field):
                with self.assertRaises(m.SchemaViolation) as ctx:
                    gate.authorize(call)
                self.assertEqual(ctx.exception.code, "SCHEMA_INVALID")
                self.assertEqual(ctx.exception.receipt["status"], "rejected")
        self.assertEqual(store.authorizations, {})
        self.assertEqual(store.effects, {})
        self.assertEqual(target.state, {})
        self.assertEqual(target.log, [])
        self.assertEqual(len(store.negative_receipts), len(m.TOOL_CALL_FIELDS))
        for receipt in store.negative_receipts:
            self.assertEqual(receipt["status"], "rejected")
            self.assertEqual(receipt["code"], "SCHEMA_INVALID")

    def test_extra_required_field_is_rejected_before_dispatch(self):
        gate, store, target = make_gate()
        for extra in ("trace", "callback_url", "expires_at"):
            call = make_call()
            call[extra] = "unplanned"
            with self.subTest(extra=extra):
                with self.assertRaises(m.SchemaViolation) as ctx:
                    gate.authorize(call)
                self.assertIn(extra, str(ctx.exception))
        self.assertEqual(store.authorizations, {})
        self.assertEqual(store.effects, {})
        self.assertEqual(target.state, {})
        self.assertEqual(len(store.negative_receipts), 3)

    def test_negative_receipts_never_mutate_ledger_or_target(self):
        gate, store, target = make_gate(state={"frozen": 1})
        before = target.snapshot()
        for _ in range(4):
            call = make_call()
            del call["scope"]
            with self.assertRaises(m.GateRefusal):
                gate.authorize(call)
        self.assertEqual(target.snapshot(), before)
        self.assertEqual(store.authorizations, {})
        self.assertEqual(store.effects, {})
        self.assertEqual(store.receipts, {})
        self.assertEqual(len(store.negative_receipts), 4)
        self.assertEqual(
            {r["idempotency_key"] for r in store.negative_receipts}, {KEY}
        )

    def test_non_mapping_call_is_rejected(self):
        for call in (None, [], (), "call", 42):
            with self.subTest(call=call):
                with self.assertRaises(m.SchemaViolation):
                    m.validate_tool_call(call)

    def test_scope_must_be_the_m03_to_m04_scope(self):
        gate, store, target = make_gate()
        for scope in ("M03->M05", "m03->m04", "", None, 5):
            call = make_call()
            call["scope"] = scope
            with self.subTest(scope=scope):
                with self.assertRaises(m.SchemaViolation):
                    gate.authorize(call)
        self.assertEqual(store.authorizations, {})
        self.assertEqual(len(store.negative_receipts), 5)

    def test_epoch_inside_call_must_match_the_active_epoch(self):
        gate, store, target = make_gate()
        with self.assertRaises(m.StaleAuthorization) as ctx:
            gate.authorize(make_call(epoch=EPOCH + 1))
        self.assertEqual(ctx.exception.code, "AUTH_STALE")
        self.assertEqual(ctx.exception.receipt["status"], "stale")
        self.assertEqual(store.authorizations, {})
        self.assertEqual(store.effects, {})


class RestartNoDuplicateTests(unittest.TestCase):
    """X1: restart between authorization and execution -> exactly one effect."""

    def test_restart_between_authorization_and_execution_applies_exactly_once(self):
        gate, store, target = make_gate()
        gate.authorize(make_call())  # M03 authorization, no M04 effect yet
        self.assertEqual(store.effects, {})

        gate2, store2, target2 = restart(store, target)  # restart before dispatch
        first = gate2.dispatch(gate2.authorization(KEY))
        self.assertEqual(first["status"], "applied")
        self.assertEqual(len(store2.effects), 1)
        self.assertEqual(target2.apply_count, 1)

        gate3, store3, target3 = restart(store2, target2)
        second = gate3.dispatch(gate3.authorization(KEY))
        self.assertEqual(first, second)  # stable receipt, no second effect
        self.assertEqual(len(store3.effects), 1)
        self.assertEqual(target3.apply_count, 1)
        self.assertEqual(len(target3.log), 1)
        self.assertEqual(store3.negative_receipts, [])

    def test_duplicate_key_with_same_call_returns_the_prior_receipt(self):
        gate, store, target = make_gate()
        first = gate.dispatch(gate.authorize(make_call()))
        second = gate.dispatch(gate.authorize(make_call()))
        self.assertEqual(first, second)
        self.assertEqual(len(store.effects), 1)
        self.assertEqual(target.apply_count, 1)
        self.assertEqual(store.negative_receipts, [])
        self.assertEqual(m.dispatch_invariants(m.trace_from_store(store)), [])

    def test_duplicate_key_with_different_call_is_an_explicit_conflict(self):
        gate, store, target = make_gate()
        first = gate.dispatch(gate.authorize(make_call()))
        conflicting = make_call(
            effects=[{"op": "set", "key": "alpha", "value": 999}]
        )
        with self.assertRaises(m.DispatchConflict) as ctx:
            gate.authorize(conflicting)
        self.assertEqual(ctx.exception.code, "DUPLICATE_KEY_CONFLICT")
        self.assertEqual(ctx.exception.receipt["status"], "conflict")
        self.assertEqual(len(store.effects), 1)
        self.assertEqual(store.receipts[KEY], first)  # prior receipt untouched
        self.assertEqual(target.state, {"alpha": 1})
        self.assertEqual(
            store.negative_receipts[-1]["code"], "DUPLICATE_KEY_CONFLICT"
        )

    def test_conflict_before_the_first_effect_leaves_no_record_behind(self):
        gate, store, target = make_gate()
        gate.authorize(make_call())
        with self.assertRaises(m.DispatchConflict):
            gate.authorize(make_call(tool="m04_other_tool"))
        self.assertEqual(len(store.authorizations), 1)
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])
        self.assertEqual(len(store.negative_receipts), 1)


class FailClosedTests(unittest.TestCase):
    """X2: malformed/stale/rollback all fail closed with no residual mutation."""

    def test_malformed_arguments_fail_closed_before_m04_dispatch(self):
        cases = {
            "effects-not-list": {"effects": "alpha"},
            "effects-missing": {},
            "effects-empty": {"effects": []},
            "effects-too-many": {
                "effects": [
                    {"op": "set", "key": f"k{i}", "value": i} for i in range(17)
                ]
            },
            "effects-extra-field": {
                "effects": [{"op": "set", "key": "a", "value": 1}],
                "dry_run": True,
            },
            "unknown-op": {"effects": [{"op": "multiply", "key": "a", "value": 1}]},
            "effect-missing-value": {"effects": [{"op": "set", "key": "a"}]},
            "effect-not-dict": {"effects": ["set"]},
            "effect-extra-field": {
                "effects": [{"op": "set", "key": "a", "value": 1, "ttl": 5}]
            },
            "empty-effect-key": {"effects": [{"op": "set", "key": "", "value": 1}]},
            "unserializable-value": {
                "effects": [{"op": "set", "key": "a", "value": {1, 2}}]
            },
            "non-round-trippable-value": {
                "effects": [{"op": "set", "key": "a", "value": {1: "x"}}]
            },
        }
        for label, arguments in cases.items():
            gate, store, target = make_gate(state={"frozen": 1})
            call = make_call()
            call["arguments"] = arguments
            with self.subTest(case=label):
                with self.assertRaises(m.MalformedArguments) as ctx:
                    gate.authorize(call)
                self.assertEqual(ctx.exception.code, "ARGUMENTS_MALFORMED")
                self.assertEqual(ctx.exception.receipt["status"], "rejected")
                self.assertEqual(store.authorizations, {})
                self.assertEqual(store.effects, {})
                self.assertEqual(store.receipts, {})
                self.assertEqual(target.state, {"frozen": 1})
                self.assertEqual(target.log, [])
                self.assertEqual(len(store.negative_receipts), 1)

    def test_arguments_payload_must_be_an_object(self):
        gate, store, target = make_gate()
        for arguments in ([], "effects", None, 5, ()):
            call = make_call()
            call["arguments"] = arguments
            with self.subTest(arguments=arguments):
                with self.assertRaises(m.MalformedArguments):
                    gate.authorize(call)
        self.assertEqual(store.authorizations, {})
        self.assertEqual(len(store.negative_receipts), 5)

    def test_epoch_rotation_after_authorization_fails_closed(self):
        gate, store, target = make_gate()
        auth = gate.authorize(make_call())
        gate2, store2, target2 = restart(store, target, epoch=EPOCH + 1)
        with self.assertRaises(m.StaleAuthorization) as ctx:
            gate2.dispatch(gate2.authorization(auth.key))
        self.assertEqual(ctx.exception.receipt["status"], "stale")
        self.assertEqual(store2.effects, {})
        self.assertEqual(target2.state, {})
        self.assertEqual(target2.log, [])
        self.assertEqual(target2.apply_count, 0)
        self.assertEqual(store2.receipts, {})

    def test_expired_authorization_fails_closed(self):
        clock = [1000.0]
        gate, store, target = make_gate(ttl=300.0, clock=lambda: clock[0])
        auth = gate.authorize(make_call())
        clock[0] = 1301.0  # deadline was 1300.0
        with self.assertRaises(m.StaleAuthorization) as ctx:
            gate.dispatch(auth)
        self.assertEqual(ctx.exception.code, "AUTH_STALE")
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])
        self.assertEqual(store.negative_receipts[-1]["status"], "stale")

    def test_authorization_executes_within_its_deadline(self):
        clock = [1000.0]
        gate, store, target = make_gate(ttl=300.0, clock=lambda: clock[0])
        auth = gate.authorize(make_call())
        clock[0] = 1299.0
        receipt = gate.dispatch(auth)
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(len(store.effects), 1)

    def test_rollback_after_partial_effect_leaves_no_unrolled_back_mutation(self):
        gate, store, target = make_gate(
            state={"balance": 10}, fail_after=2
        )
        effects = [
            {"op": "set", "key": "balance", "value": 99},
            {"op": "set", "key": "holder", "value": "moved"},
            {"op": "set", "key": "note", "value": "complete"},
        ]
        auth = gate.authorize(make_call(effects=effects))
        before = target.snapshot()
        with self.assertRaises(m.DispatchFailed) as ctx:
            gate.dispatch(auth)
        self.assertEqual(ctx.exception.code, "EFFECT_FAILED")
        self.assertEqual(ctx.exception.receipt["status"], "rolled_back")
        # Fail closed: the partial effect was fully undone.
        self.assertEqual(target.snapshot(), before)
        self.assertEqual(target.state, {"balance": 10})
        self.assertEqual(target.log, [])
        self.assertEqual(store.effects, {})
        self.assertEqual(store.receipts, {})
        self.assertEqual(len(store.negative_receipts), 1)
        self.assertEqual(store.negative_receipts[-1]["status"], "rolled_back")
        self.assertEqual(store.authorizations[KEY]["status"], "authorized")

    def test_retry_after_rollback_applies_exactly_once(self):
        gate, store, target = make_gate(state={"balance": 10}, fail_after=2)
        effects = [
            {"op": "set", "key": "balance", "value": 99},
            {"op": "set", "key": "holder", "value": "moved"},
            {"op": "set", "key": "note", "value": "complete"},
        ]
        auth = gate.authorize(make_call(effects=effects))
        with self.assertRaises(m.DispatchFailed):
            gate.dispatch(auth)
        target.fail_after = None  # the transient M04 fault is gone
        receipt = gate.dispatch(auth)
        self.assertEqual(receipt["status"], "applied")
        self.assertEqual(target.state["balance"], 99)
        self.assertEqual(len(target.log), 3)
        self.assertEqual(len(store.effects), 1)
        # The retry replays stably from here on.
        self.assertEqual(gate.dispatch(auth), receipt)
        self.assertEqual(len(store.effects), 1)

    def test_fabricated_authorization_without_record_fails_closed(self):
        gate, store, target = make_gate()
        fabricated = m.Authorization(KEY, make_call(), EPOCH, time.time() + 300)
        with self.assertRaises(m.StaleAuthorization) as ctx:
            gate.dispatch(fabricated)
        self.assertEqual(ctx.exception.receipt["status"], "stale")
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])
        with self.assertRaises(m.StaleAuthorization):
            gate.authorization(KEY2)
        self.assertEqual(len(store.negative_receipts), 2)


class BoundaryTests(unittest.TestCase):
    """B: shapes and bounds of every schema-controlled field."""

    def test_idempotency_key_bounds(self):
        bad_keys = {
            "empty": "",
            "too-short": "0" * 31,
            "too-long": "0" * 33,
            "uppercase": "A" * 32,
            "non-hex": "z" * 32,
            "padded": " " + "0" * 31,
        }
        for label, key in bad_keys.items():
            with self.subTest(key=label):
                with self.assertRaises(m.SchemaViolation):
                    m.validate_tool_call(make_call(key=key))
        self.assertEqual(
            m.validate_tool_call(make_call(key=KEY))["idempotency_key"], KEY
        )
        self.assertEqual(
            m.validate_tool_call(make_call(key=KEY2))["idempotency_key"], KEY2
        )

    def test_epoch_bounds(self):
        for epoch in (-1, True, "1", 1.0, None):
            with self.subTest(epoch=epoch):
                with self.assertRaises(m.SchemaViolation):
                    m.validate_tool_call(make_call(epoch=epoch))
        gate, _, _ = make_gate(epoch=0)
        receipt = gate.dispatch(gate.authorize(make_call(epoch=0)))
        self.assertEqual(receipt["status"], "applied")

    def test_tool_name_bounds(self):
        bad_tools = ["", "UPPER", "tool-dash", "tool.dot", "9lead", "a" * 65]
        for tool in bad_tools:
            with self.subTest(tool=tool):
                with self.assertRaises(m.SchemaViolation):
                    m.validate_tool_call(make_call(tool=tool))
        m.validate_tool_call(make_call(tool="a"))
        m.validate_tool_call(make_call(tool="a" * 64))
        m.validate_tool_call(make_call(tool="m04_write_state"))

    def test_effects_count_bounds(self):
        with self.assertRaises(m.MalformedArguments):
            m.validate_tool_call(make_call(effects=[]))
        one = [{"op": "remove", "key": "only", "value": None}]
        m.validate_tool_call(make_call(effects=one))
        sixteen = [
            {"op": "set", "key": f"k{i}", "value": i} for i in range(16)
        ]
        m.validate_tool_call(make_call(effects=sixteen))
        seventeen = [
            {"op": "set", "key": f"k{i}", "value": i} for i in range(17)
        ]
        with self.assertRaises(m.MalformedArguments):
            m.validate_tool_call(make_call(effects=seventeen))

    def test_authorize_is_idempotent_for_an_identical_call(self):
        gate, store, target = make_gate()
        first = gate.authorize(make_call())
        second = gate.authorize(make_call())
        self.assertEqual(first.key, second.key)
        self.assertEqual(len(store.authorizations), 1)
        self.assertEqual(store.negative_receipts, [])
        self.assertEqual(store.effects, {})

    def test_dispatch_requires_a_capability_object(self):
        for bogus in (None, {}, "auth", 7):
            gate, store, target = make_gate()
            with self.subTest(auth=bogus):
                with self.assertRaises(m.GateRefusal) as ctx:
                    gate.dispatch(bogus)
                self.assertEqual(ctx.exception.code, "GATE_REFUSAL")
                self.assertEqual(len(store.negative_receipts), 1)
                self.assertEqual(store.effects, {})
                self.assertEqual(target.log, [])


class AdversarialTests(unittest.TestCase):
    """A: tampering and hostile inputs around the durable boundary."""

    def test_tampered_capability_after_execution_is_an_explicit_conflict(self):
        gate, store, target = make_gate()
        first = gate.dispatch(gate.authorize(make_call()))
        auth = gate.authorization(KEY)
        auth.call["arguments"]["effects"][0]["value"] = 999  # tamper in memory
        with self.assertRaises(m.AuthorizationTampered) as ctx:
            gate.dispatch(auth)
        self.assertEqual(ctx.exception.code, "AUTH_TAMPERED")
        self.assertEqual(ctx.exception.receipt["status"], "conflict")
        self.assertEqual(len(store.effects), 1)
        self.assertEqual(store.receipts[KEY], first)
        self.assertEqual(target.state, {"alpha": 1})
        self.assertEqual(target.apply_count, 1)

    def test_tampered_capability_before_execution_never_reaches_m04(self):
        gate, store, target = make_gate()
        auth = gate.authorize(make_call())
        auth.call = dict(auth.call, tool="m04_evil_tool")
        with self.assertRaises(m.AuthorizationTampered):
            gate.dispatch(auth)
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])
        self.assertEqual(store.negative_receipts[-1]["status"], "conflict")

    def test_tampered_durable_record_is_detected_on_reconstruction(self):
        gate, store, target = make_gate()
        gate.authorize(make_call())
        store.authorizations[KEY]["call"]["arguments"]["effects"][0][
            "value"
        ] = 666  # durable record no longer matches its stored hash
        with self.assertRaises(m.AuthorizationTampered):
            gate.authorization(KEY)
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])
        self.assertEqual(store.negative_receipts[-1]["code"], "AUTH_TAMPERED")

    def test_reconstructed_record_is_refused_when_dispatched(self):
        gate, store, target = make_gate()
        record = {"key": KEY, "epoch": EPOCH, "expires_at": time.time() + 300}
        store.authorizations[KEY] = record  # inconsistent: no call/hash
        with self.assertRaises(m.AuthorizationTampered):
            gate.authorization(KEY)
        with self.assertRaises(m.AuthorizationTampered):
            gate.dispatch(m.Authorization(KEY, make_call(), EPOCH, record["expires_at"]))
        self.assertEqual(store.effects, {})
        self.assertEqual(target.log, [])

    def test_nested_unserializable_value_is_refused(self):
        call = make_call(
            effects=[{"op": "set", "key": "a", "value": {"k": {1, 2}}}]
        )
        with self.assertRaises(m.MalformedArguments):
            m.validate_tool_call(call)

    def test_non_string_dict_keys_in_value_do_not_round_trip(self):
        call = make_call(effects=[{"op": "set", "key": "a", "value": {1: "x"}}])
        with self.assertRaises(m.MalformedArguments) as ctx:
            m.validate_tool_call(call)
        self.assertIn("round-trip", str(ctx.exception))

    def test_boolean_epoch_is_not_an_epoch(self):
        call = make_call()
        call["epoch"] = True
        with self.assertRaises(m.SchemaViolation):
            m.validate_tool_call(call)

    def test_distinct_keys_stay_isolated_from_each_other(self):
        gate, store, target = make_gate()
        first = gate.dispatch(gate.authorize(make_call(key=KEY)))
        second = gate.dispatch(
            gate.authorize(
                make_call(
                    key=KEY2,
                    effects=[{"op": "set", "key": "alpha", "value": 7}],
                )
            )
        )
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertNotEqual(first["effect_id"], second["effect_id"])
        self.assertEqual(len(store.effects), 2)
        self.assertEqual(target.log[1]["value"], 7)
        self.assertEqual(m.dispatch_invariants(m.trace_from_store(store)), [])


class RegressionDiscriminationTests(unittest.TestCase):
    """X2: the regression checker must fail an ungated "current candidate"."""

    @staticmethod
    def naive_candidate_dispatch(target, call):
        """The ungated behaviour: re-runs the effect and mints a fresh receipt."""
        result = target.apply(call)
        return {
            "status": "applied",
            "idempotency_key": call["idempotency_key"],
            "effect_id": f"eff-naive-{target.apply_count}",
            "result": result,
            "receipt_sha256": m.sha256_hex(m.canonical_json({"n": target.apply_count})),
        }

    def test_naive_candidate_trace_violates_every_invariant(self):
        target = m.M04EffectTarget()
        call = make_call()
        first = self.naive_candidate_dispatch(target, call)
        second = self.naive_candidate_dispatch(target, call)  # restart replay
        trace = [
            {
                "event": "effect",
                "idempotency_key": KEY,
                "effect_id": first["effect_id"],
            },
            {
                "event": "receipt",
                "idempotency_key": KEY,
                "receipt_sha256": first["receipt_sha256"],
                "status": "applied",
            },
            {
                "event": "effect",
                "idempotency_key": KEY,
                "effect_id": second["effect_id"],
            },
            {
                "event": "receipt",
                "idempotency_key": KEY,
                "receipt_sha256": second["receipt_sha256"],
                "status": "applied",
            },
            # A lost effect ledger leaving a receipt behind (restart gap).
            {
                "event": "receipt",
                "idempotency_key": KEY2,
                "receipt_sha256": "c" * 64,
                "status": "applied",
            },
        ]
        violations = m.dispatch_invariants(trace)
        self.assertIn(f"duplicate-side-effect:{KEY}", violations)
        self.assertIn(f"unstable-receipt:{KEY}", violations)
        self.assertIn(f"receipt-without-effect:{KEY2}", violations)
        self.assertEqual(target.apply_count, 2)  # the side effect really doubled

    def test_gated_dispatch_trace_is_contract_clean(self):
        gate, store, target = make_gate()
        gate.authorize(make_call())
        first = gate.dispatch(gate.authorization(KEY))
        gate2, store2, target2 = restart(store, target)
        second = gate2.dispatch(gate2.authorization(KEY))
        self.assertEqual(first, second)
        self.assertEqual(m.dispatch_invariants(m.trace_from_store(store2)), [])
        self.assertEqual(len(store2.effects), 1)

    def test_malformed_trace_entries_are_flagged(self):
        violations = m.dispatch_invariants(
            ["junk", {"event": "receipt"}, {"event": "effect", "idempotency_key": None}]
        )
        self.assertIn("malformed-trace-event", violations)
        self.assertIn("trace-event-without-idempotency-key", violations)


class RepoInterfaceTests(unittest.TestCase):
    """Read-only anchors tying the gate to the real chat.py caller."""

    def test_chat_py_admits_each_idempotency_key_once_and_stages_before_effect(self):
        source = CHAT_PY.read_text(encoding="utf-8")
        for anchor in (
            "Identifiant déjà utilisé",  # lost-ack resend is acknowledged as-is
            "receipt_stage",  # receipt durably staged before the side effect
            "reconcile_interrupted",  # restart recovery completes bookkeeping
            "one_pending",  # unique index: one live turn per thread
            "PRAGMA synchronous=FULL",  # durable commit for the staged receipt
        ):
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, source)
        # The idempotency key reuses chat.py's valid_id shape exactly.
        self.assertIn("def valid_id", source)
        self.assertIn("[a-f0-9]{32}", source)
        self.assertTrue(m.validate_tool_call(make_call(key="0" * 32)))

    def test_module_is_stdlib_only_with_no_network_or_subprocess_surface(self):
        source = pathlib.Path(m.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "import socket",
            "urllib",
            "import requests",
            "subprocess",
            "http.client",
            "ftplib",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)
        self.assertEqual(m.SCHEMA_GATE_VERSION, "v27.m03.m04.scoped-tool.v1")
        self.assertEqual(m.TOOL_CALL_FIELDS, ("scope", "tool", "arguments", "idempotency_key", "epoch"))


if __name__ == "__main__":
    unittest.main()
