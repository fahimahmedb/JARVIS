"""Acceptance tests for the candidate phase-receipt telemetry contract.

Scope: DEV candidate only. Every fixture below is a synthetic, in-memory
phase payload shaped like the stdout of learning_probe.step(); no subprocess,
no network, no model, no persistence and no HOME/JARVIS_HOME state is read or
written. Run from the repository root with the Controller's exact unittest
discovery command.

Covered acceptance:
* train/use results identified explicitly per family, lesson tid, program
  digest, model_calls=0 identity, unseen/negative derived from observations;
* synthetic train over three families and use over three points per family,
  negative control then retirement: phase order, exact coverage, no double
  counting, program continuity;
* rc=0 without a complete observation, duplicated receipt, omitted family,
  changed digest or non-zero model call => incomplete, never pass;
* epoch/build change between phases or unproven retirement => incomplete.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v30_owner_probe_phase_receipt_exact_counts import (
    FAMILIES,
    INCOMPLETE,
    NEGATIVE_KINDS,
    PASS,
    PHASES,
    SCHEMA,
    UNSEEN_POINTS,
    evaluate_phase_receipts,
    phase_stdout,
    probe_source_concordance,
    run_phases,
    train_receipt,
    use_receipt,
)

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONVERSATION = ROOT / "deploy" / "conversation"
CANDIDATE = pathlib.Path(__file__).resolve().parent / (
    "v30_owner_probe_phase_receipt_exact_counts.py"
)
EPOCH = 4242
BUILD = "skills-release:probe-30"


def tid(*parts):
    """Deterministic synthetic turn id (32 hex chars, like token_hex(16))."""
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:32]


def program(family):
    """Deterministic synthetic program digest (64 hex chars)."""
    return hashlib.sha256(("program:" + family).encode()).hexdigest()


def train_receipts(families=FAMILIES, *, epoch=EPOCH, build=BUILD, seq_base=0):
    return [
        train_receipt(
            family,
            epoch=epoch,
            build=build,
            lesson_tid=tid("train", family),
            program=program(family),
            control_tid=tid("control", family),
            seq=seq_base + i,
        )
        for i, family in enumerate(families)
    ]


def use_receipts(
    families=FAMILIES,
    *,
    epoch=EPOCH,
    build=BUILD,
    seq_base=10,
    absent_verified=True,
):
    receipts = []
    for i, family in enumerate(families):
        points = [(x, y, tid("point", family, x, y)) for x, y in UNSEEN_POINTS]
        receipts.append(
            use_receipt(
                family,
                epoch=epoch,
                build=build,
                lesson_tid=tid("train", family),
                program=program(family),
                points=points,
                retirement_tid=tid("retire", family),
                seq=seq_base + i,
                absent_verified=absent_verified,
            )
        )
    return receipts


def payload(phase, receipts, *, epoch=EPOCH, build=BUILD):
    return json.loads(phase_stdout(phase, receipts, epoch=epoch, build=build))


def output(phase, body, rc=0):
    stdout = body if isinstance(body, str) else json.dumps(body)
    return {"phase": phase, "rc": rc, "stdout": stdout}


def evaluate(train, use, *, epoch=EPOCH, build=BUILD, families=FAMILIES):
    return evaluate_phase_receipts(
        [output("train", train), output("use", use)],
        families=families,
        epoch=epoch,
        build=build,
    )


class DerivedCounts(unittest.TestCase):
    """Counters come from the observations, never from final constants."""

    EXPECTED_UNSEEN = len(FAMILIES) * len(UNSEEN_POINTS)
    EXPECTED_NEGATIVE = len(FAMILIES) * len(NEGATIVE_KINDS)

    def test_positive_three_families_three_points_exact_counts(self):
        report = evaluate(payload("train", train_receipts()), payload("use", use_receipts()))
        self.assertEqual(report["result"], PASS)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["phases"], ["train", "use"])
        self.assertEqual(report["families"], list(FAMILIES))
        self.assertEqual(self.EXPECTED_UNSEEN, 9)
        self.assertEqual(self.EXPECTED_NEGATIVE, 6)
        self.assertEqual(report["unseen"], 9)
        self.assertEqual(report["negative"], 6)
        self.assertEqual(report["expected_unseen"], 9)
        self.assertEqual(report["expected_negative"], 6)
        self.assertTrue(report["continuity"])

    def test_train_and_use_results_identified_per_family(self):
        report = evaluate(payload("train", train_receipts()), payload("use", use_receipts()))
        self.assertEqual(sorted(report["per_family"]), sorted(FAMILIES))
        for family in FAMILIES:
            row = report["per_family"][family]
            self.assertTrue(row["train"], family)
            self.assertTrue(row["use"], family)
            self.assertEqual(row["lesson_tid"], tid("train", family))
            self.assertEqual(row["program"], program(family))
            self.assertTrue(row["continuity"], family)

    def test_unseen_derived_from_observation_not_constant(self):
        use = payload("use", use_receipts())
        use["receipts"][0]["points"].pop(1)
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["unseen"], 8)
        self.assertEqual(report["expected_unseen"], 9)
        self.assertNotEqual(report["result"], PASS)
        self.assertIn("COVERAGE_MISMATCH", report["errors"])

    def test_negative_derived_from_observation_not_constant(self):
        use = payload("use", use_receipts())
        use["receipts"][2]["retirement"]["absent_verified"] = False
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["negative"], 5)
        self.assertEqual(report["expected_negative"], 6)
        self.assertNotEqual(report["result"], PASS)
        self.assertIn("RETIREMENT_UNPROVEN", report["errors"])

    def test_omitted_family_shifts_both_counters(self):
        use = payload("use", use_receipts(families=("surface", "stock")))
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["unseen"], 6)
        self.assertEqual(report["negative"], 5)
        self.assertIn("FAMILY_OMITTED", report["errors"])
        self.assertEqual(report["per_family"]["charge"]["use"], False)
        self.assertEqual(report["result"], INCOMPLETE)


class PhaseOrderAndContinuity(unittest.TestCase):
    def test_phase_order_train_then_use(self):
        report = evaluate(payload("train", train_receipts()), payload("use", use_receipts()))
        self.assertEqual(report["phases"], list(PHASES))
        self.assertNotIn("PHASE_ORDER", report["errors"])
        self.assertEqual(report["result"], PASS)

    def test_reversed_phase_outputs_are_incomplete(self):
        report = evaluate_phase_receipts(
            [
                output("use", payload("use", use_receipts())),
                output("train", payload("train", train_receipts())),
            ],
            epoch=EPOCH,
            build=BUILD,
        )
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_ORDER", report["errors"])

    def test_missing_use_phase_is_incomplete(self):
        report = evaluate_phase_receipts(
            [output("train", payload("train", train_receipts()))],
            epoch=EPOCH,
            build=BUILD,
        )
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_ORDER", report["errors"])

    def test_receipt_sequence_order_is_enforced(self):
        use = payload("use", use_receipts(seq_base=0))
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_ORDER", report["errors"])

    def test_program_continuity_proven_across_phases(self):
        report = evaluate(payload("train", train_receipts()), payload("use", use_receipts()))
        self.assertTrue(report["continuity"])
        for family in FAMILIES:
            row = report["per_family"][family]
            self.assertEqual(row["program"], program(family))
            self.assertEqual(row["lesson_tid"], tid("train", family))
            self.assertTrue(row["continuity"])

    def test_changed_digest_breaks_continuity(self):
        use = payload("use", use_receipts())
        use["receipts"][0]["program"] = "0" * 64
        for point in use["receipts"][0]["points"]:
            point["program"] = "0" * 64
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("DIGEST_MISMATCH", report["errors"])
        self.assertFalse(report["per_family"]["surface"]["continuity"])

    def test_changed_lesson_tid_breaks_continuity(self):
        use = payload("use", use_receipts())
        receipt = use["receipts"][0]
        receipt["lesson_tid"] = tid("train", "surface", "altered")
        receipt["receipt_id"] = "use:surface:" + receipt["lesson_tid"]
        for point in receipt["points"]:
            point["lesson"] = receipt["lesson_tid"]
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("LESSON_TID_MISMATCH", report["errors"])
        self.assertFalse(report["per_family"]["surface"]["continuity"])


class IncompleteNeverPass(unittest.TestCase):
    """Every incomplete observation must block the qualification."""

    def test_rc_zero_stdout_not_json_is_incomplete(self):
        report = evaluate(
            payload("train", train_receipts()), '{"schema": "%s", "truncated' % SCHEMA
        )
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_OUTPUT_MALFORMED", report["errors"])

    def test_rc_zero_without_receipts_is_incomplete(self):
        use = payload("use", [])
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("FAMILY_OMITTED", report["errors"])
        self.assertEqual(report["unseen"], 0)

    def test_rc_zero_receipts_not_a_list_is_incomplete(self):
        use = payload("use", [])
        use["receipts"] = {"family": "surface"}
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_INCOMPLETE", report["errors"])

    def test_rc_nonzero_is_incomplete(self):
        report = evaluate_phase_receipts(
            [
                output("train", payload("train", train_receipts())),
                output("use", payload("use", use_receipts()), rc=1),
            ],
            epoch=EPOCH,
            build=BUILD,
        )
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_RC_NONZERO", report["errors"])
        self.assertEqual(report["unseen"], 0)

    def test_duplicated_receipt_is_incomplete_without_double_counting(self):
        train = payload("train", train_receipts())
        train["receipts"].append(dict(train["receipts"][0]))
        report = evaluate(train, payload("use", use_receipts()))
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("DUPLICATE_RECEIPT", report["errors"])
        self.assertEqual(report["unseen"], 9)
        self.assertEqual(report["negative"], 6)

    def test_receipt_id_reused_across_phases_is_incomplete(self):
        train = payload("train", train_receipts())
        use = payload("use", use_receipts())
        use["receipts"][0]["receipt_id"] = train["receipts"][0]["receipt_id"]
        report = evaluate(train, use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("DUPLICATE_RECEIPT", report["errors"])

    def test_repeated_unseen_point_is_double_counting(self):
        use = payload("use", use_receipts())
        points = use["receipts"][0]["points"]
        points[1] = dict(points[0])
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("DOUBLE_COUNTING", report["errors"])
        self.assertEqual(report["unseen"], 8)
        self.assertIn("COVERAGE_MISMATCH", report["errors"])

    def test_unexpected_family_is_incomplete(self):
        use = payload("use", use_receipts())
        ghost = dict(use["receipts"][0])
        ghost["family"] = "ghost"
        use["receipts"].append(ghost)
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("FAMILY_UNEXPECTED", report["errors"])

    def test_model_calls_non_zero_on_receipt_is_incomplete(self):
        train = payload("train", train_receipts())
        train["receipts"][0]["model_calls"] = 1
        report = evaluate(train, payload("use", use_receipts()))
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("MODEL_CALLS_NONZERO", report["errors"])

    def test_model_calls_non_zero_on_unseen_point_is_incomplete(self):
        use = payload("use", use_receipts())
        use["receipts"][0]["points"][0]["model_calls"] = 1
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("MODEL_CALLS_NONZERO", report["errors"])

    def test_epoch_change_between_phases_is_incomplete(self):
        use = payload("use", use_receipts(epoch=EPOCH + 1), epoch=EPOCH + 1)
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("EPOCH_CHANGED", report["errors"])
        self.assertIn("EPOCH_MISMATCH", report["errors"])

    def test_build_change_between_phases_is_incomplete(self):
        use = payload(
            "use", use_receipts(build=BUILD + "-other"), build=BUILD + "-other"
        )
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("BUILD_CHANGED", report["errors"])
        self.assertIn("BUILD_MISMATCH", report["errors"])

    def test_unproven_retirement_is_incomplete(self):
        use = payload("use", use_receipts(absent_verified=False))
        report = evaluate(payload("train", train_receipts()), use)
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("RETIREMENT_UNPROVEN", report["errors"])
        self.assertEqual(report["negative"], 3)

    def test_failed_train_control_is_incomplete(self):
        train = payload("train", train_receipts())
        train["receipts"][0]["control"]["outcome"] = "accepted"
        report = evaluate(train, payload("use", use_receipts()))
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("NEGATIVE_CONTROL_INVALID", report["errors"])
        self.assertEqual(report["negative"], 5)


class SyntheticIntegration(unittest.TestCase):
    """periodic()-shaped orchestration with a deterministic fake runner."""

    def runner_factory(self, calls, *, train_body=None, use_body=None, use_rc=0):
        def runner(phase, carry):
            calls.append((phase, sorted(carry)))
            if phase == "train":
                return 0, train_body or phase_stdout(
                    "train", train_receipts(), epoch=EPOCH, build=BUILD
                )
            self.assertEqual(carry.get("phase"), "train")
            return use_rc, use_body or phase_stdout(
                "use", use_receipts(), epoch=EPOCH, build=BUILD
            )

        return runner

    def test_full_train_then_use_run_passes_with_derived_counts(self):
        calls = []
        report = run_phases(
            self.runner_factory(calls), epoch=EPOCH, build=BUILD
        )
        self.assertEqual([c[0] for c in calls], list(PHASES))
        self.assertEqual(report["result"], PASS)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["unseen"], 9)
        self.assertEqual(report["negative"], 6)
        self.assertTrue(report["continuity"])

    def test_runner_rc_zero_with_incomplete_use_output_is_incomplete(self):
        calls = []
        truncated = phase_stdout("use", use_receipts()[:-1], epoch=EPOCH, build=BUILD)
        report = run_phases(
            self.runner_factory(calls, use_body=truncated), epoch=EPOCH, build=BUILD
        )
        self.assertEqual([c[0] for c in calls], list(PHASES))
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("FAMILY_OMITTED", report["errors"])

    def test_runner_non_zero_rc_never_passes(self):
        calls = []
        report = run_phases(
            self.runner_factory(calls, use_rc=7), epoch=EPOCH, build=BUILD
        )
        self.assertEqual(report["result"], INCOMPLETE)
        self.assertIn("PHASE_RC_NONZERO", report["errors"])


class VersionedSourceConcordance(unittest.TestCase):
    """Read-only concordance with the versioned base interfaces."""

    def test_concordance_with_learning_probe_sources(self):
        source = (CONVERSATION / "learning_probe.py").read_text(encoding="utf-8")
        checks = probe_source_concordance(source)
        self.assertEqual(
            checks,
            {
                "families": True,
                "unseen_points": True,
                "phases": True,
                "hardcoded_counters": True,
            },
        )

    def test_concordance_with_learning_and_existing_probe_tests(self):
        learning = (CONVERSATION / "learning.py").read_text(encoding="utf-8")
        self.assertIn("INSERT INTO lessons", learning)
        self.assertIn("def digest(", learning)
        existing = (CONVERSATION / "test_learning_probe.py").read_text(encoding="utf-8")
        self.assertIn("probe.periodic", existing)
        self.assertIn("probe.admitted", existing)

    def test_candidate_is_isolated_and_derives_its_counters(self):
        source = CANDIDATE.read_text(encoding="utf-8")
        for banned in (
            "import chat",
            "import os",
            "import socket",
            "import subprocess",
            "import sqlite3",
            "JARVIS_HOME",
        ):
            self.assertNotIn(banned, source)
        self.assertIsNone(re.search(r"unseen\s*=\s*9", source))
        self.assertIsNone(re.search(r"negative\s*=\s*6", source))
        self.assertIn("import json", source)
        self.assertIn("NEGATIVE_KINDS", source)


if __name__ == "__main__":
    unittest.main()
