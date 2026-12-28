"""Regression, boundary and adversarial tests for the M01 rollback -> M03
scoped tool resume gate (M03, PRODUCT:F02 / PRODUCT:F03).

Nominal acceptance covered:
* the chat.py-style caller runs a scoped tool result through
  ``candidate_next/m01/release_inventory.py`` (real ``build_inventory``) and the
  M03 resume gate; after rollback the result is rejected *before* replay;
* the regression preserves pre-rollback resume and asserts the post-rollback
  revocation receipt with no tool side effect.

Negative acceptance covered:
* stale M02 grounding provenance from before the rollback cannot be reused by
  M03 -- the expected-failure test fails if resume ever succeeds;
* a missing or mismatched rollback receipt fails closed, never emits a success
  receipt and never replays the scoped tool call.
"""
import copy
import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(1, str(pathlib.Path(__file__).resolve().parents[1] / "m01"))

import release_inventory
import v27_m01_m03_rollback_grounding_revocation as gate

# ---------------------------------------------------------- real inventory --

FILE_A = b"scoped tool artifact v27 m03\n"
FILE_B = b'{"grounding":"m02"}\n'
MANIFEST = {
    "source_version": "v27.0.0-m03",
    "files": [
        {
            "path": "scoped/tool.py",
            "sha256": hashlib.sha256(FILE_A).hexdigest(),
            "size": len(FILE_A),
            "containment": "package-contained",
            "content": FILE_A,
        },
        {
            "path": "refs/grounding.json",
            "sha256": hashlib.sha256(FILE_B).hexdigest(),
            "size": len(FILE_B),
            "containment": "external-ref",
            "content": FILE_B,
        },
    ],
}
INVENTORY = release_inventory.build_inventory(MANIFEST)
INV_SHA = INVENTORY["inventory_sha256"]
SCOPE = "turn-42/scoped-tool-7"


def scoped_result(epoch=3, **overrides):
    """A scoped tool result grounded by M02 at the given grounding epoch."""
    result = {
        "scope_id": SCOPE,
        "tool_id": "scoped_tool",
        "call_id": "call-7",
        "grounding": {
            "role": "M02",
            "epoch": epoch,
            "source_refs": ["PRODUCT:F02", "PRODUCT:F03"],
            "content": "grounded decision output",
        },
    }
    result.update(overrides)
    return result


def rollback_receipt(**overrides):
    """A valid M01 rollback receipt bound to the real release inventory."""
    args = {
        "epoch": 5,
        "inventory_sha256": INV_SHA,
        "scope_id": SCOPE,
        "revoked_grounding_epoch": 5,
    }
    args.update(overrides)
    return gate.make_rollback_receipt(**args)


def resume(result, receipt, rollback_epoch=0, inv=INV_SHA, execute=None):
    return gate.resume_scoped_tool_result(
        result,
        receipt,
        rollback_epoch=rollback_epoch,
        inventory_sha256=inv,
        execute=execute,
    )


class Recorder:
    """Stands in for the scoped tool call: counts actual replays/side effects."""

    def __init__(self):
        self.calls = []

    def __call__(self, result):
        self.calls.append(result)


# ------------------------------------------------- pre-rollback (nominal) ---

class TestPreRollbackResume(unittest.TestCase):
    """Regression: resume keeps working before any rollback happened."""

    def test_pre_rollback_resume_allowed(self):
        result = resume(scoped_result(), None, rollback_epoch=0)
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["side_effect"], gate.SIDE_EFFECT_PERMITTED)

    def test_pre_rollback_replay_runs_exactly_once(self):
        rec = Recorder()
        payload = scoped_result()
        result = resume(payload, None, rollback_epoch=0, execute=rec)
        self.assertEqual(result["executed"], True)
        self.assertEqual(len(rec.calls), 1)
        self.assertIs(rec.calls[0], payload)

    def test_pre_rollback_without_execute_is_allowed(self):
        result = resume(scoped_result(), None, rollback_epoch=0)
        self.assertEqual(result["executed"], False)
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)

    def test_pre_rollback_deterministic(self):
        first = resume(scoped_result(), None, rollback_epoch=0)
        second = resume(scoped_result(), None, rollback_epoch=0)
        self.assertEqual(first, second)

    def test_pre_rollback_resume_requires_valid_inventory(self):
        result = resume(scoped_result(), None, rollback_epoch=0, inv="not-a-digest")
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_INVALID_INVENTORY_SHA256, result["reasons"])

    def test_regression_preserves_resume_then_revokes(self):
        """The core regression: pre-rollback resume is preserved, post-rollback
        the very same result yields a revocation receipt and *no* second tool
        side effect."""
        rec = Recorder()
        result = scoped_result(epoch=3)
        pre = resume(result, None, rollback_epoch=0, execute=rec)
        self.assertEqual(pre["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(pre["receipt"]["success"], True)
        self.assertEqual(len(rec.calls), 1)

        post = resume(result, rollback_receipt(), rollback_epoch=5, execute=rec)
        self.assertEqual(post["verdict"], gate.VERDICT_DENY)
        self.assertEqual(post["receipt"]["kind"], gate.KIND_GROUNDING_REVOCATION)
        self.assertEqual(post["receipt"]["success"], False)
        self.assertEqual(post["side_effect"], gate.SIDE_EFFECT_BLOCKED)
        self.assertEqual(len(rec.calls), 1)  # rejected before replay


# ------------------------------------------- post-rollback revocation (OK) ---

class TestPostRollbackRevocation(unittest.TestCase):
    """Nominal acceptance: after rollback, stale results are rejected."""

    def test_rejected_before_replay(self):
        rec = Recorder()
        result = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5, execute=rec)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertEqual(rec.calls, [])
        self.assertEqual(result["executed"], False)

    def test_revocation_receipt_emitted(self):
        result = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        receipt = result["receipt"]
        self.assertEqual(receipt["kind"], gate.KIND_GROUNDING_REVOCATION)
        self.assertEqual(receipt["status"], gate.STATUS_REVOKED)
        self.assertEqual(receipt["success"], False)
        self.assertEqual(receipt["reason"], gate.REASON_STALE_GROUNDING_PROVENANCE)
        self.assertTrue(receipt["m02_grounding_revoked"])
        self.assertEqual(receipt["grounding_epoch"], 3)
        self.assertEqual(receipt["revoked_grounding_epoch"], 5)
        self.assertEqual(receipt["rollback_epoch"], 5)
        self.assertEqual(receipt["scope_id"], SCOPE)
        self.assertRegex(receipt["grounding_sha256"], r"^[0-9a-f]{64}$")

    def test_no_success_receipt_emitted(self):
        result = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        self.assertNotEqual(result["receipt"]["kind"], gate.KIND_RESUME_AUTHORIZATION)
        self.assertNotEqual(result["receipt"]["status"], gate.STATUS_ACCEPTED)
        self.assertFalse(result["receipt"]["success"])

    def test_expected_failing_test_fails_if_resume_succeeds(self):
        """Expected-failure control: if resume ever succeeds here, these
        assertions fail and the test errors out."""
        result = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        self.assertNotEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertFalse(result["receipt"]["success"])
        self.assertEqual(result["reasons"], [gate.REASON_STALE_GROUNDING_PROVENANCE])

    def test_result_fields_report_state(self):
        result = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        self.assertEqual(result["schema"], gate.SCHEMA)
        self.assertEqual(result["scope_id"], SCOPE)
        self.assertEqual(result["inventory_sha256"], INV_SHA)
        self.assertEqual(result["rollback_epoch"], 5)
        self.assertEqual(result["grounding_epoch"], 3)
        self.assertEqual(result["revoked_grounding_epoch"], 5)
        self.assertEqual(
            result["source_refs"], ["PRODUCT:F02", "PRODUCT:F03"]
        )

    def test_post_rollback_inputs_not_mutated(self):
        result = scoped_result(3)
        receipt = rollback_receipt()
        snap_result = copy.deepcopy(result)
        snap_receipt = copy.deepcopy(receipt)
        resume(result, receipt, rollback_epoch=5)
        self.assertEqual(result, snap_result)
        self.assertEqual(receipt, snap_receipt)


# --------------------------------------------- freshness boundary checks ---

class TestGroundingFreshnessBoundaries(unittest.TestCase):
    def receipt_for(self, revoked, epoch=9):
        return rollback_receipt(epoch=epoch, revoked_grounding_epoch=revoked)

    def test_grounding_eq_revoked_denied(self):
        result = resume(scoped_result(5), self.receipt_for(5), rollback_epoch=9)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_STALE_GROUNDING_PROVENANCE, result["reasons"])

    def test_grounding_below_revoked_denied(self):
        result = resume(scoped_result(4), self.receipt_for(5), rollback_epoch=9)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)

    def test_grounding_revoked_plus_one_allowed(self):
        result = resume(scoped_result(6), self.receipt_for(5), rollback_epoch=9)
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(result["receipt"]["success"], True)

    def test_fresh_grounding_replay_side_effect_allowed(self):
        rec = Recorder()
        result = resume(
            scoped_result(6), self.receipt_for(5), rollback_epoch=9, execute=rec
        )
        self.assertEqual(result["side_effect"], gate.SIDE_EFFECT_PERMITTED)
        self.assertEqual(len(rec.calls), 1)

    def test_revoked_zero_denies_epoch_zero(self):
        result = resume(
            scoped_result(0), self.revoked_zero(), rollback_epoch=3
        )
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)

    def test_revoked_zero_allows_epoch_one(self):
        result = resume(
            scoped_result(1), self.revoked_zero(), rollback_epoch=3
        )
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)

    def revoked_zero(self):
        return rollback_receipt(epoch=3, revoked_grounding_epoch=0)

    def test_stale_content_change_does_not_resurrect(self):
        """A rewritten payload at the same stale epoch stays revoked."""
        stale = scoped_result(3)
        stale["grounding"]["content"] = "attacker rewritten payload"
        result = resume(stale, rollback_receipt(), rollback_epoch=5)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertEqual(result["reasons"], [gate.REASON_STALE_GROUNDING_PROVENANCE])

    def test_stale_denial_never_calls_execute(self):
        rec = Recorder()
        resume(scoped_result(3), rollback_receipt(), rollback_epoch=5, execute=rec)
        self.assertEqual(rec.calls, [])


# --------------------------- missing / mismatched receipt fails closed (neg) ---

class TestMissingOrMismatchedReceiptFailClosed(unittest.TestCase):
    def assertFailClosed(self, result):
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertEqual(result["side_effect"], gate.SIDE_EFFECT_BLOCKED)
        self.assertEqual(result["executed"], False)
        self.assertEqual(result["receipt"]["success"], False)
        self.assertEqual(result["receipt"]["kind"], gate.KIND_FAIL_CLOSED)
        self.assertEqual(result["receipt"]["status"], gate.STATUS_FAIL_CLOSED)
        self.assertNotEqual(result["receipt"]["kind"], gate.KIND_RESUME_AUTHORIZATION)

    def test_missing_receipt_fails_closed(self):
        rec = Recorder()
        result = resume(scoped_result(6), None, rollback_epoch=3, execute=rec)
        self.assertIn(gate.REASON_MISSING_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)
        self.assertEqual(rec.calls, [])

    def test_missing_receipt_never_replays_even_with_fresh_grounding(self):
        rec = Recorder()
        result = resume(scoped_result(6), None, rollback_epoch=3, execute=rec)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertEqual(rec.calls, [])

    def test_receipt_bound_to_other_inventory(self):
        other = rollback_receipt(inventory_sha256="b" * 64)
        result = resume(scoped_result(6), other, rollback_epoch=5)
        self.assertIn(gate.REASON_INVENTORY_SHA_MISMATCH, result["reasons"])
        self.assertIn(gate.REASON_BIND_MISMATCH, result["reasons"])
        self.assertFailClosed(result)

    def test_tampered_receipt_cannot_widen_revocation(self):
        receipt = rollback_receipt()
        receipt["revoked_grounding_epoch"] = 99
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_BIND_MISMATCH, result["reasons"])
        self.assertFailClosed(result)

    def test_tampered_receipt_cannot_narrow_revocation(self):
        receipt = rollback_receipt()
        receipt["revoked_grounding_epoch"] = 0
        result = resume(scoped_result(0), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_BIND_MISMATCH, result["reasons"])
        self.assertFailClosed(result)

    def test_missing_bind(self):
        receipt = rollback_receipt()
        del receipt["bind_sha256"]
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_MISSING_BIND, result["reasons"])
        self.assertFailClosed(result)

    def test_garbage_bind_value(self):
        receipt = rollback_receipt()
        receipt["bind_sha256"] = "z" * 64
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_BIND_MISMATCH, result["reasons"])
        self.assertFailClosed(result)

    def test_receipt_epoch_mismatch(self):
        receipt = rollback_receipt(epoch=4)
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertEqual(result["reasons"], [gate.REASON_ROLLBACK_EPOCH_MISMATCH])
        self.assertFailClosed(result)

    def test_scope_mismatch(self):
        receipt = rollback_receipt(scope_id="turn-42/scoped-tool-OTHER")
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertEqual(result["reasons"], [gate.REASON_SCOPE_MISMATCH])
        self.assertFailClosed(result)

    def test_receipt_for_other_scope_cannot_resume_this_scope(self):
        receipt = rollback_receipt(scope_id="turn-42/scoped-tool-OTHER")
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertNotEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertFailClosed(result)

    def test_non_mapping_receipt(self):
        result = resume(scoped_result(6), "yes", rollback_epoch=5)
        self.assertEqual(result["reasons"], [gate.REASON_INVALID_ROLLBACK_RECEIPT])
        self.assertFailClosed(result)

    def test_kind_impostor_receipt(self):
        receipt = rollback_receipt()
        receipt["kind"] = "m03_resume_authorization"
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)

    def test_role_impostor_receipt(self):
        receipt = rollback_receipt()
        receipt["role"] = "M02"
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)

    def test_boolean_receipt_epoch(self):
        receipt = rollback_receipt()
        receipt["epoch"] = True
        result = resume(scoped_result(6), receipt, rollback_epoch=True)
        # boolean rollback epoch already fails closed
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, result["reasons"])
        self.assertFailClosed(result)

    def test_boolean_receipt_epoch_field(self):
        receipt = rollback_receipt()
        receipt["epoch"] = True
        receipt["bind_sha256"] = gate.compute_bind(
            gate.receipt_content_digest(receipt), INV_SHA
        )
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)

    def test_non_integer_revoked_epoch_in_receipt(self):
        receipt = rollback_receipt()
        receipt["revoked_grounding_epoch"] = "5"
        receipt["bind_sha256"] = gate.compute_bind(
            gate.receipt_content_digest(receipt), INV_SHA
        )
        result = resume(scoped_result(6), receipt, rollback_epoch=5)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)

    def test_unexpected_receipt_pre_rollback(self):
        rec = Recorder()
        result = resume(scoped_result(6), rollback_receipt(), rollback_epoch=0, execute=rec)
        self.assertIn(gate.REASON_UNEXPECTED_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)
        self.assertEqual(rec.calls, [])

    def test_revocation_receipt_cannot_act_as_rollback_receipt(self):
        """The denial artifact itself must never be replayable as authority."""
        denied = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        forged = dict(denied["receipt"])
        result = resume(scoped_result(6), forged, rollback_epoch=5)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_RECEIPT, result["reasons"])
        self.assertFailClosed(result)

    def test_all_mismatch_paths_block_execute(self):
        cases = [
            (None, 3),
            (rollback_receipt(epoch=4), 5),
            (rollback_receipt(scope_id="elsewhere"), 5),
            (rollback_receipt(inventory_sha256="c" * 64), 5),
            ("junk", 5),
            (rollback_receipt(), 0),
        ]
        for receipt, epoch in cases:
            with self.subTest(receipt_kind=type(receipt).__name__, epoch=epoch):
                rec = Recorder()
                result = resume(scoped_result(6), receipt, rollback_epoch=epoch, execute=rec)
                self.assertEqual(result["verdict"], gate.VERDICT_DENY)
                self.assertEqual(rec.calls, [])
                self.assertFalse(result["receipt"]["success"])


# --------------------------------------------- invalid input fail closed ---

class TestInvalidInputsFailClosed(unittest.TestCase):
    def assertFailClosed(self, result, reason):
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(reason, result["reasons"])
        self.assertEqual(result["side_effect"], gate.SIDE_EFFECT_BLOCKED)
        self.assertEqual(result["receipt"]["success"], False)
        self.assertNotEqual(result["receipt"]["kind"], gate.KIND_RESUME_AUTHORIZATION)

    def test_invalid_inventory_sha256(self):
        for bad in ("xyz", "A" * 64, "", None, 123, True, b"a" * 32):
            with self.subTest(value=bad):
                rec = Recorder()
                result = resume(scoped_result(), None, rollback_epoch=0, inv=bad, execute=rec)
                self.assertFailClosed(result, gate.REASON_INVALID_INVENTORY_SHA256)
                self.assertEqual(rec.calls, [])

    def test_invalid_rollback_epoch(self):
        for bad in (-1, 1.5, True, "5", None, [5]):
            with self.subTest(value=bad):
                rec = Recorder()
                result = resume(scoped_result(), None, rollback_epoch=bad, execute=rec)
                self.assertFailClosed(result, gate.REASON_INVALID_ROLLBACK_EPOCH)
                self.assertEqual(rec.calls, [])

    def test_invalid_scoped_result(self):
        for bad in (None, "result", [], 42):
            with self.subTest(value=bad):
                result = resume(bad, None, rollback_epoch=0)
                self.assertFailClosed(result, gate.REASON_INVALID_SCOPED_RESULT)

    def test_scope_id_missing(self):
        result = resume(scoped_result(scope_id=""), None, rollback_epoch=0)
        self.assertFailClosed(result, gate.REASON_INVALID_SCOPED_RESULT)

    def test_missing_grounding(self):
        result = resume({"scope_id": SCOPE}, None, rollback_epoch=0)
        self.assertFailClosed(result, gate.REASON_MISSING_GROUNDING)

    def test_grounding_not_a_mapping(self):
        result = resume({"scope_id": SCOPE, "grounding": []}, None, rollback_epoch=0)
        self.assertFailClosed(result, gate.REASON_INVALID_GROUNDING)

    def test_grounding_epoch_missing(self):
        result = resume(
            {"scope_id": SCOPE, "grounding": {"epoch": None, "source_refs": ["r"]}},
            None,
            rollback_epoch=0,
        )
        self.assertFailClosed(result, gate.REASON_INVALID_GROUNDING)

    def test_grounding_epoch_bool_negative_float(self):
        for bad in (True, -1, 2.5):
            with self.subTest(value=bad):
                result = resume(
                    {
                        "scope_id": SCOPE,
                        "grounding": {"epoch": bad, "source_refs": ["r"]},
                    },
                    None,
                    rollback_epoch=0,
                )
                self.assertFailClosed(result, gate.REASON_INVALID_GROUNDING)

    def test_missing_source_refs(self):
        result = resume(
            {"scope_id": SCOPE, "grounding": {"epoch": 3, "source_refs": []}},
            None,
            rollback_epoch=0,
        )
        self.assertFailClosed(result, gate.REASON_MISSING_SOURCE_REFS)

    def test_missing_source_refs_key(self):
        result = resume(
            {"scope_id": SCOPE, "grounding": {"epoch": 3}},
            None,
            rollback_epoch=0,
        )
        self.assertFailClosed(result, gate.REASON_MISSING_SOURCE_REFS)

    def test_fail_closed_receipt_carries_reasons(self):
        result = resume(scoped_result(), None, rollback_epoch=0, inv="xyz")
        self.assertEqual(result["receipt"]["reasons"], result["reasons"])
        self.assertEqual(result["receipt"]["inventory_sha256"], "xyz")
        self.assertEqual(result["receipt"]["rollback_epoch"], 0)


# --------------------------------- chat.py caller + release_inventory path ---

class TestCallerPipelineIntegration(unittest.TestCase):
    """Nominal acceptance #1: caller runs the scoped result through the real
    ``release_inventory`` builder, then the M03 resume gate."""

    def test_inventory_binding_matches_release_inventory(self):
        self.assertEqual(gate.inventory_binding_sha256(INVENTORY), INV_SHA)
        self.assertEqual(release_inventory.inventory_hash(INVENTORY), INV_SHA)
        self.assertEqual(
            gate.inventory_binding_sha256(INVENTORY),
            release_inventory.inventory_hash(INVENTORY),
        )

    def test_pipeline_pre_rollback_allow_and_replay(self):
        rec = Recorder()
        result = gate.resume_from_inventory(
            scoped_result(3), INVENTORY, None, rollback_epoch=0, execute=rec
        )
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(result["receipt"]["kind"], gate.KIND_RESUME_AUTHORIZATION)
        self.assertEqual(len(rec.calls), 1)

    def test_pipeline_post_rollback_rejected_before_replay(self):
        rec = Recorder()
        result = gate.resume_from_inventory(
            scoped_result(3),
            INVENTORY,
            rollback_receipt(),
            rollback_epoch=5,
            execute=rec,
        )
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertEqual(result["receipt"]["kind"], gate.KIND_GROUNDING_REVOCATION)
        self.assertEqual(result["receipt"]["success"], False)
        self.assertEqual(rec.calls, [])

    def test_pipeline_post_rollback_fresh_grounding_resumes(self):
        rec = Recorder()
        result = gate.resume_from_inventory(
            scoped_result(6),
            INVENTORY,
            rollback_receipt(revoked_grounding_epoch=3),
            rollback_epoch=5,
            execute=rec,
        )
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(len(rec.calls), 1)

    def test_pipeline_missing_receipt_fails_closed(self):
        rec = Recorder()
        result = gate.resume_from_inventory(
            scoped_result(6), INVENTORY, None, rollback_epoch=5, execute=rec
        )
        self.assertIn(gate.REASON_MISSING_ROLLBACK_RECEIPT, result["reasons"])
        self.assertEqual(result["receipt"]["success"], False)
        self.assertEqual(rec.calls, [])

    def test_tampered_inventory_payload_fails_closed(self):
        tampered = copy.deepcopy(INVENTORY)
        tampered["source_version"] = "v27.0.0-forged"
        result = gate.resume_from_inventory(
            scoped_result(6), tampered, rollback_receipt(), rollback_epoch=5
        )
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_INVENTORY_BINDING_MISMATCH, result["reasons"])
        self.assertEqual(result["receipt"]["success"], False)

    def test_inventory_missing_hash_fails_closed(self):
        broken = copy.deepcopy(INVENTORY)
        del broken["inventory_sha256"]
        result = gate.resume_from_inventory(
            scoped_result(6), broken, rollback_receipt(), rollback_epoch=5
        )
        self.assertFailClosedInventory(result)

    def test_inventory_not_a_mapping_fails_closed(self):
        result = gate.resume_from_inventory(scoped_result(6), None, None, rollback_epoch=5)
        self.assertFailClosedInventory(result)

    def test_inventory_without_payload_keys_fails_closed(self):
        result = gate.resume_from_inventory(
            scoped_result(6), {"inventory_sha256": INV_SHA}, None, rollback_epoch=5
        )
        self.assertIn(gate.REASON_INVENTORY_BINDING_MISMATCH, result["reasons"])
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)

    def assertFailClosedInventory(self, result):
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_INVALID_INVENTORY_SHA256, result["reasons"])
        self.assertEqual(result["receipt"]["success"], False)
        self.assertNotEqual(result["receipt"]["kind"], gate.KIND_RESUME_AUTHORIZATION)

    def test_pipeline_does_not_mutate_inventory(self):
        snapshot = copy.deepcopy(INVENTORY)
        gate.resume_from_inventory(
            scoped_result(3), INVENTORY, rollback_receipt(), rollback_epoch=5
        )
        self.assertEqual(INVENTORY, snapshot)


# ------------------------------------------------- receipt construction -----

class TestRollbackReceiptConstruction(unittest.TestCase):
    def test_round_trip_bind(self):
        receipt = rollback_receipt()
        self.assertEqual(
            receipt["bind_sha256"],
            gate.compute_bind(gate.receipt_content_digest(receipt), INV_SHA),
        )

    def test_bind_depends_on_inventory(self):
        a = rollback_receipt()
        b = rollback_receipt(inventory_sha256="d" * 64)
        self.assertNotEqual(a["bind_sha256"], b["bind_sha256"])

    def test_bind_scheme_matches_m01_formula(self):
        receipt = rollback_receipt()
        content = gate.receipt_content_digest(receipt)
        expected = hashlib.sha256(f"{content}:{INV_SHA}".encode("utf-8")).hexdigest()
        self.assertEqual(receipt["bind_sha256"], expected)

    def test_receipt_fields(self):
        receipt = rollback_receipt(epoch=7, revoked_grounding_epoch=3)
        self.assertEqual(receipt["schema"], gate.ROLLBACK_RECEIPT_SCHEMA)
        self.assertEqual(receipt["kind"], gate.KIND_ROLLBACK_RECEIPT)
        self.assertEqual(receipt["role"], "M01")
        self.assertEqual(receipt["task_id"], "B29-M01-ROLLBACK-CANDIDATE")
        self.assertEqual(receipt["scope_id"], SCOPE)
        self.assertEqual(receipt["epoch"], 7)
        self.assertEqual(receipt["revoked_grounding_epoch"], 3)
        self.assertEqual(receipt["inventory_sha256"], INV_SHA)
        self.assertRegex(receipt["bind_sha256"], r"^[0-9a-f]{64}$")

    def test_valid_receipts_accepted_by_validator(self):
        receipt = rollback_receipt(epoch=5)
        self.assertEqual(
            gate.validate_rollback_receipt(
                receipt, rollback_epoch=5, scope_id=SCOPE, inventory_sha256=INV_SHA
            ),
            [],
        )

    def test_invalid_construction_arguments_raise(self):
        cases = [
            {"epoch": 0},
            {"epoch": -1},
            {"epoch": True},
            {"epoch": 2.5},
            {"inventory_sha256": "zz"},
            {"inventory_sha256": None},
            {"scope_id": ""},
            {"scope_id": None},
            {"revoked_grounding_epoch": -1},
            {"revoked_grounding_epoch": True},
            {"task_id": ""},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                args = {
                    "epoch": 5,
                    "inventory_sha256": INV_SHA,
                    "scope_id": SCOPE,
                    "revoked_grounding_epoch": 5,
                }
                args.update(overrides)
                with self.assertRaises(gate.GroundingRefusal):
                    gate.make_rollback_receipt(**args)

    def test_validate_rejects_non_mapping(self):
        reasons = gate.validate_rollback_receipt(
            None, rollback_epoch=5, scope_id=SCOPE, inventory_sha256=INV_SHA
        )
        self.assertEqual(reasons, [gate.REASON_INVALID_ROLLBACK_RECEIPT])


# --------------------------------------------- hooks, schema, determinism ---

class TestHooksSchemaAndDeterminism(unittest.TestCase):
    def test_hook_true_pre_rollback(self):
        self.assertTrue(
            gate.resume_hook(scoped_result(3), None, rollback_epoch=0, inventory_sha256=INV_SHA)
        )

    def test_hook_false_after_rollback(self):
        self.assertFalse(
            gate.resume_hook(
                scoped_result(3),
                rollback_receipt(),
                rollback_epoch=5,
                inventory_sha256=INV_SHA,
            )
        )

    def test_hook_false_on_missing_receipt(self):
        self.assertFalse(
            gate.resume_hook(
                scoped_result(6), None, rollback_epoch=5, inventory_sha256=INV_SHA
            )
        )

    def test_success_receipt_is_bound(self):
        result = resume(scoped_result(6), rollback_receipt(revoked_grounding_epoch=3), rollback_epoch=5)
        receipt = result["receipt"]
        self.assertEqual(
            receipt["bind_sha256"],
            gate.compute_bind(gate.receipt_content_digest(receipt), INV_SHA),
        )

    def test_schema_and_source_refs_on_every_outcome(self):
        outcomes = [
            resume(scoped_result(3), None, rollback_epoch=0),
            resume(scoped_result(3), rollback_receipt(), rollback_epoch=5),
            resume(scoped_result(6), None, rollback_epoch=5),
            resume(scoped_result(3), None, rollback_epoch=0, inv="bad"),
        ]
        for outcome in outcomes:
            with self.subTest(verdict=outcome["verdict"]):
                self.assertEqual(outcome["schema"], gate.SCHEMA)
                self.assertEqual(
                    outcome["source_refs"], ["PRODUCT:F02", "PRODUCT:F03"]
                )

    def test_determinism_across_runs(self):
        a = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        b = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        self.assertEqual(a, b)

    def test_reason_values_unique_and_stable(self):
        self.assertEqual(len(gate.REASON_VALUES), len(set(gate.REASON_VALUES)))
        self.assertIn(gate.REASON_STALE_GROUNDING_PROVENANCE, gate.REASON_VALUES)
        self.assertIn(gate.REASON_MISSING_ROLLBACK_RECEIPT, gate.REASON_VALUES)

    def test_revocation_receipt_grounding_digest_pins_provenance(self):
        first = resume(scoped_result(3), rollback_receipt(), rollback_epoch=5)
        other = scoped_result(3)
        other["grounding"]["content"] = "different provenance bytes"
        second = resume(other, rollback_receipt(), rollback_epoch=5)
        self.assertNotEqual(
            first["receipt"]["grounding_sha256"], second["receipt"]["grounding_sha256"]
        )


if __name__ == "__main__":
    unittest.main()
