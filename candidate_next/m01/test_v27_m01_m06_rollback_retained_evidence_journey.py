"""Nominal, boundary, restart and adversarial M01->M06 retention tests.

The M01 side is the real ``ReleaseStore`` implementation.  The M06 side is the
new durable consumer contract.  Every filesystem effect is under an isolated
TemporaryDirectory; no network, subprocess, production mutation or skips.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m01_m06_rollback_retained_evidence_journey as m  # noqa: E402

DROPIN = "jarvis.service.d/override.conf"
DROPINS_V1 = {DROPIN: "[Service]\nEnvironment=JARVIS_PROFILE=dev\n"}
DROPINS_V2 = {DROPIN: "[Service]\nEnvironment=JARVIS_PROFILE=prod\n"}
DROPINS_V3 = {DROPIN: "[Service]\nEnvironment=JARVIS_PROFILE=canary\n"}


def file_entry(path: str, content: str) -> dict:
    payload = content.encode("utf-8")
    return {
        "path": path,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
        "containment": "package-contained",
        "content": payload,
    }


def manifest(version: str) -> dict:
    return {
        "source_version": version,
        "files": [file_entry("app/main.py", f"VERSION={version!r}\n")],
    }


class JourneyFixture(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="v27-m01-m06-retained-")
        self.addCleanup(self._temporary.cleanup)
        self.root = pathlib.Path(self._temporary.name)
        self.journey = m.M01M06RollbackJourney(self.root)
        self.first = self.journey.release.apply_release(
            manifest("v1"), DROPINS_V1, txn_id="apply-v1"
        )
        self.second = self.journey.release.apply_release(
            manifest("v2"), DROPINS_V2, txn_id="apply-v2"
        )
        self.caller_evidence = {
            "kind": "measured-regression",
            "receipt": "m06-lesson-42",
            "observed": {"candidate": "v2", "rollback_to": "v1"},
        }

    def retain(self, journey_id: str = "journey-1") -> dict:
        return self.journey.retain_release_evidence(journey_id, self.caller_evidence)

    def release_snapshot(self, journey=None) -> dict[str, str]:
        target = self.journey if journey is None else journey
        root = target.release.root
        result = {}
        if not root.exists():
            return result
        for path in sorted(root.rglob("*")):
            if path.is_file():
                result[path.relative_to(root).as_posix()] = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
        return result

    def assert_release_unchanged(self, before: dict[str, str]) -> None:
        self.assertEqual(before, self.release_snapshot())

    def populate(self, journey: m.M01M06RollbackJourney) -> tuple[dict, dict]:
        first = journey.release.apply_release(
            manifest("v1"), DROPINS_V1, txn_id="apply-v1"
        )
        second = journey.release.apply_release(
            manifest("v2"), DROPINS_V2, txn_id="apply-v2"
        )
        return first, second


class NominalJourneyTests(JourneyFixture):
    def test_real_caller_rolls_back_and_retains_exact_receipt_across_restart(self):
        first = m.run_m01_m06_rollback(
            self.root, "real-caller", self.caller_evidence
        )
        self.assertEqual(first["status"], m.STATUS_RETAINED)
        self.assertTrue(first["accepted"])
        self.assertTrue(first["retained"])
        self.assertEqual(first["consumer"], "M06")
        self.assertEqual(first["boundary"], "M01->M06")
        self.assertEqual(first["before"]["generation_id"], self.second["generation_id"])
        self.assertEqual(first["after"]["generation_id"], self.first["generation_id"])
        self.assertEqual(first["after"]["inventory_sha256"], self.first["inventory"]["inventory_sha256"])
        self.assertEqual(first["evidence"], self.caller_evidence)
        self.assertEqual(first["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])

        restarted = m.M01M06RollbackJourney(self.root)
        replay = restarted.replay_after_restart("real-caller")
        self.assertEqual(replay, first)
        self.assertEqual(restarted.retained_receipt("real-caller"), first)
        self.assertEqual(
            restarted.release.current_state()["generation_id"], self.first["generation_id"]
        )
        self.assertEqual(
            json.loads(m.canonical(replay)), replay, "receipt must be strict JSON evidence"
        )

    def test_restart_replay_does_not_ping_pong_or_call_m01_again(self):
        self.retain("one-effect")
        initial = self.journey.rollback("one-effect")
        pointer_after_first = self.journey.release.pointer_path.read_bytes()

        restarted = m.M01M06RollbackJourney(self.root)
        calls = []
        original = restarted.release.rollback

        def spy():
            calls.append("rollback")
            return original()

        restarted.release.rollback = spy
        replayed = restarted.replay_after_restart("one-effect")
        replayed_again = restarted.replay_after_restart("one-effect")
        self.assertEqual(calls, [])
        self.assertEqual(replayed, initial)
        self.assertEqual(replayed_again, initial)
        self.assertEqual(restarted.release.pointer_path.read_bytes(), pointer_after_first)
        self.assertEqual(
            restarted.release.current_state()["generation_id"], self.first["generation_id"]
        )

    def test_crash_after_real_swap_is_completed_without_second_rollback(self):
        self.retain("crash-window")
        with self.assertRaises(m.SimulatedInterrupt) as caught:
            self.journey.rollback("crash-window", crash_after_rollback=True)
        self.assertEqual(caught.exception.journey_id, "crash-window")
        self.assertEqual(
            self.journey.release.current_state()["generation_id"], self.first["generation_id"]
        )
        self.assertIsNone(self.journey.retained_receipt("crash-window"))
        self.assertIsNotNone(self.journey.evidence.get(m.KIND_INTENT, "crash-window"))

        restarted = m.M01M06RollbackJourney(self.root)

        def forbidden_second_effect():
            self.fail("restart replay must not roll back a second time")

        restarted.release.rollback = forbidden_second_effect
        recovered = restarted.replay_after_restart("crash-window")
        self.assertEqual(recovered["status"], m.STATUS_RETAINED)
        self.assertEqual(recovered["after"]["generation_id"], self.first["generation_id"])
        self.assertEqual(restarted.replay_after_restart("crash-window"), recovered)
        self.assertEqual(
            restarted.release.current_state()["generation_id"], self.first["generation_id"]
        )

    def test_crash_recovery_receipt_is_byte_identical_to_normal_receipt(self):
        self.retain("normal")
        normal = self.journey.rollback("normal")

        other = m.M01M06RollbackJourney(self.root / "other")
        self.populate(other)
        other.retain_release_evidence("normal", self.caller_evidence)
        with self.assertRaises(m.SimulatedInterrupt):
            other.rollback("normal", crash_after_rollback=True)
        recovered = m.M01M06RollbackJourney(self.root / "other").replay_after_restart("normal")
        self.assertEqual(m.canonical(recovered), m.canonical(normal))

    def test_retention_retry_is_idempotent_even_after_rollback(self):
        retained = self.retain("retain-retry")
        self.assertEqual(self.retain("retain-retry"), retained)
        final = self.journey.rollback("retain-retry")
        after = m.M01M06RollbackJourney(self.root).retain_release_evidence(
            "retain-retry", self.caller_evidence
        )
        self.assertEqual(after, retained)
        self.assertEqual(self.journey.retained_receipt("retain-retry"), final)

    def test_inventory_and_dropins_are_both_bound_to_before_and_after(self):
        self.retain("bound-state")
        result = self.journey.rollback("bound-state")
        expected_v1_dropins = m._sha256(DROPINS_V1)
        expected_v2_dropins = m._sha256(DROPINS_V2)
        self.assertEqual(result["before"]["dropins_sha256"], expected_v2_dropins)
        self.assertEqual(result["after"]["dropins_sha256"], expected_v1_dropins)
        self.assertEqual(result["before"]["inventory_sha256"], self.second["inventory"]["inventory_sha256"])
        self.assertEqual(result["after"]["inventory_sha256"], self.first["inventory"]["inventory_sha256"])
        self.assertNotEqual(result["before"]["record_sha256"], result["after"]["record_sha256"])

    def test_inputs_are_detached_and_not_mutated(self):
        evidence = copy.deepcopy(self.caller_evidence)
        before = copy.deepcopy(evidence)
        retained = self.journey.retain_release_evidence("detached", evidence)
        evidence["observed"]["candidate"] = "caller-mutation"
        evidence["new"] = True
        self.assertEqual(retained["evidence"], before)
        final = self.journey.rollback("detached")
        final["evidence"]["observed"]["candidate"] = "returned-copy-mutation"
        readback = self.journey.retained_receipt("detached")
        self.assertEqual(readback["evidence"], before)

    def test_distinct_journeys_have_isolated_evidence(self):
        self.retain("journey-a")
        first = self.journey.rollback("journey-a")
        # The same release edge can be rolled back in the opposite direction by
        # a distinct, freshly evidenced journey.
        second_journey = m.M01M06RollbackJourney(self.root)
        second_journey.retain_release_evidence("journey-b", {"lesson": "reverse"})
        second = second_journey.rollback("journey-b")
        self.assertNotEqual(first["receipt_sha256"], second["receipt_sha256"])
        self.assertEqual(second["after"]["generation_id"], self.second["generation_id"])
        self.assertEqual(second_journey.retained_receipt("journey-a"), first)
        stale_replay = second_journey.replay_after_restart("journey-a")
        self.assertEqual(stale_replay["reason"], m.REASON_REPLAY_STATE_MISMATCH)


class RegressionDiscriminationTests(JourneyFixture):
    def test_current_candidate_fails_measured_retention_and_restart_oracle(self):
        current = m.current_candidate_caller(self.journey.release)
        self.assertTrue(current["rollback_executed"])
        self.assertNotIn("receipt_sha256", current)
        replay = m.current_candidate_restart_replay(current)
        violations = m.verify_retained_replay(current, replay)
        self.assertIn(m.VIOLATION_MISSING_RETAINED, violations)
        self.assertIn(m.VIOLATION_RESTART_DROP, violations)
        self.assertEqual(
            self.journey.release.current_state()["generation_id"],
            self.first["generation_id"],
            "the counterexample really performed the M01 rollback",
        )

        fixed = m.M01M06RollbackJourney(self.root / "fixed")
        self.populate(fixed)
        fixed_first = m.run_m01_m06_rollback(
            fixed.root, "fixed-journey", self.caller_evidence
        )
        fixed_replay = m.M01M06RollbackJourney(fixed.root).replay_after_restart(
            "fixed-journey"
        )
        self.assertEqual(m.verify_retained_replay(fixed_first, fixed_replay), [])

    def test_regression_oracle_detects_valid_but_different_replay_receipt(self):
        self.retain("oracle")
        first = self.journey.rollback("oracle")
        changed = copy.deepcopy(first)
        changed["evidence"] = {"silently": "changed"}
        changed = m.seal_receipt(changed)
        self.assertEqual(
            m.verify_retained_replay(first, changed), [m.VIOLATION_RESTART_MISMATCH]
        )

    def test_regression_oracle_rejects_missing_or_unsealed_replay(self):
        self.retain("oracle-missing")
        first = self.journey.rollback("oracle-missing")
        self.assertIn(
            m.VIOLATION_RESTART_DROP, m.verify_retained_replay(first, {"retained": True})
        )
        self.assertEqual(
            m.verify_retained_replay(None, None),
            [m.VIOLATION_MISSING_RETAINED, m.VIOLATION_RESTART_DROP],
        )


class NegativeBoundaryTests(JourneyFixture):
    def test_rollback_without_retained_evidence_is_explicit_and_has_no_m01_effect(self):
        before = self.release_snapshot()
        result = self.journey.rollback("without-evidence")
        self.assertEqual(result["kind"], m.KIND_REJECTION)
        self.assertEqual(result["status"], m.STATUS_REJECTED)
        self.assertEqual(result["reason"], m.REASON_RETAINED_EVIDENCE_REQUIRED)
        self.assertEqual(result["boundary"], "M01->M06")
        self.assertFalse(result["accepted"])
        self.assertFalse(result["rollback_executed"])
        self.assertFalse(result["retained"])
        self.assertIn("requires retained release evidence", result["detail"])
        self.assert_release_unchanged(before)
        self.assertIsNone(self.journey.retained_receipt("without-evidence"))

        restarted = m.M01M06RollbackJourney(self.root)
        replay = restarted.replay_after_restart("without-evidence")
        self.assertEqual(replay, result)
        negatives = [
            r for r in restarted.evidence.records() if r["kind"] == m.KIND_REJECTION
        ]
        self.assertEqual(len(negatives), 1, "identical refusal replay is idempotent")

    def test_deleted_receipt_ledger_cannot_silently_ping_pong_on_replay(self):
        self.retain("deleted-ledger")
        first = self.journey.rollback("deleted-ledger")
        self.assertEqual(first["status"], m.STATUS_RETAINED)
        self.journey.evidence.path.unlink()
        before = self.release_snapshot()
        restarted = m.M01M06RollbackJourney(self.root)
        result = restarted.replay_after_restart("deleted-ledger")
        self.assertEqual(result["status"], m.STATUS_REJECTED)
        self.assertEqual(result["reason"], m.REASON_RETAINED_EVIDENCE_REQUIRED)
        self.assert_release_unchanged(before)
        self.assertEqual(
            restarted.release.current_state()["generation_id"], self.first["generation_id"]
        )

    def test_stale_retained_release_edge_is_rejected_before_effect(self):
        self.retain("stale")
        third = self.journey.release.apply_release(
            manifest("v3"), DROPINS_V3, txn_id="apply-v3"
        )
        before = self.release_snapshot()
        result = self.journey.rollback("stale")
        self.assertEqual(result["reason"], m.REASON_STALE_RETAINED_EVIDENCE)
        self.assertFalse(result["rollback_executed"])
        self.assert_release_unchanged(before)
        self.assertEqual(self.journey.release.current_state()["generation_id"], third["generation_id"])

    def test_resealed_but_stale_evidence_is_not_accepted(self):
        retained = self.retain("resealed-stale")
        third = self.journey.release.apply_release(
            manifest("v3"), DROPINS_V3, txn_id="apply-v3"
        )
        retained["before"] = m.state_receipt(self.journey.release.current_state())
        # Keep the original target, so the record is well sealed but describes
        # a different edge than the caller originally retained.
        ledger = json.loads(self.journey.evidence.path.read_text(encoding="utf-8"))
        ledger["records"] = [m.seal_receipt(retained)]
        self.journey.evidence.path.write_text(m.canonical(ledger) + "\n", encoding="utf-8")
        before = self.release_snapshot()
        result = self.journey.rollback("resealed-stale")
        self.assertEqual(result["reason"], m.REASON_STALE_RETAINED_EVIDENCE)
        self.assert_release_unchanged(before)
        self.assertEqual(self.journey.release.current_state()["generation_id"], third["generation_id"])

    def test_conflicting_durable_intent_is_rejected(self):
        retained = self.retain("bad-intent")
        before_state = m.state_receipt(self.journey.release.current_state())
        self.journey.evidence.append(
            {
                "schema": m.SCHEMA,
                "kind": m.KIND_INTENT,
                "journey_id": "bad-intent",
                "boundary": m.BOUNDARY,
                "before": before_state,
                "from_generation_id": before_state["generation_id"],
                "to_generation_id": before_state["previous_generation_id"],
                "release_evidence_sha256": "0" * 64,
                "source_refs": list(m.SOURCE_REFS),
            }
        )
        before = self.release_snapshot()
        result = self.journey.rollback("bad-intent")
        self.assertEqual(result["reason"], m.REASON_INTENT_CONFLICT)
        self.assertNotEqual(result.get("release_evidence_sha256"), retained["receipt_sha256"])
        self.assert_release_unchanged(before)

    def test_completed_receipt_rejects_later_state_substitution(self):
        self.retain("state-substitution")
        first = self.journey.rollback("state-substitution")
        third = self.journey.release.apply_release(
            manifest("v3"), DROPINS_V3, txn_id="apply-v3"
        )
        before = self.release_snapshot()
        replay = self.journey.replay_after_restart("state-substitution")
        self.assertEqual(replay["reason"], m.REASON_REPLAY_STATE_MISMATCH)
        self.assertNotEqual(replay, first)
        self.assert_release_unchanged(before)
        self.assertEqual(self.journey.release.current_state()["generation_id"], third["generation_id"])

    def test_m01_rollback_failure_becomes_boundary_receipt_without_pointer_change(self):
        self.retain("missing-target")
        target = self.journey.release.current_state()["previous_generation_id"]
        self.journey.release._generation_path(target).unlink()
        before = self.release_snapshot()
        result = self.journey.rollback("missing-target")
        self.assertEqual(result["reason"], m.REASON_M01_ROLLBACK_REFUSED)
        self.assertFalse(result["rollback_executed"])
        self.assert_release_unchanged(before)

    def test_tampered_sealed_evidence_fails_closed(self):
        self.retain("tampered")
        ledger = json.loads(self.journey.evidence.path.read_text(encoding="utf-8"))
        ledger["records"][0]["evidence"]["observed"]["candidate"] = "tampered-v3"
        self.journey.evidence.path.write_text(m.canonical(ledger) + "\n", encoding="utf-8")
        before = self.release_snapshot()
        with self.assertRaises(m.EvidenceError) as caught:
            self.journey.rollback("tampered")
        self.assertEqual(caught.exception.reason, m.REASON_EVIDENCE_STORE_CORRUPT)
        self.assert_release_unchanged(before)

    def test_conflicting_caller_evidence_cannot_replace_retained_record(self):
        retained = self.retain("conflict")
        before = self.release_snapshot()
        with self.assertRaises(m.EvidenceError) as caught:
            self.journey.retain_release_evidence("conflict", {"different": True})
        self.assertEqual(caught.exception.reason, m.REASON_RECORD_CONFLICT)
        self.assertEqual(self.journey.evidence.get(m.KIND_RELEASE, "conflict"), retained)
        self.assert_release_unchanged(before)


class InputAndStoreBoundaryTests(JourneyFixture):
    def test_invalid_journey_ids_are_refused_before_filesystem_effects(self):
        for bad in ("", "../escape", "a/b", "a b", None, True, "x" * 65):
            with self.subTest(bad=bad):
                with self.assertRaises(m.EvidenceError) as caught:
                    self.journey.rollback(bad)
                self.assertEqual(caught.exception.reason, m.REASON_INVALID_JOURNEY)
        self.assertFalse(self.journey.evidence.path.exists())

    def test_empty_malformed_and_non_json_evidence_is_refused(self):
        bad_values = (
            None,
            {},
            [],
            "evidence",
            {"nan": float("nan")},
            {"set": {1, 2}},
        )
        for bad in bad_values:
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(m.EvidenceError) as caught:
                    self.journey.retain_release_evidence("invalid-evidence", bad)
                self.assertEqual(caught.exception.reason, m.REASON_INVALID_EVIDENCE)
        self.assertFalse(self.journey.evidence.path.exists())

    def test_no_current_release_and_no_previous_release_are_distinct(self):
        empty = m.M01M06RollbackJourney(self.root / "empty")
        with self.assertRaises(m.EvidenceError) as caught:
            empty.retain_release_evidence("empty", {"lesson": 1})
        self.assertEqual(caught.exception.reason, m.REASON_NO_CURRENT_RELEASE)

        only = m.M01M06RollbackJourney(self.root / "only")
        only.release.apply_release(manifest("v1"), DROPINS_V1, txn_id="only-v1")
        with self.assertRaises(m.EvidenceError) as caught:
            only.retain_release_evidence("only", {"lesson": 1})
        self.assertEqual(caught.exception.reason, m.REASON_NO_PREVIOUS_RELEASE)

    def test_corrupt_ledger_json_and_schema_fail_closed(self):
        payloads = ("{", "[]", json.dumps({"schema": "other", "records": []}))
        for index, payload in enumerate(payloads):
            with self.subTest(index=index):
                root = self.root / f"corrupt-{index}"
                journey = m.M01M06RollbackJourney(root)
                journey.evidence.root.mkdir(parents=True)
                journey.evidence.path.write_text(payload, encoding="utf-8")
                with self.assertRaises(m.EvidenceError) as caught:
                    journey.evidence.records()
                self.assertEqual(caught.exception.reason, m.REASON_EVIDENCE_STORE_CORRUPT)

    def test_store_rejects_unknown_record_and_singleton_replacement(self):
        store = self.journey.evidence
        with self.assertRaises(m.EvidenceError):
            store.append(
                {"schema": m.SCHEMA, "kind": "UNKNOWN", "journey_id": "unknown"}
            )
        retained = self.retain("store-conflict")
        replacement = copy.deepcopy(retained)
        replacement.pop("receipt_sha256")
        replacement["evidence"] = {"replacement": True}
        with self.assertRaises(m.EvidenceError) as caught:
            store.append(replacement)
        self.assertEqual(caught.exception.reason, m.REASON_RECORD_CONFLICT)
        self.assertEqual(store.get(m.KIND_RELEASE, "store-conflict"), retained)

    def test_seal_covers_every_field_and_validation_rejects_tampering(self):
        retained = self.retain("seal")
        self.assertEqual(m.receipt_digest(retained), retained["receipt_sha256"])
        for field, value in (
            ("evidence", {"changed": True}),
            ("target_generation_id", "0" * 64),
            ("retained", False),
        ):
            with self.subTest(field=field):
                changed = copy.deepcopy(retained)
                changed[field] = value
                with self.assertRaises(m.EvidenceError):
                    m.validate_receipt(changed)


if __name__ == "__main__":
    unittest.main()
