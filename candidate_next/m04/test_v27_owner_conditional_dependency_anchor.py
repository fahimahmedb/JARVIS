"""Positive and adversarial checks for the conditional dependency candidate.

Run exactly:
python3 -m unittest discover -s candidate_next/m04 \
    -p test_v27_owner_conditional_dependency_anchor.py

All evidence is synthetic and in memory.  No scheduler, task store, network,
provider, or reference file is mutated.  There are deliberately no skips.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, replace
import hashlib
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jarvis.core import Refusal
from jarvis.document_batch_fixture import BATCH_ARCHIVE_FIELDS
from jarvis.document_findings_policy import (
    ConditionalPrerequisite,
    Requirements,
    RequiresFinding,
)

import v27_owner_conditional_dependency_anchor as candidate
from v27_owner_conditional_dependency_anchor import (
    ArchiveAnchor,
    ConditionalDependencyEvaluator,
    ReviewedFinding,
    evaluate_conditional_dependencies,
)


PROJECT = "synthetic-m04-project"
DETECTOR = "1" * 64
SOURCE = "2" * 64
DEPENDENT = "3" * 64
RULE = ConditionalPrerequisite(DETECTOR, "threshold", SOURCE, "evidence", DEPENDENT)


def sha(label):
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


@dataclass
class Order:
    """Exact attributes consumed by Requirements.from_catalog."""

    task_id: str
    project: str
    compare_all: bool = True


class ConditionalDependencyCase(unittest.TestCase):
    def setUp(self):
        self.orders = {
            DETECTOR: Order(DETECTOR, PROJECT),
            SOURCE: Order(SOURCE, PROJECT),
            DEPENDENT: Order(DEPENDENT, PROJECT),
        }
        self.query_terms = {
            DETECTOR: frozenset({"threshold", "ordinary"}),
            SOURCE: frozenset({"evidence", "other-source"}),
            DEPENDENT: frozenset(),
        }
        self.requirements = Requirements.from_catalog(
            (), self.orders, self.query_terms, decisions=(RULE,),
        )
        self.anchors = {task_id: self.anchor(task_id) for task_id in self.orders}

    def anchor(self, task_id, *, project=PROJECT):
        return ArchiveAnchor(
            project=project,
            task_id=task_id,
            request_digest=sha(task_id + ":request"),
            objective_version=1,
            owner="supervisor-worker",
            generation=1,
            profiled_fence_sha256=sha(task_id + ":fence"),
            attempt_id=sha(task_id + ":attempt"),
            archive_sha256=sha(task_id + ":archive"),
            review_sha256=sha(task_id + ":review"),
        )

    def proof(self, task_id, findings, *, anchor=None, writer="M04", reviewer="M06"):
        return ReviewedFinding(
            anchor=self.anchors[task_id] if anchor is None else anchor,
            writer_family=writer,
            reviewer_family=reviewer,
            findings=findings,
        )

    def detector(self, verdict="MET", *, findings=None, anchor=None, writer="M04", reviewer="M06"):
        if findings is None:
            findings = (("threshold", verdict),)
        return self.proof(DETECTOR, findings, anchor=anchor, writer=writer, reviewer=reviewer)

    def source(self, verdict="MET", *, findings=None, anchor=None):
        if findings is None:
            findings = (("evidence", verdict),)
        return self.proof(SOURCE, findings, anchor=anchor)

    def evaluator(self, *, requirements=None, anchors=None, orders=None, query_terms=None):
        return ConditionalDependencyEvaluator(
            orders=self.orders if orders is None else orders,
            query_terms=self.query_terms if query_terms is None else query_terms,
            requirements=self.requirements if requirements is None else requirements,
            current_anchors=self.anchors if anchors is None else anchors,
        )

    def result(self, proofs=(), *, requirements=None, anchors=None):
        return self.evaluator(requirements=requirements, anchors=anchors).evaluate(proofs)

    def assertTask(self, result, task_id, status, reason=None):
        self.assertEqual(result["tasks"][task_id], {"status": status, "reason": reason})


class NominalProgressionTest(ConditionalDependencyCase):
    def test_three_task_progression_and_exact_activation_lineage(self):
        evaluator = self.evaluator()

        initial = evaluator.evaluate()
        self.assertTask(initial, DETECTOR, candidate.READY)
        self.assertTask(initial, SOURCE, candidate.PENDING, "DISCOVERY_NOT_REVIEWED")
        self.assertTask(initial, DEPENDENT, candidate.PENDING, "DISCOVERY_NOT_REVIEWED")
        self.assertEqual(initial["activated_sources"], ())

        detected = evaluator.evaluate((self.detector("MET"),))
        self.assertTask(detected, SOURCE, candidate.READY)
        self.assertTask(detected, DEPENDENT, candidate.PENDING, "PREREQUISITE_NOT_REVIEWED")
        self.assertEqual(detected["activated_sources"], (SOURCE,))
        self.assertNotIn(DETECTOR, detected["activated_sources"])
        self.assertNotIn(DEPENDENT, detected["activated_sources"])

        complete = evaluator.evaluate((self.detector("MET"), self.source("MET")))
        for task_id in self.orders:
            self.assertTask(complete, task_id, candidate.READY)
        self.assertEqual(complete["activated_sources"], (SOURCE,))
        self.assertEqual(complete["task_mutations"], 0)
        self.assertEqual(complete["automatic_replay"], "NOT_EXECUTED")
        self.assertFalse(complete["authority_granted"])
        self.assertEqual(complete["qualification"], "DEV_CANDIDATE_ONLY")

    def test_one_shot_api_and_proof_order_are_deterministic(self):
        proofs = (self.source(), self.detector())
        one_shot = evaluate_conditional_dependencies(
            orders=self.orders, query_terms=self.query_terms,
            requirements=self.requirements, current_anchors=self.anchors,
            reviewed_findings=proofs,
        )
        self.assertEqual(one_shot, self.result(tuple(reversed(proofs))))

    def test_positive_detector_does_not_satisfy_source_literal_for_dependent(self):
        result = self.result((self.detector("MET", findings=(
            ("threshold", "MET"), ("ordinary", "BELOW"),
        )),))
        self.assertTask(result, SOURCE, candidate.READY)
        self.assertTask(result, DEPENDENT, candidate.PENDING, "PREREQUISITE_NOT_REVIEWED")
        self.assertEqual(result["activated_sources"], (SOURCE,))

    def test_negative_detector_omits_only_optional_source_and_releases_dependent(self):
        result = self.result((self.detector("BELOW"),))
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_NOT_REQUIRED")
        self.assertTask(result, DEPENDENT, candidate.READY)
        self.assertEqual(result["activated_sources"], ())
        self.assertEqual(result["skipped_sources"], (SOURCE,))

    def test_ordinary_inputs_are_not_replaced_by_conditional_logic(self):
        ordinary = RequiresFinding(DETECTOR, DEPENDENT, "ordinary")
        requirements = Requirements.from_catalog(
            (ordinary,), self.orders, self.query_terms, decisions=(RULE,),
        )
        incomplete = self.result(
            (self.detector("MET"), self.source("MET")), requirements=requirements,
        )
        self.assertTask(incomplete, SOURCE, candidate.READY)
        self.assertTask(incomplete, DEPENDENT, candidate.BLOCKED, "PREREQUISITE_UNKNOWN")

        covered_detector = self.detector(findings=(
            ("threshold", "MET"), ("ordinary", "MET"),
        ))
        complete = self.result((covered_detector, self.source()), requirements=requirements)
        self.assertTask(complete, DEPENDENT, candidate.READY)

    def test_no_network_is_needed_for_a_complete_evaluation(self):
        with patch.object(socket, "socket", side_effect=AssertionError("network forbidden")):
            result = self.result((self.detector(), self.source()))
        self.assertTask(result, DEPENDENT, candidate.READY)


class MissingOrNegativeEvidenceTest(ConditionalDependencyCase):
    def test_unknown_detector_cannot_activate_source_or_dependent(self):
        result = self.result((self.detector("UNKNOWN"),))
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_UNKNOWN")
        self.assertTask(result, DEPENDENT, candidate.BLOCKED, "DISCOVERY_UNKNOWN")
        self.assertEqual(result["activated_sources"], ())

    def test_missing_detector_coverage_is_unknown_even_with_another_positive(self):
        result = self.result((self.detector(findings=(("ordinary", "MET"),)),))
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_UNKNOWN")
        self.assertTask(result, DEPENDENT, candidate.BLOCKED, "DISCOVERY_UNKNOWN")

    def test_result_free_detector_has_no_decision_value(self):
        result = self.result((self.detector(findings=()),))
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_HAS_NO_RESULT")
        self.assertTask(result, DEPENDENT, candidate.BLOCKED, "DISCOVERY_HAS_NO_RESULT")

    def test_source_below_and_unknown_cannot_satisfy_downstream(self):
        for verdict in ("BELOW", "UNKNOWN"):
            with self.subTest(verdict=verdict):
                result = self.result((self.detector(), self.source(verdict)))
                self.assertTask(result, SOURCE, candidate.READY)
                self.assertTask(result, DEPENDENT, candidate.BLOCKED,
                                "PREREQUISITE_" + verdict)

    def test_missing_source_coverage_and_result_free_source_fail_closed(self):
        missing = self.result((self.detector(), self.source(findings=(
            ("other-source", "MET"),
        ))))
        self.assertTask(missing, DEPENDENT, candidate.BLOCKED, "PREREQUISITE_UNKNOWN")

        empty = self.result((self.detector(), self.source(findings=())))
        self.assertTask(empty, DEPENDENT, candidate.BLOCKED, "PREREQUISITE_HAS_NO_RESULT")


class AnchorLineageTest(ConditionalDependencyCase):
    def test_archive_schema_is_exactly_the_reference_schema(self):
        self.assertEqual(candidate.ARCHIVE_FIELDS, BATCH_ARCHIVE_FIELDS)
        mapping = self.anchors[DETECTOR].as_dict()
        self.assertEqual(tuple(mapping), BATCH_ARCHIVE_FIELDS)
        self.assertEqual(ArchiveAnchor.from_mapping(mapping), self.anchors[DETECTOR])
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_ANCHOR_SCHEMA"):
            ArchiveAnchor.from_mapping(dict(mapping, unexpected="field"))

    def test_stale_detector_archive_anchor_cannot_activate_conditional_branch(self):
        stale = replace(self.anchors[DETECTOR], archive_sha256=sha("older-archive"))
        result = self.result((self.detector(anchor=stale),))
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_STALE")
        self.assertTask(result, DEPENDENT, candidate.BLOCKED, "DISCOVERY_STALE")
        self.assertEqual(result["activated_sources"], ())

    def test_stale_source_review_or_attempt_cannot_satisfy_dependent(self):
        for field in ("review_sha256", "attempt_id", "request_digest"):
            with self.subTest(field=field):
                stale = replace(self.anchors[SOURCE], **{field: sha("stale:" + field)})
                result = self.result((self.detector(), self.source(anchor=stale)))
                self.assertTask(result, SOURCE, candidate.READY)
                self.assertTask(result, DEPENDENT, candidate.BLOCKED, "PREREQUISITE_STALE")

    def test_missing_current_anchor_is_stale_not_an_implicit_acceptance(self):
        anchors = dict(self.anchors)
        del anchors[DETECTOR]
        result = self.result((self.detector(),), anchors=anchors)
        self.assertTask(result, SOURCE, candidate.BLOCKED, "DISCOVERY_STALE")
        self.assertTask(result, DEPENDENT, candidate.BLOCKED, "DISCOVERY_STALE")

    def test_detector_result_from_another_project_is_refused(self):
        foreign = self.anchor(DETECTOR, project="another-project")
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_EVIDENCE_SCOPE"):
            self.result((self.detector(anchor=foreign),))

    def test_current_anchor_cannot_be_relabelled_to_another_task_or_project(self):
        wrong_task = replace(self.anchors[DETECTOR], task_id=SOURCE)
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_EVIDENCE_SCOPE"):
            self.evaluator(anchors={DETECTOR: wrong_task})
        foreign = self.anchor(DETECTOR, project="another-project")
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_EVIDENCE_SCOPE"):
            self.evaluator(anchors={DETECTOR: foreign})

    def test_review_family_must_differ_from_writer_case_insensitively(self):
        for writer, reviewer in (("M04", "M04"), ("M04", "m04")):
            with self.subTest(writer=writer, reviewer=reviewer):
                with self.assertRaisesRegex(Refusal, "CONDITIONAL_REVIEW_INDEPENDENCE"):
                    self.result((self.detector(writer=writer, reviewer=reviewer),))

    def test_contradictory_or_duplicate_literals_are_never_merged(self):
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_FINDING_CONTRADICTION"):
            self.result((self.detector(findings=(
                ("threshold", "MET"), ("threshold", "BELOW"),
            )),))
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_FINDING_DUPLICATE"):
            self.result((self.detector(findings=(
                ("threshold", "MET"), ("threshold", "MET"),
            )),))

    def test_duplicate_decision_anchors_are_ambiguous_even_when_identical(self):
        first = self.detector()
        for second in (first, self.detector(anchor=replace(
                self.anchors[DETECTOR], archive_sha256=sha("second-archive")))):
            with self.subTest(second=second):
                with self.assertRaisesRegex(Refusal, "CONDITIONAL_DECISION_ANCHOR_AMBIGUOUS"):
                    self.result((first, second))

    def test_unrequested_or_invalid_finding_cannot_be_smuggled_into_a_proof(self):
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_FINDING_SCOPE"):
            self.result((self.detector(findings=(("not-enrolled", "MET"),)),))
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_FINDING_SCOPE"):
            self.result((self.detector(findings=(("threshold", "QUALIFIED"),)),))


class ContractFailureTest(ConditionalDependencyCase):
    def test_self_dependency_and_ordinary_cycle_use_real_fail_closed_contract(self):
        self_edge = RequiresFinding(DETECTOR, DETECTOR, "threshold")
        with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_CYCLE"):
            self.evaluator(requirements=Requirements((self_edge,), ()))

        cycle = (
            RequiresFinding(DETECTOR, SOURCE, "threshold"),
            RequiresFinding(SOURCE, DETECTOR, "evidence"),
        )
        with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_CYCLE"):
            self.evaluator(requirements=Requirements(cycle, ()))

    def test_conditional_self_dependency_and_duplicate_decision_sources_are_refused(self):
        self_rule = replace(RULE, source_task_id=DETECTOR)
        with self.assertRaisesRegex(Refusal, "BATCH_CONDITIONAL_SCOPE"):
            self.evaluator(requirements=Requirements((), (self_rule,)))
        with self.assertRaisesRegex(Refusal, "BATCH_CONDITIONAL_SCOPE"):
            self.evaluator(requirements=Requirements((), (RULE, RULE)))

    def test_duplicate_ordinary_edge_is_not_deduplicated_silently(self):
        edge = RequiresFinding(DETECTOR, DEPENDENT, "threshold")
        with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_DUPLICATE"):
            self.evaluator(requirements=Requirements((edge, edge), ()))

    def test_other_project_rule_is_refused_before_any_evaluation(self):
        foreign_orders = copy.deepcopy(self.orders)
        foreign_orders[DEPENDENT].project = "another-project"
        edge = RequiresFinding(DETECTOR, DEPENDENT, "threshold")
        with self.assertRaisesRegex(Refusal, "BATCH_DEPENDENCY_SCOPE"):
            self.evaluator(orders=foreign_orders, requirements=Requirements((edge,), ()))


class PurityTest(ConditionalDependencyCase):
    def test_explicit_repeated_evaluation_does_not_mutate_or_replay_inputs(self):
        orders_before = copy.deepcopy(self.orders)
        terms_before = copy.deepcopy(self.query_terms)
        anchors_before = copy.deepcopy(self.anchors)
        proofs = (self.detector(), self.source())
        proofs_before = copy.deepcopy(proofs)
        requirements_before = copy.deepcopy(self.requirements)
        evaluator = self.evaluator()

        first = evaluator.evaluate(proofs)
        second = evaluator.evaluate(proofs)

        self.assertEqual(first, second)
        self.assertEqual(self.orders, orders_before)
        self.assertEqual(self.query_terms, terms_before)
        self.assertEqual(self.anchors, anchors_before)
        self.assertEqual(proofs, proofs_before)
        self.assertEqual(self.requirements, requirements_before)
        self.assertEqual(first["task_mutations"], 0)
        self.assertEqual(second["automatic_replay"], "NOT_EXECUTED")

    def test_refusal_also_leaves_controller_inputs_unchanged(self):
        orders_before = copy.deepcopy(self.orders)
        anchors_before = copy.deepcopy(self.anchors)
        duplicate = self.detector()
        with self.assertRaisesRegex(Refusal, "CONDITIONAL_DECISION_ANCHOR_AMBIGUOUS"):
            self.result((duplicate, duplicate))
        self.assertEqual(self.orders, orders_before)
        self.assertEqual(self.anchors, anchors_before)


if __name__ == "__main__":
    unittest.main()
