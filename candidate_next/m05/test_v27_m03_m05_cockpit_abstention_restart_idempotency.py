"""Tests for the V27 M03->M05 cockpit abstention restart idempotency.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- M03 caller emits an abstention receipt (ABSTAIN/refuse,
                  verbatim reasons, sealed question/answer digests).
* N  nominal   -- restart: replaying the receipt log onto a fresh cockpit
                  projection reproduces the same digest (idempotent,
                  order-independent), matching a manual rebuild.
* R  regression -- failing regression test tied to the two m01 integration
                  targets: the candidate projection profile that drops the
                  abstention ``reasons`` never yields a cockpit success
                  receipt (FAIL_CLOSED), and the chain stays bound to
                  ``test_v27_m01_m02_context_health_abstention_bridge.py``
                  (ABSTAIN verdict, PRODUCT:F05) and
                  ``test_v27_m01_m02_context_freshness_synthesis.py``.
* X  negative  -- malformed receipt (wrong schema, unknown/missing field,
                  forged seal, inconsistent boundary) is rejected without
                  mutating cockpit state: digest and entries unchanged.
* X  negative  -- duplicate receipt rejected without mutating cockpit state
                  (identical => DUPLICATE_RECEIPT, conflicting payload =>
                  RECEIPT_CONFLICT, both byte-idempotent no-ops).
* X  negative  -- rollback after a failed projection: an all-or-nothing
                  batch containing a bad receipt leaves the prior receipt
                  and digest unchanged.
* B  boundary  -- exact question/intent/reasons bounds, seal shape,
                  ``max_entries`` limit and receipt-vs-projection schema
                  separation enforced on both sides.
* C  determinism -- canonical JSON export, digest recompute, digests change
                  when the abstained reasons change.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native qualification.
No filesystem write, no network, no subprocess, no wall clock.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m05_cockpit_abstention_restart_idempotency as cockpit  # noqa: E402

CONVERSATION = "c" * 32
REQUEST_A = "a" * 32
REQUEST_B = "b" * 32
REQUEST_C = "d" * 32


def make_turn(request=REQUEST_A, **overrides):
    """One M03 abstention turn (caller side input)."""
    turn = {
        "conversation": CONVERSATION,
        "request": request,
        "text": "Pourquoi la fraîcheur des sources est-elle bloquée ?",
        "answer": "ABSTAIN: sources périmées, aucune réponse produite.",
        "intent": "informer sans produire de réponse non étayée",
        "reasons": ["MISSING_EVIDENCE", "SOURCE_STALE"],
    }
    turn.update(overrides)
    return turn


def make_receipt(request=REQUEST_A, **overrides):
    return cockpit.abstention_receipt(make_turn(request=request, **overrides))


class NominalRestartIdempotencyTests(unittest.TestCase):
    def test_caller_emits_abstention_receipt(self):
        receipt = make_receipt()
        self.assertEqual(receipt["schema"], cockpit.RECEIPT_SCHEMA)
        self.assertEqual(receipt["decision"], cockpit.DECISION_ABSTAIN)
        self.assertEqual(receipt["refusal_boundary"], cockpit.REFUSAL_BOUNDARY_REFUSE)
        self.assertEqual(receipt["conversation"], CONVERSATION)
        self.assertEqual(receipt["request"], REQUEST_A)
        self.assertEqual(receipt["reasons"], ["MISSING_EVIDENCE", "SOURCE_STALE"])
        self.assertEqual(receipt["receipt_sha256"], cockpit.receipt_digest(receipt))
        # Round-trips through the schema boundary unchanged (normalized equal).
        again = cockpit.require_abstention_receipt(receipt)
        self.assertEqual(again, receipt)

    def test_restart_projection_is_idempotent_with_same_digest(self):
        log = [
            make_receipt(REQUEST_A),
            make_receipt(REQUEST_B, text="Question reformulée, réponse scellée."),
            make_receipt(
                REQUEST_C,
                text="Autre tournage de la même abstention.",
                reasons=["MISSING_EVIDENCE"],
            ),
        ]
        first = cockpit.run_restart_projection(log)
        second = cockpit.run_restart_projection(log)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["entry_count"], 3)
        self.assertEqual(first["entry_count"], second["entry_count"])
        # Manual rebuild agrees byte-for-byte with the one-call restart.
        manual = cockpit.CockpitProjection()
        manual.apply_batch(log)
        self.assertEqual(manual.digest, first["digest"])
        self.assertEqual(manual.entry_count, 3)

    def test_replay_order_does_not_change_digest(self):
        log = [
            make_receipt(REQUEST_A),
            make_receipt(REQUEST_B, text="Question reformulée, réponse scellée."),
        ]
        forward = cockpit.run_restart_projection(log)
        backward = cockpit.run_restart_projection(list(reversed(log)))
        self.assertEqual(forward["digest"], backward["digest"])
        self.assertEqual(forward["entries"], backward["entries"])

    def test_duplicate_application_leaves_state_unchanged(self):
        projection = cockpit.CockpitProjection()
        receipt = make_receipt()
        projection.apply(receipt)
        before = projection.digest
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            projection.apply(receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DUPLICATE_RECEIPT)
        self.assertEqual(projection.digest, before)
        self.assertEqual(projection.entry_count, 1)

    def test_export_json_is_canonical_and_reproducible(self):
        log = [make_receipt()]
        first = cockpit.export_json(cockpit.run_restart_projection(log))
        second = cockpit.export_json(cockpit.run_restart_projection(log))
        self.assertEqual(first, second)
        parsed = json.loads(first)
        self.assertEqual(parsed["schema"], cockpit.SCHEMA)
        self.assertEqual(parsed["source_refs"], list(cockpit.SOURCE_REFS))

    def test_source_refs_and_schema(self):
        report = cockpit.run_restart_projection([make_receipt()])
        self.assertEqual(report["schema"], cockpit.SCHEMA)
        self.assertEqual(report["projection_schema"], cockpit.PROJECTION_SCHEMA)
        self.assertEqual(cockpit.SOURCE_REFS, ("PRODUCT:F05", "PRODUCT:F06"))


class BoundaryTests(unittest.TestCase):
    def test_question_bytes_exactly_at_bound_passes_one_over_refused(self):
        ok = cockpit.abstention_receipt(make_turn(text="a" * cockpit.MAX_QUESTION_BYTES))
        self.assertEqual(
            ok["question_sha256"], cockpit.sha("a" * cockpit.MAX_QUESTION_BYTES)
        )
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(make_turn(text="a" * (cockpit.MAX_QUESTION_BYTES + 1)))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_QUESTION_TOO_LONG)

    def test_intent_exactly_at_bound_passes_one_over_refused(self):
        cockpit.abstention_receipt(make_turn(intent="i" * cockpit.MAX_INTENT_CHARS))
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(make_turn(intent="i" * (cockpit.MAX_INTENT_CHARS + 1)))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_INTENT_INVALID)

    def test_reasons_count_bounds(self):
        cockpit.abstention_receipt(
            make_turn(reasons=[f"r{i}" for i in range(cockpit.MAX_REASONS)])
        )
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(
                make_turn(reasons=[f"r{i}" for i in range(cockpit.MAX_REASONS + 1)])
            )
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_REASONS_INVALID)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(make_turn(reasons=[]))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_REASONS_INVALID)

    def test_seal_shape_exactly_64_hex(self):
        receipt = make_receipt()
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(dict(receipt, receipt_sha256="f" * 63))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_SEAL_SHAPE_INVALID)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(dict(receipt, receipt_sha256="Z" * 64))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_SEAL_SHAPE_INVALID)

    def test_max_entries_limit_bound(self):
        projection = cockpit.CockpitProjection(max_entries=1)
        projection.apply(make_receipt(REQUEST_A))
        before = projection.digest
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            projection.apply(make_receipt(REQUEST_B))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_LIMIT_EXCEEDED)
        self.assertEqual(projection.digest, before)
        self.assertEqual(projection.entry_count, 1)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal):
            cockpit.CockpitProjection(max_entries=0)

    def test_receipt_and_projection_schemas_are_distinct(self):
        self.assertNotEqual(cockpit.RECEIPT_SCHEMA, cockpit.PROJECTION_SCHEMA)
        entry = cockpit.project_entry(make_receipt())
        self.assertEqual(entry["schema"], cockpit.PROJECTION_SCHEMA)
        receipt = make_receipt()
        self.assertEqual(receipt["schema"], cockpit.RECEIPT_SCHEMA)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(dict(receipt, schema=cockpit.PROJECTION_SCHEMA))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_SCHEMA_MISMATCH)


class MalformedRejectionTests(unittest.TestCase):
    """Negative acceptance: malformed receipt rejected, state untouched."""

    def _assert_refusal_keeps_state(self, bad, reason):
        projection = cockpit.CockpitProjection()
        prior = make_receipt()
        projection.apply(prior)
        before, count = projection.digest, projection.entry_count
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            projection.apply(bad)
        self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(projection.digest, before)
        self.assertEqual(projection.entry_count, count)
        self.assertEqual(list(projection.entries), [REQUEST_A])

    def test_non_mapping_refused(self):
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt("green")
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_NOT_MAPPING)
        self._assert_refusal_keeps_state(["green"], cockpit.ERROR_NOT_MAPPING)

    def test_missing_field_refused(self):
        receipt = make_receipt()
        del receipt["intent"]
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_FIELD_MISSING)
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_FIELD_MISSING)

    def test_unknown_field_refused(self):
        receipt = make_receipt()
        receipt["model_invoked"] = "never"
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_FIELD_UNKNOWN)
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_FIELD_UNKNOWN)

    def test_wrong_schema_refused(self):
        receipt = dict(make_receipt(), schema="jarvis.other.v9")
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_SCHEMA_MISMATCH)

    def test_decision_not_abstain_refused(self):
        receipt = dict(make_receipt(), decision="ALLOW")
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_DECISION_INVALID)

    def test_inconsistent_or_unknown_boundary_refused(self):
        self._assert_refusal_keeps_state(
            dict(make_receipt(), refusal_boundary="allow"),
            cockpit.ERROR_REFUSAL_BOUNDARY_INCONSISTENT,
        )
        self._assert_refusal_keeps_state(
            dict(make_receipt(), refusal_boundary="banana"),
            cockpit.ERROR_REFUSAL_BOUNDARY_INVALID,
        )

    def test_forged_seal_refused(self):
        receipt = dict(make_receipt(), receipt_sha256="0" * 64)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DIGEST_MISMATCH)
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_DIGEST_MISMATCH)

    def test_forged_content_breaks_seal(self):
        # Even with a shape-valid seal, changing a bound field must be caught.
        receipt = dict(make_receipt(), intent="intent falsifié")
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DIGEST_MISMATCH)
        self._assert_refusal_keeps_state(receipt, cockpit.ERROR_DIGEST_MISMATCH)

    def test_non_string_reason_refused(self):
        self._assert_refusal_keeps_state(
            dict(make_receipt(), reasons=[True]), cockpit.ERROR_REASONS_INVALID
        )

    def test_turn_missing_field_refused(self):
        turn = make_turn()
        del turn["answer"]
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(turn)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_TURN_FIELD_MISSING)


class DuplicateReceiptTests(unittest.TestCase):
    """Negative acceptance: duplicate receipt rejected, state untouched."""

    def setUp(self):
        self.projection = cockpit.CockpitProjection()
        self.receipt = make_receipt()
        self.projection.apply(self.receipt)
        self.before = self.projection.digest

    def test_identical_duplicate_refused_idempotently(self):
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            self.projection.apply(self.receipt)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DUPLICATE_RECEIPT)
        self.assertEqual(self.projection.digest, self.before)
        self.assertEqual(self.projection.entry_count, 1)

    def test_conflicting_payload_on_same_request_refused(self):
        conflict = make_receipt(REQUEST_A, text="Requête reformulée, autre scellement.")
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            self.projection.apply(conflict)
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_RECEIPT_CONFLICT)
        self.assertEqual(self.projection.digest, self.before)
        self.assertEqual(
            self.projection.get(REQUEST_A), cockpit.project_entry(self.receipt)
        )

    def test_duplicate_inside_batch_rolls_back_batch(self):
        fresh = cockpit.CockpitProjection()
        prior = make_receipt()
        fresh.apply(prior)
        before = fresh.digest
        other = make_receipt(REQUEST_B, text="Question reformulée, réponse scellée.")
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            fresh.apply_batch([other, prior])
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DUPLICATE_RECEIPT)
        self.assertEqual(fresh.digest, before)
        self.assertEqual(list(fresh.entries), [REQUEST_A])


class RollbackTests(unittest.TestCase):
    """Negative acceptance: failed projection leaves prior state unchanged."""

    def test_failed_batch_rolls_back_prior_receipt_and_digest(self):
        projection = cockpit.CockpitProjection()
        prior = make_receipt()
        projection.apply(prior)
        before = projection.digest
        good_b = make_receipt(REQUEST_B, text="Question reformulée, réponse scellée.")
        good_c = make_receipt(REQUEST_C, text="Autre tournage de la même abstention.")
        malformed = dict(make_receipt(), receipt_sha256="0" * 64)
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            projection.apply_batch([good_b, good_c, malformed])
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DIGEST_MISMATCH)
        # The two good receipts staged before the failure are rolled back.
        self.assertEqual(projection.digest, before)
        self.assertEqual(projection.entry_count, 1)
        self.assertEqual(list(projection.entries), [REQUEST_A])
        self.assertEqual(projection.entries, {REQUEST_A: cockpit.project_entry(prior)})

    def test_entries_property_is_a_copy(self):
        projection = cockpit.CockpitProjection()
        projection.apply(make_receipt())
        before = projection.digest
        exposed = projection.entries
        exposed.clear()
        self.assertEqual(projection.digest, before)
        self.assertEqual(projection.entry_count, 1)

    def test_non_sequence_batch_refused(self):
        projection = cockpit.CockpitProjection()
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            projection.apply_batch("not-a-batch")
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_NOT_SEQUENCE)
        self.assertEqual(projection.entry_count, 0)

    def test_empty_batch_is_inert_noop(self):
        projection = cockpit.CockpitProjection()
        before = projection.digest
        self.assertEqual(projection.apply_batch([]), [])
        self.assertEqual(projection.digest, before)


class VerifyProjectionTests(unittest.TestCase):
    def test_nominal_pair_is_idempotent(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        verdict = cockpit.verify_cockpit_projection(receipt, entry)
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_IDEMPOTENT)
        self.assertTrue(verdict["idempotent"])
        self.assertEqual(verdict["reason"], cockpit.REASON_PARITY_OK)
        self.assertIsNone(verdict["mismatch"])
        self.assertEqual(verdict["missing_fields"], [])
        self.assertEqual(verdict["receipt"], {k: entry[k] for k in cockpit.PARITY_FIELDS})
        self.assertEqual(verdict["entry_digest"], cockpit.entry_digest(entry))

    def test_expected_entry_digest_match_and_mismatch(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        good = cockpit.verify_cockpit_projection(
            receipt, entry, expected_entry_digest=cockpit.entry_digest(entry)
        )
        self.assertEqual(good["verdict"], cockpit.VERDICT_IDEMPOTENT)
        bad = cockpit.verify_cockpit_projection(
            receipt, entry, expected_entry_digest="0" * 64
        )
        self.assertEqual(bad["verdict"], cockpit.VERDICT_MISMATCH)
        self.assertEqual(bad["reason"], cockpit.REASON_ENTRY_DIGEST_MISMATCH)
        self.assertIsNone(bad["receipt"])

    def test_projection_of_different_receipt_is_mismatch(self):
        caller = make_receipt(REQUEST_A)
        other = cockpit.project_entry(
            make_receipt(REQUEST_B, text="Question reformulée, réponse scellée.")
        )
        verdict = cockpit.verify_cockpit_projection(caller, other)
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_MISMATCH)
        self.assertEqual(verdict["reason"], cockpit.REASON_PROJECTION_CALLER_MISMATCH)
        self.assertIsNone(verdict["receipt"])
        self.assertIn("receipt_sha256", verdict["mismatch"]["fields"])
        self.assertIn("request", verdict["mismatch"]["fields"])

    def test_non_mapping_projection_fails_closed(self):
        verdict = cockpit.verify_cockpit_projection(make_receipt(), ["entry"])
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_NOT_MAPPING)
        self.assertIsNone(verdict["receipt"])
        self.assertFalse(verdict["idempotent"])

    def test_projection_schema_boundary_is_enforced(self):
        # A receipt-shaped payload is never admitted as a cockpit entry.
        receipt = make_receipt()
        verdict = cockpit.verify_cockpit_projection(receipt, dict(receipt))
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_SCHEMA_MISMATCH)
        self.assertIsNone(verdict["receipt"])

    def test_invalid_caller_receipt_fails_closed(self):
        verdict = cockpit.verify_cockpit_projection(
            dict(make_receipt(), receipt_sha256="0" * 64),
            cockpit.project_entry(make_receipt()),
        )
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(
            verdict["reason"], cockpit.ERROR_CALLER_PREFIX + cockpit.ERROR_DIGEST_MISMATCH
        )
        self.assertIsNone(verdict["receipt"])

    def test_projection_tampered_seal_fails_closed(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        tampered = dict(entry)
        seal = entry["receipt_sha256"]
        tampered["receipt_sha256"] = (
            ("b" if seal[0] != "b" else "c") + seal[1:]
        )
        verdict = cockpit.verify_cockpit_projection(receipt, tampered)
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_SEAL_MISMATCH)
        self.assertIsNone(verdict["receipt"])

    def test_projection_empty_reasons_fails_closed(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        verdict = cockpit.verify_cockpit_projection(
            receipt, dict(entry, reasons=[])
        )
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_FIELD_INVALID)
        self.assertEqual(verdict["missing_fields"], ["reasons"])

    def test_projection_non_string_field_fails_closed(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        verdict = cockpit.verify_cockpit_projection(
            receipt, dict(entry, intent=None)
        )
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_FIELD_INVALID)
        self.assertEqual(verdict["missing_fields"], ["intent"])

    def test_projection_missing_schema_fails_closed(self):
        receipt = make_receipt()
        entry = cockpit.project_entry(receipt)
        without_schema = {k: v for k, v in entry.items() if k != "schema"}
        verdict = cockpit.verify_cockpit_projection(receipt, without_schema)
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_FIELD_MISSING)
        self.assertEqual(verdict["missing_fields"], ["schema"])


class RegressionM01IntegrationTests(unittest.TestCase):
    """R regression: candidate defect witnessed, tied to the two m01 targets."""

    _M01 = pathlib.Path(__file__).resolve().parents[1] / "m01"

    def test_failing_regression_candidate_profile_never_succeeds(self):
        # The shipped M05 candidate omits the abstention reasons: the harness
        # must fail closed instead of emitting a cockpit success receipt.
        receipt = make_receipt()
        defective = cockpit.project_entry(
            receipt, profile=cockpit.PROFILE_CANDIDATE_CURRENT
        )
        self.assertNotIn("reasons", defective)
        verdict = cockpit.verify_cockpit_projection(receipt, defective)
        self.assertEqual(verdict["verdict"], cockpit.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["reason"], cockpit.ERROR_PROJECTION_FIELD_MISSING)
        self.assertEqual(verdict["missing_fields"], ["reasons"])
        self.assertIsNone(verdict["receipt"])
        self.assertFalse(verdict["idempotent"])
        # The calibrated profile still passes on the very same receipt.
        calibrated = cockpit.verify_cockpit_projection(
            receipt, cockpit.project_entry(receipt)
        )
        self.assertEqual(calibrated["verdict"], cockpit.VERDICT_IDEMPOTENT)

    def test_unknown_projection_profile_refused(self):
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.project_entry(make_receipt(), profile="shipped")
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_PROFILE_UNKNOWN)

    def test_regression_is_tied_to_both_m01_integration_targets(self):
        # Read-only anchors: the abstention chain this module projects stays
        # bound to the two m01 integration targets (no skip if missing: the
        # read fails the test, it never becomes a skip).
        bridge = (
            self._M01 / "test_v27_m01_m02_context_health_abstention_bridge.py"
        ).read_text(encoding="utf-8")
        freshness = (
            self._M01 / "test_v27_m01_m02_context_freshness_synthesis.py"
        ).read_text(encoding="utf-8")
        # Target 1: context-health abstention bridge -- ABSTAIN verdict and
        # PRODUCT:F05 evidence binding.
        self.assertIn("ABSTAIN", bridge)
        self.assertIn("PRODUCT:F05", bridge)
        self.assertIn("source_refs", bridge)
        # Target 2: context-freshness synthesis -- executive digest chain.
        self.assertIn("synthesis_sha256", freshness)
        self.assertIn("PRODUCT:F01", freshness)
        self.assertIn("STATUS_SYNTHESIZED", freshness)
        # This module shares the same abstention literal and source targets.
        self.assertEqual(cockpit.DECISION_ABSTAIN, "ABSTAIN")
        self.assertEqual(cockpit.SOURCE_REFS, ("PRODUCT:F05", "PRODUCT:F06"))
        self.assertIn("PRODUCT:F05", cockpit.SOURCE_REFS)
        self.assertIn("PRODUCT:F06", cockpit.SOURCE_REFS)


class AdversarialDeterminismTests(unittest.TestCase):
    def test_digest_changes_when_abstained_reasons_change(self):
        base = cockpit.run_restart_projection([make_receipt()])
        changed = cockpit.run_restart_projection(
            [make_receipt(reasons=["MISSING_EVIDENCE"])]
        )
        self.assertNotEqual(base["digest"], changed["digest"])

    def test_digest_recompute_over_state(self):
        projection = cockpit.CockpitProjection()
        projection.apply(make_receipt())
        state = {"schema": cockpit.PROJECTION_SCHEMA, "entries": projection.entries}
        self.assertEqual(cockpit.entry_digest(state), projection.digest)

    def test_changed_content_seal_is_recomputed_not_reused(self):
        a = make_receipt()
        b = make_receipt(reasons=["MISSING_EVIDENCE"])
        self.assertNotEqual(a["receipt_sha256"], b["receipt_sha256"])
        # A receipt is only valid under its own seal.
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.require_abstention_receipt(dict(a, reasons=b["reasons"]))
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_DIGEST_MISMATCH)

    def test_non_hex_ids_refused_at_boundary(self):
        for field in ("conversation", "request"):
            receipt = make_turn()
            receipt[field] = "NOT_HEX_NOT_HEX_NOT_HEX_NOT_HEX!"
            with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
                cockpit.abstention_receipt(receipt)
            expected = (
                cockpit.ERROR_CONVERSATION_INVALID
                if field == "conversation"
                else cockpit.ERROR_REQUEST_INVALID
            )
            self.assertEqual(ctx.exception.reason, expected)

    def test_non_mapping_turn_refused(self):
        with self.assertRaises(cockpit.AbstentionReceiptRefusal) as ctx:
            cockpit.abstention_receipt(["not", "a", "turn"])
        self.assertEqual(ctx.exception.reason, cockpit.ERROR_NOT_MAPPING)

    def test_projection_of_full_log_matches_restart_digest(self):
        log = [
            make_receipt(REQUEST_A),
            make_receipt(REQUEST_B, text="Question reformulée, réponse scellée."),
        ]
        projection = cockpit.CockpitProjection()
        projection.apply_batch(log)
        for entry in log:
            verdict = cockpit.verify_cockpit_projection(
                entry, cockpit.project_entry(entry)
            )
            self.assertEqual(verdict["verdict"], cockpit.VERDICT_IDEMPOTENT)
        self.assertEqual(
            projection.digest,
            cockpit.run_restart_projection(log)["digest"],
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
