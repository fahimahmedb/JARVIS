"""Adversarial unittest suite for the V27 R08 recovery/rollback matrix.

Covers, with zero skipped tests:
  * nominal matrix construction (bounded, complete, deterministic),
  * boundary conditions (bounds, thresholds, checkpoint edges, schema edges),
  * adversarial/negative paths: unbounded input, duplicate ids, missing
    categories, missing negative evidence, receipt-free coverage claims,
    smuggled proposal decisions, conflicting replays, schema-ahead entries,
    NaN values, tampered matrix bindings, invalid checkpoints,
  * source-backed interface match: every built-in case targets a function that
    really exists in the inspected integration target files.

The sibling module is imported via an explicit sys.path insert so
``unittest discover`` never raises ModuleNotFoundError.
"""
import math
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_design_adversarial_recovery_rollback_matrix as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]

GOOD_RECEIPT = "sha256:bada15cddff03bf1b49f595d065548d5ddfdb269"

DECLARED = 1


def make_case(case_id, category, receipt=None, **overrides):
    """Valid FailureMode factory with overridable text fields."""
    base = {
        "case_id": case_id,
        "category": category,
        "target_path": m.TARGET_HOST_HEALTH,
        "target_function": "build_snapshot",
        "scenario": "Deterministic restart of the collector on identical readings.",
        "observable_acceptance": "Identical inputs reproduce the identical snapshot binding.",
        "negative_path_evidence": "A missing probe yields UNKNOWN, never a fabricated heartbeat.",
        "receipt": receipt,
    }
    base.update(overrides)
    return m.FailureMode(**base)


def one_case_per_category(receipt=None):
    return [
        make_case(f"nominal-{category.lower()}", category, receipt=receipt)
        for category in m.CATEGORIES
    ]


def journal(entries=None):
    if entries is None:
        entries = [
            {"op_id": "op-1", "schema_version": 1, "value": 10},
            {"op_id": "op-2", "schema_version": 1, "value": 20},
            {"op_id": "op-3", "schema_version": 1, "value": 30},
        ]
    return entries


class MatrixConstructionTest(unittest.TestCase):
    """Nominal and bounded construction of the failure-mode matrix."""

    def test_builtin_cases_cover_all_four_categories(self):
        cases = m.builtin_cases()
        self.assertEqual(len(cases), 12)
        categories = {case.category for case in cases}
        self.assertEqual(categories, set(m.CATEGORIES))

    def test_builtin_matrix_builds(self):
        report = m.build_matrix(m.builtin_cases())
        self.assertEqual(report["schema"], m.SCHEMA)
        self.assertEqual(report["case_count"], 12)
        self.assertEqual(sum(report["category_counts"].values()), 12)
        for category in m.CATEGORIES:
            self.assertGreaterEqual(report["category_counts"][category], 1)
        self.assertEqual(report["source_refs"], list(m.SOURCE_REFS))
        self.assertEqual(len(report["matrix_sha256"]), 64)

    def test_builtin_matrix_claims_no_coverage_without_receipt(self):
        report = m.build_matrix(m.builtin_cases())
        self.assertEqual(report["status"], m.STATUS_EVIDENCE_ABSENT)
        self.assertEqual(report["coverage"], {"verified": 0, "unverified": 12})
        for case in report["cases"]:
            self.assertEqual(case["coverage"], m.COVERAGE_UNVERIFIED)
            self.assertIsNone(case["receipt"])

    def test_build_matrix_is_deterministic(self):
        first = m.build_matrix(m.builtin_cases())
        second = m.build_matrix(list(m.builtin_cases()))
        self.assertEqual(first, second)
        self.assertEqual(first["matrix_sha256"], second["matrix_sha256"])

    def test_build_matrix_accepts_generator_input(self):
        report = m.build_matrix(case for case in m.builtin_cases())
        self.assertEqual(report["case_count"], 12)

    def test_build_matrix_sorts_case_ids(self):
        report = m.build_matrix(m.builtin_cases())
        ids = [case["case_id"] for case in report["cases"]]
        self.assertEqual(ids, sorted(ids))

    def test_status_evidence_present_when_all_receipted(self):
        report = m.build_matrix(one_case_per_category(receipt=GOOD_RECEIPT))
        self.assertEqual(report["status"], m.STATUS_EVIDENCE_PRESENT)
        self.assertEqual(report["coverage"], {"verified": 4, "unverified": 0})

    def test_status_evidence_partial_on_mixed_receipts(self):
        cases = one_case_per_category(receipt=GOOD_RECEIPT)
        cases.append(make_case("unreceipted-extra", m.CATEGORY_RESTART))
        report = m.build_matrix(cases)
        self.assertEqual(report["status"], m.STATUS_EVIDENCE_PARTIAL)
        self.assertEqual(report["coverage"], {"verified": 4, "unverified": 1})

    def test_matrix_payload_excludes_binding(self):
        report = m.build_matrix(m.builtin_cases())
        payload = m.matrix_payload(report)
        self.assertNotIn("matrix_sha256", payload)
        self.assertIn("cases", payload)


class MatrixBindingTest(unittest.TestCase):
    """Tampering with a built report must break its binding."""

    def test_binding_verifies_on_untampered_report(self):
        report = m.build_matrix(m.builtin_cases())
        self.assertTrue(m.verify_matrix_binding(report))

    def test_binding_fails_when_count_tampered(self):
        report = m.build_matrix(m.builtin_cases())
        report["case_count"] = 999
        self.assertFalse(m.verify_matrix_binding(report))

    def test_binding_fails_when_case_text_tampered(self):
        report = m.build_matrix(m.builtin_cases())
        report["cases"][0]["observable_acceptance"] = "always passes"
        self.assertFalse(m.verify_matrix_binding(report))

    def test_binding_fails_when_key_removed(self):
        report = m.build_matrix(m.builtin_cases())
        del report["matrix_sha256"]
        self.assertFalse(m.verify_matrix_binding(report))

    def test_binding_rejects_non_mapping(self):
        self.assertFalse(m.verify_matrix_binding("not-a-report"))
        self.assertFalse(m.verify_matrix_binding(None))
        self.assertFalse(m.verify_matrix_binding({}))


class CaseValidationTest(unittest.TestCase):
    """FailureMode refuses structurally invalid or evidence-less cases."""

    def test_invalid_case_id_rejected(self):
        for bad in ("", "bad id", "-leading", "x" * 97):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    make_case(bad, m.CATEGORY_RESTART)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASE_ID)

    def test_invalid_category_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("cat-1", "RESTARTED")
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CATEGORY)

    def test_unknown_target_path_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("tgt-1", m.CATEGORY_RESTART, target_path="candidate_next/r09/x.py")
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_TARGET)

    def test_invalid_target_function_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("fn-1", m.CATEGORY_RESTART, target_function="bad fn()")
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_TARGET_FUNCTION)

    def test_empty_negative_evidence_is_missing_not_waivable(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("ne-1", m.CATEGORY_RESTART, negative_path_evidence="")
        self.assertEqual(ctx.exception.reason, m.ERROR_MISSING_NEGATIVE_EVIDENCE)
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("ne-2", m.CATEGORY_RESTART, negative_path_evidence="   ")
        self.assertEqual(ctx.exception.reason, m.ERROR_MISSING_NEGATIVE_EVIDENCE)

    def test_whitespace_padded_evidence_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("ne-3", m.CATEGORY_RESTART, observable_acceptance=" padded ")
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_TEXT)

    def test_oversized_text_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case(
                "big-1",
                m.CATEGORY_RESTART,
                scenario="x" * (m.MAX_TEXT_LENGTH + 1),
            )
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_TEXT)

    def test_non_string_text_rejected(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            make_case("bad-text", m.CATEGORY_RESTART, scenario=123)
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_TEXT)

    def test_invalid_receipt_rejected(self):
        for bad in ("has space", " leading", "x" * 201, "!!"):
            with self.subTest(bad=bad[:20]):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    make_case(f"receipt-{len(bad)}", m.CATEGORY_RESTART, receipt=bad)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_RECEIPT)

    def test_coverage_requires_source_backed_receipt(self):
        bare = make_case("cov-1", m.CATEGORY_RESTART)
        self.assertEqual(bare.coverage_status, m.COVERAGE_UNVERIFIED)
        self.assertTrue(bare.is_uncovered)
        backed = make_case("cov-2", m.CATEGORY_RESTART, receipt=GOOD_RECEIPT)
        self.assertEqual(backed.coverage_status, m.COVERAGE_VERIFIED)
        self.assertFalse(backed.is_uncovered)
        path_backed = make_case(
            "cov-3", m.CATEGORY_RESTART, receipt="candidate_next/m01/v27_host_health_telemetry.py@45338be"
        )
        self.assertEqual(path_backed.coverage_status, m.COVERAGE_VERIFIED)

    def test_as_dict_carries_negative_evidence_and_coverage(self):
        payload = make_case("dict-1", m.CATEGORY_ROLLBACK).as_dict()
        self.assertEqual(payload["coverage"], m.COVERAGE_UNVERIFIED)
        self.assertTrue(payload["negative_path_evidence"])
        self.assertTrue(payload["observable_acceptance"])


class MatrixBoundaryTest(unittest.TestCase):
    """Bounds and structural refusals of build_matrix."""

    def test_rejects_non_iterable_inputs(self):
        for bad in (None, 42, "cases", b"bytes", {"cases": []}):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.build_matrix(bad)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASES)

    def test_rejects_non_failure_mode_members(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.build_matrix(["not-a-case"])
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASES)

    def test_rejects_over_bound_case_count(self):
        bulk = [
            make_case(f"bulk-{i:03d}", m.CATEGORIES[i % len(m.CATEGORIES)])
            for i in range(m.MAX_MATRIX_CASES + 1)
        ]
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.build_matrix(bulk)
        self.assertEqual(ctx.exception.reason, m.ERROR_LIMIT_EXCEEDED)

    def test_accepts_exactly_the_bound(self):
        bulk = [
            make_case(f"bulk-{i:03d}", m.CATEGORIES[i % len(m.CATEGORIES)])
            for i in range(m.MAX_MATRIX_CASES)
        ]
        report = m.build_matrix(bulk)
        self.assertEqual(report["case_count"], m.MAX_MATRIX_CASES)

    def test_rejects_duplicate_case_id(self):
        cases = one_case_per_category()
        cases.append(make_case(cases[0].case_id, m.CATEGORY_SCHEMA_BOUNDARY))
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.build_matrix(cases)
        self.assertEqual(ctx.exception.reason, m.ERROR_DUPLICATE_CASE_ID)

    def test_rejects_missing_category(self):
        only_restart = [make_case("r-1", m.CATEGORY_RESTART)]
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.build_matrix(only_restart)
        self.assertEqual(ctx.exception.reason, m.ERROR_MISSING_CATEGORY)

    def test_rejects_empty_matrix(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.build_matrix([])
        self.assertEqual(ctx.exception.reason, m.ERROR_MISSING_CATEGORY)


class UncoveredMappingTest(unittest.TestCase):
    """Each uncovered function maps to acceptance AND negative evidence."""

    def test_mapping_from_case_iterable_groups_and_preserves(self):
        mapping = m.map_uncovered_functions(m.builtin_cases())
        self.assertIsInstance(mapping, tuple)
        self.assertEqual(len(mapping), 11)  # 12 cases, build_snapshot covered twice
        keys = [(item["target_path"], item["target_function"]) for item in mapping]
        self.assertEqual(keys, sorted(keys))
        seen_cases = 0
        for item in mapping:
            self.assertEqual(item["coverage"], m.COVERAGE_UNVERIFIED)
            self.assertIn(item["target_path"], m.INTEGRATION_TARGETS)
            self.assertTrue(item["cases"])
            for case in item["cases"]:
                seen_cases += 1
                self.assertTrue(case["case_id"])
                self.assertIn(case["category"], m.CATEGORIES)
                self.assertTrue(case["observable_acceptance"].strip())
                self.assertTrue(case["negative_path_evidence"].strip())
        self.assertEqual(seen_cases, 12)

    def test_mapping_from_matrix_report_roundtrip(self):
        report = m.build_matrix(m.builtin_cases())
        self.assertEqual(m.map_uncovered_functions(report), m.map_uncovered_functions(m.builtin_cases()))

    def test_mapping_excludes_receipt_backed_cases(self):
        receipted = one_case_per_category(receipt=GOOD_RECEIPT)
        self.assertEqual(m.map_uncovered_functions(receipted), ())

    def test_mapping_keeps_only_uncovered_subset(self):
        cases = one_case_per_category(receipt=GOOD_RECEIPT)
        cases.append(make_case("still-uncovered", m.CATEGORY_IDEMPOTENCY))
        mapping = m.map_uncovered_functions(cases)
        self.assertEqual(len(mapping), 1)
        self.assertEqual(len(mapping[0]["cases"]), 1)
        self.assertEqual(mapping[0]["cases"][0]["case_id"], "still-uncovered")

    def test_mapping_is_deterministic(self):
        first = m.map_uncovered_functions(m.builtin_cases())
        second = m.map_uncovered_functions(list(reversed(list(m.builtin_cases()))))
        self.assertEqual(first, second)

    def test_mapping_rejects_invalid_inputs(self):
        for bad in (None, "cases", 42, ["not-a-case"], {}):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.map_uncovered_functions(bad)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASES)

    def test_mapping_rejects_incomplete_payload(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.map_uncovered_functions({"cases": [{"case_id": "only-id"}]})
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASES)

    def test_mapping_rejects_non_mapping_payload_member(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.map_uncovered_functions({"cases": ["not-a-payload"]})
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CASES)


class ProposalGateTest(unittest.TestCase):
    """Negative acceptance: paid-tier work needs a DISTINCT reliability gap."""

    def test_local_dev_proposal_admitted(self):
        decision = m.evaluate_proposal(
            {"title": "tighten restart fixture", "requires_paid_tier": False}
        )
        self.assertEqual(decision["decision"], m.DECISION_ADMITTED)
        self.assertEqual(decision["reason"], m.REASON_LOCAL_DEV_ADMISSIBLE)

    def test_paid_tier_without_gap_rejected(self):
        decision = m.evaluate_proposal(
            {"title": "buy paid model run", "requires_paid_tier": True}
        )
        self.assertEqual(decision["decision"], m.DECISION_REJECTED)
        self.assertEqual(decision["reason"], m.REASON_PAID_TIER_WITHOUT_DISTINCT_GAP)

    def test_paid_tier_with_blank_gap_rejected(self):
        for gap in ("", None):
            with self.subTest(gap=gap):
                decision = m.evaluate_proposal(
                    {
                        "title": "buy paid model run",
                        "requires_paid_tier": True,
                        "reliability_gap": gap,
                    }
                )
                self.assertEqual(decision["decision"], m.DECISION_REJECTED)
                self.assertEqual(
                    decision["reason"], m.REASON_PAID_TIER_WITHOUT_DISTINCT_GAP
                )

    def test_paid_tier_with_known_gap_rejected_as_not_distinct(self):
        decision = m.evaluate_proposal(
            {
                "title": "same old gap",
                "requires_paid_tier": True,
                "reliability_gap": "Oracle ARM RAM pressure during C2 replay",
            },
            known_gaps=["oracle arm ram pressure during c2 replay"],
        )
        self.assertEqual(decision["decision"], m.DECISION_REJECTED)
        self.assertEqual(decision["reason"], m.REASON_PAID_TIER_WITHOUT_DISTINCT_GAP)
        self.assertIn("not distinct", decision["detail"])

    def test_paid_tier_with_novel_gap_escalates_never_approves(self):
        decision = m.evaluate_proposal(
            {
                "title": "novel gap",
                "requires_paid_tier": True,
                "reliability_gap": "rollback journal loses op ordering under concurrent writers",
            },
            known_gaps=["oracle arm ram pressure during c2 replay"],
        )
        self.assertEqual(decision["decision"], m.DECISION_ESCALATE)
        self.assertEqual(decision["reason"], m.REASON_PAID_TIER_REQUIRES_OWNER)
        self.assertNotEqual(decision["decision"], m.DECISION_ADMITTED)

    def test_rejects_non_mapping_proposal(self):
        for bad in (None, "proposal", 7, ["title"]):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.evaluate_proposal(bad)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)

    def test_rejects_smuggled_decision_keys(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.evaluate_proposal(
                {"title": "sneaky", "requires_paid_tier": False, "approved": True}
            )
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)

    def test_rejects_non_bool_paid_flag(self):
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.evaluate_proposal({"title": "x", "requires_paid_tier": "yes"})
        self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)

    def test_rejects_missing_or_oversized_title(self):
        for title in ("", "  ", None, "x" * (m.MAX_TITLE_LENGTH + 1), " padded "):
            with self.subTest(title=title):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.evaluate_proposal({"title": title})
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)

    def test_rejects_untrimmed_or_oversized_gap(self):
        for gap in (" padded ", "x" * (m.MAX_PROPOSAL_GAP_LENGTH + 1), 42):
            with self.subTest(gap=str(gap)[:20]):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.evaluate_proposal(
                        {"title": "t", "requires_paid_tier": True, "reliability_gap": gap}
                    )
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)

    def test_rejects_invalid_known_gaps(self):
        for bad in ("one gap", ["ok", ""], [42], [None]):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.evaluate_proposal(
                        {"title": "t", "requires_paid_tier": False}, known_gaps=bad
                    )
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_PROPOSAL)


class ReplayNominalTest(unittest.TestCase):
    """Restart-recovery oracle: deterministic, ordered, bound-checked."""

    def test_nominal_replay_applies_in_order(self):
        report = m.replay_journal(journal(), declared_schema_version=DECLARED)
        self.assertEqual(report["status"], m.STATUS_OK)
        self.assertEqual(report["applied"], ["op-1", "op-2", "op-3"])
        self.assertEqual(report["state"], {"op-1": 10, "op-2": 20, "op-3": 30})
        self.assertEqual(report["skipped_duplicates"], [])
        self.assertEqual(report["rejected"], [])
        self.assertEqual(report["counts"]["applied"], 3)
        self.assertEqual(report["declared_schema_version"], DECLARED)
        self.assertEqual(len(report["state_sha256"]), 64)

    def test_replay_is_deterministic(self):
        first = m.replay_journal(journal(), declared_schema_version=DECLARED)
        second = m.replay_journal(journal(), declared_schema_version=DECLARED)
        self.assertEqual(first, second)

    def test_state_binding_matches_canonical_state(self):
        report = m.replay_journal(journal(), declared_schema_version=DECLARED)
        expected = m.digest(m.canonical(report["state"]).encode("utf-8"))
        self.assertEqual(report["state_sha256"], expected)

    def test_report_is_canonical_serializable(self):
        report = m.replay_journal(journal(), declared_schema_version=DECLARED)
        self.assertEqual(m.canonical(report), m.canonical(report))

    def test_empty_journal_is_ok(self):
        report = m.replay_journal([], declared_schema_version=DECLARED)
        self.assertEqual(report["status"], m.STATUS_OK)
        self.assertEqual(report["state"], {})
        self.assertEqual(report["counts"]["applied"], 0)


class IdempotencyTest(unittest.TestCase):
    """Duplicate op_id: same value skipped, conflicting value refused."""

    def test_identical_duplicate_is_skipped(self):
        entries = journal() + [{"op_id": "op-2", "schema_version": 1, "value": 20}]
        report = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(report["status"], m.STATUS_OK)
        self.assertEqual(report["skipped_duplicates"], ["op-2"])
        self.assertEqual(report["state"], {"op-1": 10, "op-2": 20, "op-3": 30})
        self.assertEqual(report["counts"], {"applied": 3, "skipped_duplicates": 1, "rejected": 0})

    def test_conflicting_duplicate_is_refused_not_applied(self):
        entries = journal() + [{"op_id": "op-2", "schema_version": 1, "value": 999}]
        report = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(report["status"], m.STATUS_PARTIAL)
        self.assertEqual(report["state"]["op-2"], 20)  # first write wins
        self.assertEqual(len(report["rejected"]), 1)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_CONFLICTING_REPLAY)
        self.assertEqual(report["rejected"][0]["op_id"], "op-2")
        self.assertEqual(report["rejected"][0]["index"], 3)

    def test_full_replay_equals_deduped_replay_state(self):
        entries = journal() + [
            {"op_id": "op-1", "schema_version": 1, "value": 10},
            {"op_id": "op-3", "schema_version": 1, "value": 30},
        ]
        with_dupes = m.replay_journal(entries, declared_schema_version=DECLARED)
        without = m.replay_journal(journal(), declared_schema_version=DECLARED)
        self.assertEqual(with_dupes["state"], without["state"])

    def test_int_and_float_duplicate_treat_as_same_value(self):
        entries = [
            {"op_id": "op-1", "schema_version": 1, "value": 5},
            {"op_id": "op-1", "schema_version": 1, "value": 5.0},
        ]
        report = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(report["skipped_duplicates"], ["op-1"])
        self.assertEqual(report["rejected"], [])


class SchemaBoundaryTest(unittest.TestCase):
    """Entries above/below the schema boundary are refused, not migrated."""

    def test_entry_ahead_of_declared_schema_refused(self):
        entries = [{"op_id": "op-new", "schema_version": 2, "value": 1}]
        report = m.replay_journal(entries, declared_schema_version=1)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_SCHEMA_AHEAD)
        self.assertEqual(report["state"], {})
        self.assertEqual(report["status"], m.STATUS_PARTIAL)

    def test_entry_at_declared_schema_accepted(self):
        entries = [{"op_id": "op-new", "schema_version": 2, "value": 1}]
        report = m.replay_journal(entries, declared_schema_version=2)
        self.assertEqual(report["applied"], ["op-new"])
        self.assertEqual(report["rejected"], [])

    def test_entry_below_minimum_schema_refused(self):
        entries = [{"op_id": "op-old", "schema_version": 0, "value": 1}]
        report = m.replay_journal(entries, declared_schema_version=2)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_SCHEMA_TOO_OLD)
        self.assertEqual(report["state"], {})

    def test_bool_schema_version_refused(self):
        entries = [{"op_id": "op-b", "schema_version": True, "value": 1}]
        report = m.replay_journal(entries, declared_schema_version=1)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_SCHEMA_VERSION)

    def test_missing_or_non_int_declared_schema_raises(self):
        for bad in (0, -1, True, "1", 1.5, None):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.replay_journal(journal(), declared_schema_version=bad)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_SCHEMA)

    def test_mixed_batch_partially_rejected(self):
        entries = [
            {"op_id": "op-ok", "schema_version": 1, "value": 1},
            {"op_id": "op-future", "schema_version": 5, "value": 2},
            {"op_id": "op-ancient", "schema_version": -3, "value": 3},
        ]
        report = m.replay_journal(entries, declared_schema_version=1)
        self.assertEqual(report["applied"], ["op-ok"])
        self.assertEqual(
            [item["reason"] for item in report["rejected"]],
            [m.REASON_SCHEMA_AHEAD, m.REASON_SCHEMA_TOO_OLD],
        )
        self.assertEqual(report["counts"]["rejected"], 2)


class RestartResumeTest(unittest.TestCase):
    """Restart oracle: crash + resume converges to the full replay."""

    def test_resume_after_crash_equals_full_replay(self):
        entries = journal() + [{"op_id": "op-4", "schema_version": 1, "value": 40}]
        crash_at = 2
        before = m.replay_journal(entries[:crash_at], declared_schema_version=DECLARED)
        resumed = m.replay_journal(
            entries[crash_at:],
            declared_schema_version=DECLARED,
            initial_state=before["state"],
        )
        full = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(resumed["state"], full["state"])
        self.assertEqual(resumed["applied"], full["applied"][crash_at:])
        self.assertEqual(resumed["rejected"], [])

    def test_resumed_duplicate_of_crashed_run_is_skipped(self):
        before = m.replay_journal(journal(), declared_schema_version=DECLARED)
        tail = [{"op_id": "op-3", "schema_version": 1, "value": 30}]
        resumed = m.replay_journal(
            tail, declared_schema_version=DECLARED, initial_state=before["state"]
        )
        self.assertEqual(resumed["state"], before["state"])
        self.assertEqual(resumed["skipped_duplicates"], ["op-3"])
        self.assertEqual(resumed["applied"], [])

    def test_resumed_conflicting_tail_is_refused(self):
        before = m.replay_journal(journal(), declared_schema_version=DECLARED)
        tail = [{"op_id": "op-3", "schema_version": 1, "value": -1}]
        resumed = m.replay_journal(
            tail, declared_schema_version=DECLARED, initial_state=before["state"]
        )
        self.assertEqual(resumed["state"]["op-3"], 30)
        self.assertEqual(resumed["rejected"][0]["reason"], m.REASON_CONFLICTING_REPLAY)

    def test_invalid_initial_state_raises(self):
        for bad in (["not", "a", "mapping"], 42, {"bad key!": 1}, {"x": "str"}, {"x": float("nan")}, {"x": True}):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.replay_journal(
                        journal(),
                        declared_schema_version=DECLARED,
                        initial_state=bad,
                    )
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_INITIAL_STATE)

    def test_oversized_initial_state_raises(self):
        big = {f"k{i:04d}": i for i in range(m.MAX_STATE_ENTRIES + 1)}
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.replay_journal(journal(), declared_schema_version=DECLARED, initial_state=big)
        self.assertEqual(ctx.exception.reason, m.ERROR_LIMIT_EXCEEDED)


class RollbackTest(unittest.TestCase):
    """Rollback oracle: exact prefix state, checked boundaries, recovery."""

    def test_rollback_equals_prefix_replay(self):
        entries = journal() + [{"op_id": "op-4", "schema_version": 1, "value": 40}]
        report = m.rollback_journal(entries, declared_schema_version=DECLARED, checkpoint_index=2)
        self.assertEqual(report["checkpoint_index"], 2)
        self.assertEqual(report["state"], {"op-1": 10, "op-2": 20})
        prefix = m.replay_journal(entries[:2], declared_schema_version=DECLARED)
        self.assertEqual(report["state"], prefix["state"])

    def test_rollback_to_zero_is_empty_state(self):
        report = m.rollback_journal(journal(), declared_schema_version=DECLARED, checkpoint_index=0)
        self.assertEqual(report["state"], {})
        self.assertEqual(report["applied"], [])

    def test_rollback_to_full_is_full_state(self):
        entries = journal()
        report = m.rollback_journal(entries, declared_schema_version=DECLARED, checkpoint_index=len(entries))
        full = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(report["state"], full["state"])

    def test_rollback_then_reapply_recovers_full_state(self):
        entries = journal() + [{"op_id": "op-4", "schema_version": 1, "value": 40}]
        rolled = m.rollback_journal(entries, declared_schema_version=DECLARED, checkpoint_index=1)
        recovered = m.replay_journal(
            entries[1:], declared_schema_version=DECLARED, initial_state=rolled["state"]
        )
        full = m.replay_journal(entries, declared_schema_version=DECLARED)
        self.assertEqual(recovered["state"], full["state"])
        self.assertEqual(recovered["rejected"], [])

    def test_rollback_respects_schema_boundary(self):
        entries = [{"op_id": "op-x", "schema_version": 2, "value": 7}]
        report = m.rollback_journal(entries, declared_schema_version=1, checkpoint_index=1)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_SCHEMA_AHEAD)
        self.assertEqual(report["state"], {})

    def test_invalid_checkpoint_raises(self):
        entries = journal()
        for bad in (-1, len(entries) + 1, True, 1.5, None):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.rollback_journal(
                        entries, declared_schema_version=DECLARED, checkpoint_index=bad
                    )
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_CHECKPOINT)


class JournalStructuralTest(unittest.TestCase):
    """Structural refusals and per-entry soft failures of the oracle."""

    def test_non_iterable_journal_raises(self):
        for bad in (None, 42, "journal", b"journal", {"op": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(m.MatrixInputError) as ctx:
                    m.replay_journal(bad, declared_schema_version=DECLARED)
                self.assertEqual(ctx.exception.reason, m.ERROR_INVALID_JOURNAL)

    def test_oversized_journal_raises(self):
        bulk = [{"op_id": f"op-{i:04d}", "schema_version": 1, "value": i}
                for i in range(m.MAX_JOURNAL_ENTRIES + 1)]
        with self.assertRaises(m.MatrixInputError) as ctx:
            m.replay_journal(bulk, declared_schema_version=DECLARED)
        self.assertEqual(ctx.exception.reason, m.ERROR_LIMIT_EXCEEDED)

    def test_malformed_entries_recorded_not_raised(self):
        report = m.replay_journal([None, "x", ["list"], 3], declared_schema_version=DECLARED)
        self.assertEqual(report["status"], m.STATUS_PARTIAL)
        self.assertEqual(len(report["rejected"]), 4)
        for item in report["rejected"]:
            self.assertEqual(item["reason"], m.REASON_MALFORMED_ENTRY)
        self.assertEqual(report["state"], {})

    def test_invalid_op_id_recorded(self):
        for bad in ("", "has space", 42, None):
            with self.subTest(bad=bad):
                report = m.replay_journal(
                    [{"op_id": bad, "schema_version": 1, "value": 1}],
                    declared_schema_version=DECLARED,
                )
                self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_OP_ID)
                self.assertEqual(report["state"], {})

    def test_invalid_value_recorded(self):
        for bad in ("10", None, True, float("nan"), float("inf"), [1]):
            with self.subTest(bad=bad):
                report = m.replay_journal(
                    [{"op_id": "op-1", "schema_version": 1, "value": bad}],
                    declared_schema_version=DECLARED,
                )
                self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_VALUE)
                self.assertNotIn("op-1", report["state"])

    def test_missing_value_field_recorded(self):
        report = m.replay_journal(
            [{"op_id": "op-1", "schema_version": 1}], declared_schema_version=DECLARED
        )
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_VALUE)

    def test_missing_schema_field_recorded(self):
        report = m.replay_journal(
            [{"op_id": "op-1", "value": 1}], declared_schema_version=DECLARED
        )
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_SCHEMA_VERSION)

    def test_report_contains_no_nan_even_for_nan_entries(self):
        report = m.replay_journal(
            [{"op_id": "op-x", "schema_version": 1, "value": float("nan")}],
            declared_schema_version=DECLARED,
        )
        text = m.canonical(report)  # allow_nan=False would raise on any NaN
        self.assertNotIn("NaN", text)
        self.assertNotIn("nan", text)
        self.assertEqual(report["rejected"][0]["reason"], m.REASON_INVALID_VALUE)

    def test_negative_values_are_allowed_but_finite_only(self):
        report = m.replay_journal(
            [{"op_id": "op-neg", "schema_version": 1, "value": -5}],
            declared_schema_version=DECLARED,
        )
        self.assertEqual(report["state"], {"op-neg": -5})
        self.assertTrue(math.isfinite(report["state"]["op-neg"]))


class SourceBackedInterfaceTest(unittest.TestCase):
    """Every built-in case targets a function that exists in the real files."""

    @classmethod
    def setUpClass(cls):
        cls.sources = {}
        for target in m.INTEGRATION_TARGETS:
            path = REPO_ROOT / target
            cls.sources[target] = path.read_text(encoding="utf-8") if path.is_file() else None

    def test_integration_target_files_exist(self):
        for target, text in self.sources.items():
            with self.subTest(target=target):
                self.assertIsNotNone(text, f"missing integration target {target}")

    def test_every_builtin_case_target_function_exists_in_source(self):
        for case in m.builtin_cases():
            with self.subTest(case=case.case_id):
                source = self.sources[case.target_path]
                self.assertIsNotNone(source, f"missing file {case.target_path}")
                self.assertIn(f"def {case.target_function}(", source)

    def test_schema_constants_referenced_by_cases_match_sources(self):
        host = self.sources[m.TARGET_HOST_HEALTH]
        budget = self.sources[m.TARGET_CONTEXT_BUDGET]
        self.assertIn("jarvis.host_health/1", host)
        self.assertIn("jarvis.m01.context_budget_frontier/1", budget)


class ModuleHygieneTest(unittest.TestCase):
    """Public surface stays tight and exports resolve."""

    def test_all_exports_resolve(self):
        for name in m.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(m, name), f"missing export {name}")

    def test_categories_are_the_four_required_ones(self):
        self.assertEqual(
            set(m.CATEGORIES),
            {"RESTART", "ROLLBACK", "SCHEMA_BOUNDARY", "IDEMPOTENCY"},
        )

    def test_receipt_free_matrix_never_reports_verified(self):
        report = m.build_matrix(m.builtin_cases())
        self.assertEqual(report["coverage"]["verified"], 0)
        self.assertNotEqual(report["status"], m.STATUS_EVIDENCE_PRESENT)

    def test_proposal_gate_never_approves_paid_tier(self):
        decision = m.evaluate_proposal(
            {"title": "p", "requires_paid_tier": True, "reliability_gap": "novel reliability gap"}
        )
        self.assertNotEqual(decision["decision"], m.DECISION_ADMITTED)
        self.assertIn(
            decision["decision"], {m.DECISION_REJECTED, m.DECISION_ESCALATE}
        )


if __name__ == "__main__":
    unittest.main()
