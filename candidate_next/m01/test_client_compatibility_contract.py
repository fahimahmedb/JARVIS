"""Tests - B76-M01 client-release compatibility contract (DEV candidate).

Deterministic run (the Controller writes the receipt and the logs; this module
writes nothing outside its two owned paths):

    python3 -m unittest discover -s candidate_next/m01 -p test_client_compatibility_contract.py

Nominal and negative cases with exact run pins (rc, test count, log SHA, source
SHA).  Independent synthetic fixtures only: the scoped dependency sources
(candidate_next/r07/...) are absent from this workspace, so no B31 artifact is
imported and no dependency test is replayed; its controller receipt is consumed
by exact pins and its integration stays UNKNOWN.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import client_compatibility_contract as contract  # noqa: E402
from client_compatibility_contract import (  # noqa: E402
    BACKWARD_READ_ONLY,
    CAPABILITY_REF_MALFORMED,
    CAPABILITY_REVISION_AHEAD,
    CAPABILITY_REVISION_UNKNOWN,
    COMPATIBLE_FULL,
    COMPATIBLE_READ_ONLY_DOWNGRADE,
    DOWNGRADE_NOT_ADMITTED,
    EVIDENCE_CONFLICT,
    EVIDENCE_FAILED,
    EVIDENCE_INCOMPLETE,
    EVIDENCE_MALFORMED,
    EVIDENCE_MISSING,
    EVIDENCE_NONE_DECLARED,
    EVIDENCE_NOT_EXECUTED,
    EVIDENCE_NOT_SETTLED,
    EVIDENCE_STATE_UNKNOWN,
    ExplicitDowngrade,
    INTEGRATION_UNKNOWN,
    MODE_FULL,
    MODE_NONE,
    MODE_READ_ONLY,
    NO_INSTALL,
    PIN_INCOMPLETE,
    PIN_MISMATCH,
    REFUSE_INCOMPATIBLE,
    REFUSE_PENDING,
    REFUSE_UNKNOWN,
    RELEASE_REF_MALFORMED,
    SCHEMA_ABOVE_RANGE,
    SCHEMA_BELOW_RANGE,
    SCHEMA_REF_MALFORMED,
    SchemaSupport,
    SOURCE_SHA_CONFLICT,
    VERSION_REF_MALFORMED,
    admit,
    check_pins,
    dependency_integration,
    evaluate,
    install,
    parse_receipt,
    receipt_pins,
)

SOURCE_SHA = "0f" * 32
LOG_SHA = "1e" * 32
ARTIFACT_SHA = "2d" * 32
ALT_SHA = "3c" * 32

B31_TASK = "B31-R07-CONSUMER-ADAPTER"
B31_SOURCE_SHA = "d393638648ba05ecd2b83cf7d033713ee33fd86f90e14baf2bc168f03896e837"
B31_LOG_SHA = "facb5513bb65424372a6e06d12e78e080a7d89acf279ef366d668e036a799500"

EXACT_PINS = {"rc": 0, "test_count": 12, "log_sha256": LOG_SHA,
              "source_sha256": SOURCE_SHA,
              "artifact_sha256": {"client_compatibility_contract.py": ARTIFACT_SHA}}


def receipt_ref(**overrides):
    """Independent fixture: one verified evidence ref in the provided vocabulary."""
    data = {"receipt_id": "DEV-RECEIPT-01", "task_id": "DEV-TASK-01", "state": "VERIFIED",
            "source_sha256": SOURCE_SHA, "log_sha256": LOG_SHA, "rc": 0, "test_count": 12,
            "artifact_sha256": {"client_compatibility_contract.py": ARTIFACT_SHA},
            "settlement": "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED", "integration": "DEMONSTRATED"}
    data.update(overrides)
    return data


def release_ref(**overrides):
    """Independent fixture: one current client release (schema 3, capability revision 3)."""
    data = {"version": "1.2.0", "schema": 3, "capability_revision": 3,
            "receipts": ("DEV-RECEIPT-01",), "source_sha256": SOURCE_SHA}
    data.update(overrides)
    return data


def index(**overrides):
    return {"DEV-RECEIPT-01": receipt_ref(**overrides)}


class NominalContractTests(unittest.TestCase):
    def test_T01_current_release_admitted_full_with_exact_pins(self):
        decision = evaluate(release_ref(receipt_pins={"DEV-RECEIPT-01": dict(EXACT_PINS)}),
                            receipts=index())
        self.assertEqual(decision.verdict, COMPATIBLE_FULL)
        self.assertTrue(decision.admitted)
        self.assertEqual(decision.mode, MODE_FULL)
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.schema_range, (1, 3))
        self.assertEqual(decision.client_schema, 3)
        self.assertEqual(decision.service_capability_revision, 3)
        self.assertEqual(decision.evidence, ("DEV-RECEIPT-01",))
        self.assertEqual(decision.integration, "DEMONSTRATED")
        self.assertIsNone(decision.downgrade)
        self.assertEqual(decision.install, NO_INSTALL)
        self.assertTrue(decision.permits("submit_task"))
        self.assertFalse(decision.permits("install"))
        self.assertFalse(decision.read_only)
        self.assertEqual(admit(release_ref(), receipts=index()).verdict, COMPATIBLE_FULL)
        self.assertEqual(decision.as_dict()["install"], NO_INSTALL)

    def test_T05_backward_release_gets_explicit_read_only_downgrade(self):
        decision = evaluate(release_ref(schema=2, capability_revision=2), receipts=index())
        self.assertEqual(decision.verdict, COMPATIBLE_READ_ONLY_DOWNGRADE)
        self.assertTrue(decision.admitted)
        self.assertEqual(decision.mode, MODE_READ_ONLY)
        self.assertTrue(decision.read_only)
        self.assertEqual(decision.reasons, (BACKWARD_READ_ONLY,))
        downgrade = decision.downgrade
        self.assertIsInstance(downgrade, ExplicitDowngrade)
        self.assertTrue(downgrade.explicit, "the read-only downgrade must be explicit")
        self.assertEqual(downgrade.mode, MODE_READ_ONLY)
        self.assertEqual((downgrade.from_schema, downgrade.to_schema), (3, 2))
        self.assertEqual((downgrade.from_capability_revision, downgrade.to_capability_revision),
                         (3, 2))
        self.assertEqual(downgrade.enabled,
                         frozenset({"read_status", "read_projects", "read_receipts"}))
        self.assertEqual(downgrade.disabled,
                         frozenset({"submit_task", "request_stop", "install", "activate"}))
        self.assertTrue(downgrade.write_refused)
        self.assertTrue(downgrade.install_refused)
        self.assertEqual(decision.capabilities, downgrade.enabled)
        self.assertFalse(decision.permits("submit_task"))
        self.assertTrue(decision.permits("read_receipts"))
        self.assertEqual(decision.install, NO_INSTALL)
        self.assertTrue(decision.as_dict()["downgrade"]["explicit"])
        # Backward by capability revision alone: the older revision loses read_receipts too.
        older = evaluate(release_ref(capability_revision=1), receipts=index())
        self.assertEqual(older.verdict, COMPATIBLE_READ_ONLY_DOWNGRADE)
        self.assertEqual(older.downgrade.enabled, frozenset({"read_status", "read_projects"}))
        self.assertIn("read_receipts", older.downgrade.disabled)

    def test_T06_backward_schema_with_current_revision_is_still_read_only(self):
        decision = evaluate(release_ref(schema=2, capability_revision=3), receipts=index())
        self.assertEqual(decision.verdict, COMPATIBLE_READ_ONLY_DOWNGRADE)
        self.assertEqual(decision.downgrade.to_capability_revision, 3)
        self.assertEqual(decision.downgrade.disabled,
                         frozenset({"submit_task", "request_stop", "install", "activate"}))
        self.assertFalse(decision.permits("request_stop"))

    def test_T12_exact_rc_count_log_source_pins(self):
        decision = evaluate(release_ref(receipt_pins={"DEV-RECEIPT-01": dict(EXACT_PINS)}),
                            receipts=index())
        self.assertEqual(decision.verdict, COMPATIBLE_FULL)
        self.assertEqual(receipt_pins(parse_receipt(receipt_ref())[0]), EXACT_PINS)
        for field, value in (("rc", 1), ("test_count", 11), ("log_sha256", ALT_SHA),
                             ("source_sha256", ALT_SHA),
                             ("artifact_sha256", {"client_compatibility_contract.py": ALT_SHA})):
            with self.subTest(field=field):
                expected = dict(EXACT_PINS)
                expected[field] = value
                ref = release_ref(receipt_pins={"DEV-RECEIPT-01": expected})
                decision = evaluate(ref, receipts=index())
                self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
                self.assertEqual(decision.reasons, (PIN_MISMATCH,))
                self.assertFalse(decision.admitted)
                self.assertEqual(decision.evidence, ())

    def test_T19_scoped_dependency_receipt_reused_by_pins_without_replay(self):
        entry = contract.SCOPED_DEPENDENCY_RECEIPTS[B31_TASK]
        raw = entry["receipt"]
        self.assertEqual(raw["rc"], 0)
        self.assertEqual(raw["test_count"], 12)
        self.assertEqual(raw["log_sha256"], B31_LOG_SHA)
        self.assertEqual(raw["source_sha256"], B31_SOURCE_SHA)
        self.assertEqual(raw["artifact_sha256"]["candidate_next/r07/consumer_ack_adapter.py"],
                         "91b310d8d4212aac354e1cf77d6fa305d417c4b9e17b159712da66039a4f5874")
        parsed, problems = parse_receipt(raw)
        self.assertEqual(problems, ())
        self.assertEqual(parsed.receipt_id, B31_TASK)  # controller vocabulary: task_id
        self.assertEqual(parsed.state, "VERIFIED")  # derived from settlement DONE_*
        expected = {"rc": 0, "test_count": 12, "log_sha256": B31_LOG_SHA,
                    "source_sha256": B31_SOURCE_SHA,
                    "artifact_sha256": dict(raw["artifact_sha256"])}
        self.assertEqual(check_pins(parsed, expected), ())
        for field, value in (("rc", 3), ("test_count", 11), ("log_sha256", ALT_SHA),
                             ("source_sha256", ALT_SHA)):
            with self.subTest(field=field):
                changed = dict(expected)
                changed[field] = value
                self.assertEqual(check_pins(parsed, changed), (PIN_MISMATCH,))
        self.assertEqual(dependency_integration(B31_TASK), INTEGRATION_UNKNOWN)
        # Pin equality is reuse, never proof of integration.
        decision = evaluate(release_ref(receipts=(B31_TASK,), source_sha256=B31_SOURCE_SHA,
                                        version="0.9.4"),
                            receipts={B31_TASK: raw})
        self.assertTrue(decision.admitted)
        self.assertEqual(decision.evidence, (B31_TASK,))
        self.assertEqual(decision.integration, INTEGRATION_UNKNOWN)
        self.assertEqual(dependency_integration("UNDECLARED-DEPENDENCY"), INTEGRATION_UNKNOWN)


class RefusalContractTests(unittest.TestCase):
    def test_T02_version_mismatch_above_supported_range_refused(self):
        decision = evaluate(release_ref(schema=4), receipts=index())
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertFalse(decision.admitted)
        self.assertEqual(decision.reasons, (SCHEMA_ABOVE_RANGE,))
        self.assertEqual(decision.mode, MODE_NONE)
        self.assertEqual(decision.capabilities, frozenset())
        self.assertIsNone(decision.downgrade)
        self.assertEqual(decision.install, NO_INSTALL)
        with self.assertRaises(contract.Refusal) as caught:
            admit(release_ref(schema=4), receipts=index())
        self.assertIn(SCHEMA_ABOVE_RANGE, str(caught.exception))

    def test_T03_version_mismatch_below_supported_range_refused(self):
        support = SchemaSupport(min_schema=2, max_schema=3, current_schema=3,
                                capability_revision=3)
        decision = evaluate(release_ref(schema=1), support=support, receipts=index())
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(decision.reasons, (SCHEMA_BELOW_RANGE,))
        self.assertEqual(decision.schema_range, (2, 3))

    def test_T04_capability_revision_ahead_refused(self):
        decision = evaluate(release_ref(capability_revision=4), receipts=index())
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(decision.reasons,
                         (CAPABILITY_REVISION_AHEAD, CAPABILITY_REVISION_UNKNOWN))

    def test_T07_read_only_downgrade_can_be_withdrawn_by_policy(self):
        support = SchemaSupport(min_schema=1, max_schema=3, current_schema=3,
                                capability_revision=3, allow_read_only_downgrade=False)
        decision = evaluate(release_ref(schema=2, capability_revision=2), support=support,
                            receipts=index())
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(decision.reasons, (DOWNGRADE_NOT_ADMITTED,))
        self.assertIsNone(decision.downgrade)

    def test_T08_missing_receipt_ref_refused_unknown(self):
        decision = evaluate(release_ref(receipts=("DEV-RECEIPT-02",)),
                            receipts=index())
        self.assertEqual(decision.verdict, REFUSE_UNKNOWN)
        self.assertEqual(decision.reasons, (EVIDENCE_MISSING,))
        self.assertEqual(decision.integration, INTEGRATION_UNKNOWN)

    def test_T09_no_evidence_declared_refused_unknown(self):
        decision = evaluate(release_ref(receipts=()), receipts=index())
        self.assertEqual(decision.verdict, REFUSE_UNKNOWN)
        self.assertEqual(decision.reasons, (EVIDENCE_NONE_DECLARED,))
        self.assertEqual(decision.evidence, ())

    def test_T10_pending_evidence_refused(self):
        decision = evaluate(release_ref(), receipts=index(state="PENDING"))
        self.assertEqual(decision.verdict, REFUSE_PENDING)
        self.assertEqual(decision.reasons, (EVIDENCE_NOT_SETTLED,))
        settled_ref = receipt_ref()
        settled_ref.pop("state")
        settled_ref["settlement"] = "PENDING_OWNER_ACK"
        settled = evaluate(release_ref(), receipts={"DEV-RECEIPT-01": settled_ref})
        self.assertEqual(settled.verdict, REFUSE_PENDING)

    def test_T11_incomplete_malformed_or_unsettled_evidence_refused_unknown(self):
        incomplete = receipt_ref()
        incomplete.pop("log_sha256")
        malformed = receipt_ref(source_sha256="not-a-sha")
        unsettled = receipt_ref(state="UNREADABLE")
        for label, ref, reason in (("incomplete", incomplete, EVIDENCE_INCOMPLETE),
                                   ("malformed", malformed, EVIDENCE_MALFORMED),
                                   ("unsettled", unsettled, EVIDENCE_STATE_UNKNOWN)):
            with self.subTest(label=label):
                decision = evaluate(release_ref(), receipts={"DEV-RECEIPT-01": ref})
                self.assertEqual(decision.verdict, REFUSE_UNKNOWN)
                self.assertEqual(decision.reasons, (reason,))
        self.assertEqual(evaluate(release_ref(), receipts={"DEV-RECEIPT-01": "junk"}).verdict,
                         REFUSE_UNKNOWN)

    def test_T13_declared_source_sha_conflict_refused(self):
        decision = evaluate(release_ref(source_sha256=ALT_SHA), receipts=index())
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(decision.reasons, (SOURCE_SHA_CONFLICT,))

    def test_T14_failed_or_unexecuted_evidence_refused(self):
        failed = evaluate(release_ref(), receipts=index(rc=1))
        self.assertEqual(failed.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(failed.reasons, (EVIDENCE_FAILED,))
        unexecuted = evaluate(release_ref(), receipts=index(test_count=0))
        self.assertEqual(unexecuted.verdict, REFUSE_UNKNOWN)
        self.assertEqual(unexecuted.reasons, (EVIDENCE_NOT_EXECUTED,))

    def test_T15_conflicting_artifact_pins_refused(self):
        second = receipt_ref(receipt_id="DEV-RECEIPT-02",
                             artifact_sha256={"client_compatibility_contract.py": ALT_SHA})
        decision = evaluate(release_ref(receipts=("DEV-RECEIPT-01", "DEV-RECEIPT-02")),
                            receipts={"DEV-RECEIPT-01": receipt_ref(),
                                      "DEV-RECEIPT-02": second})
        self.assertEqual(decision.verdict, REFUSE_INCOMPATIBLE)
        self.assertEqual(decision.reasons, (EVIDENCE_CONFLICT,))

    def test_T12b_incomplete_pin_claim_refused_unknown(self):
        decision = evaluate(release_ref(receipt_pins={"DEV-RECEIPT-01": {"rc": 0}}),
                            receipts=index())
        self.assertEqual(decision.verdict, REFUSE_UNKNOWN)
        self.assertEqual(decision.reasons, (PIN_INCOMPLETE,))


class GuardContractTests(unittest.TestCase):
    def test_T16_install_refused_no_side_effects_and_scope_distinct(self):
        self.assertEqual(contract.SCOPE, "DEV_CANDIDATE_ONLY")
        self.assertEqual(set(contract.DISTINCT_FROM), {"B40-inventory", "B74-staging"})
        with self.assertRaises(contract.Refusal) as caught:
            install()
        self.assertEqual(str(caught.exception), NO_INSTALL)
        with tempfile.TemporaryDirectory(prefix="b76-m01-") as tmp:
            before = sorted(os.listdir(tmp))
            full = evaluate(release_ref(), receipts=index())
            read_only = evaluate(release_ref(schema=2, capability_revision=2), receipts=index())
            refused = evaluate(release_ref(schema=4), receipts=index())
            self.assertEqual(sorted(os.listdir(tmp)), before)
        for decision in (full, read_only, refused):
            self.assertEqual(decision.install, NO_INSTALL)
            self.assertFalse(decision.permits("install"))
            self.assertFalse(decision.permits("activate"))
        self.assertEqual(full.mode, MODE_FULL)
        self.assertNotIn("install", full.capabilities)

    def test_T17_hostile_refs_are_data_and_never_crash(self):
        hostile = (None, 0, "release", [], {}, {"version": 123},
                   {"version": "1.2.3", "schema": "three", "capability_revision": 3},
                   {"version": "1.2.3", "schema": 3, "capability_revision": 3, "receipts": "x"},
                   {"version": "1.2.3", "schema": 0, "capability_revision": 3},
                   {"version": "1.2.3", "schema": 3, "capability_revision": 3,
                    "receipts": (b"raw",), "source_sha256": "zz"},
                   {"version": "1.2.3.4", "schema": 3, "capability_revision": 3})
        for ref in hostile:
            with self.subTest(ref=ref):
                decision = evaluate(ref, receipts=index())
                self.assertFalse(decision.admitted)
                self.assertIn(decision.verdict, (REFUSE_INCOMPATIBLE, REFUSE_PENDING,
                                                REFUSE_UNKNOWN))
                self.assertEqual(decision.install, NO_INSTALL)
        self.assertEqual(evaluate(release_ref(), receipts=42).verdict, REFUSE_UNKNOWN)
        self.assertEqual(evaluate(release_ref(), receipts={"DEV-RECEIPT-01": 42}).verdict,
                         REFUSE_UNKNOWN)
        duplicated = evaluate(release_ref(receipts=("DEV-RECEIPT-01", "DEV-RECEIPT-01")),
                              receipts=index())
        self.assertTrue(duplicated.admitted)
        self.assertEqual(duplicated.evidence, ("DEV-RECEIPT-01",))
        self.assertEqual(parse_receipt({"task_id": "x"}), (None, (EVIDENCE_INCOMPLETE,)))
        self.assertEqual(parse_receipt(5), (None, (EVIDENCE_MALFORMED,)))
        self.assertEqual(parse_receipt(release_ref()), (None, (EVIDENCE_INCOMPLETE,)))
        self.assertIn(VERSION_REF_MALFORMED, evaluate({"version": 123}).reasons)
        self.assertIn(SCHEMA_REF_MALFORMED, evaluate({"version": "1.2.3", "schema": "3"}).reasons)
        self.assertIn(CAPABILITY_REF_MALFORMED, evaluate({"version": "1.2.3", "schema": 3}).reasons)
        self.assertIn(RELEASE_REF_MALFORMED, evaluate([]).reasons)

    def test_T18_malformed_contract_refused_at_construction(self):
        for args, kwargs in (((3, 1, 1, 3), {}), ((1, 3, 2, 3), {}),
                             ((1, 3, 3, 3), {"capabilities_by_revision":
                                             {3: frozenset({"read_status"})}}),
                             ((1, 3, 3, 1), {"capabilities_by_revision":
                                             {1: frozenset({"read_status", "install"})}}),
                             ((1, 3, 3, 3), {"no_install_capabilities": frozenset()}),
                             ((1, 3, 3, 3), {"read_only_capabilities": frozenset({"ghost"})}),
                             ((0, 3, 3, 3), {})):
            with self.subTest(args=args, kwargs=kwargs):
                with self.assertRaises(contract.Refusal):
                    SchemaSupport(*args, **kwargs)
        self.assertIsNotNone(SchemaSupport(min_schema=2, max_schema=3, current_schema=3,
                                           capability_revision=3))


if __name__ == "__main__":
    unittest.main()
