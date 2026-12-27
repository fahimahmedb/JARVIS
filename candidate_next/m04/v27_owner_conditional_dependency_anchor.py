"""DEV candidate: evaluate conditional document prerequisites without dispatch.

The catalog and dependency rules are validated by the real
``Requirements.from_catalog`` contract.  A finding is usable only at the exact
current archive/review/attempt anchor supplied independently by the controller.
The evaluator returns dependency readiness for every order; it never changes a
task, admits work, invokes a model, reads a repository, or replays an attempt.

This is an isolated candidate calculation, not product qualification or a new
authority path.  Archive anchors use the existing ``BATCH_ARCHIVE_FIELDS``
schema.  Finding tuples use the existing ``(query, verdict)`` representation
stored by ``FixtureBatch._finding_proofs``.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

from jarvis.core import Refusal
from jarvis.document_findings_policy import Requirements
from jarvis.m06_review import ANCHOR


ARCHIVE_FIELDS = ANCHOR + ("archive_sha256", "review_sha256")
VERDICTS = frozenset({"MET", "BELOW", "UNKNOWN"})
PENDING = "PENDING"
BLOCKED = "BLOCKED"
READY = "READY"
_HEX64 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class ArchiveAnchor:
    """The exact reviewed archive identity used by ``FixtureBatch``."""

    project: str
    task_id: str
    request_digest: str
    objective_version: int
    owner: str
    generation: int
    profiled_fence_sha256: str
    attempt_id: str
    archive_sha256: str
    review_sha256: str

    @classmethod
    def from_mapping(cls, value):
        """Adopt the real archive schema, rejecting missing or extra fields."""
        _need(type(value) is dict and set(value) == set(ARCHIVE_FIELDS),
              "CONDITIONAL_ANCHOR_SCHEMA")
        return cls(**value)

    def as_dict(self):
        return {name: getattr(self, name) for name in ARCHIVE_FIELDS}


@dataclass(frozen=True)
class ReviewedFinding:
    """Literal findings bound to one independently reviewed archive anchor.

    ``findings`` is an immutable tuple of exact ``(literal, verdict)`` pairs.
    Writer and reviewer metadata are explicit so a same-family review cannot be
    presented as independent evidence to this candidate.
    """

    anchor: ArchiveAnchor
    writer_family: str
    reviewer_family: str
    findings: tuple[tuple[str, str], ...]


def _need(condition, code):
    if not condition:
        raise Refusal(code)


def _valid_anchor(anchor):
    if type(anchor) is not ArchiveAnchor:
        return False
    hashes = (anchor.task_id, anchor.request_digest, anchor.profiled_fence_sha256,
              anchor.attempt_id, anchor.archive_sha256, anchor.review_sha256)
    return (all(type(value) is str and _HEX64.fullmatch(value) for value in hashes)
            and type(anchor.project) is str and bool(anchor.project)
            and type(anchor.owner) is str and bool(anchor.owner)
            and type(anchor.objective_version) is int and anchor.objective_version > 0
            and type(anchor.generation) is int and anchor.generation > 0)


def _valid_family(value):
    return (type(value) is str and 0 < len(value) <= 128
            and value == value.strip() and bool(value))


class ConditionalDependencyEvaluator:
    """Pure readiness calculation over one immutable synthetic catalog snapshot.

    ``orders`` and ``query_terms`` have the same shape as the arguments to
    ``Requirements.from_catalog``.  ``current_anchors`` is controller-owned
    current state, not evidence supplied by the reviewed task itself.
    """

    def __init__(self, *, orders, query_terms, requirements, current_anchors):
        _need(type(orders) is dict and orders, "BATCH_DEPENDENCY_SCHEMA")
        _need(type(query_terms) is dict and set(query_terms) == set(orders),
              "BATCH_DEPENDENCY_SCHEMA")
        _need(type(requirements) is Requirements, "BATCH_DEPENDENCY_SCHEMA")
        _need(type(current_anchors) is dict, "CONDITIONAL_ANCHOR_SCHEMA")

        # Copy controller inputs.  No order, task, or caller-owned collection is
        # mutated, and later mutation of those collections cannot change a run.
        self._orders = dict(orders)
        self._query_terms = {}
        for task_id, order in self._orders.items():
            _need(type(task_id) is str and _HEX64.fullmatch(task_id)
                  and getattr(order, "task_id", None) == task_id
                  and type(getattr(order, "project", None)) is str and bool(order.project),
                  "BATCH_DEPENDENCY_SCHEMA")
            terms = query_terms[task_id]
            _need(type(terms) in (tuple, list, set, frozenset)
                  and all(type(term) is str for term in terms),
                  "BATCH_DEPENDENCY_SCHEMA")
            self._query_terms[task_id] = frozenset(terms)

        # This real constructor checks same-project scope, literal enrollment,
        # duplicate edges/decision sources, self-dependencies, and the union of
        # ordinary and conditional branches for cycles.
        self._requirements = Requirements.from_catalog(
            tuple(requirements.edges), self._orders, self._query_terms,
            decisions=tuple(requirements.decisions),
        )
        self._projects = {task_id: order.project for task_id, order in self._orders.items()}
        self._current_anchors = dict(current_anchors)
        _need(set(self._current_anchors).issubset(self._orders),
              "CONDITIONAL_EVIDENCE_SCOPE")
        for task_id, anchor in self._current_anchors.items():
            _need(_valid_anchor(anchor), "CONDITIONAL_ANCHOR_SCHEMA")
            _need(anchor.task_id == task_id and anchor.project == self._projects[task_id],
                  "CONDITIONAL_EVIDENCE_SCOPE")

        self._reviewable = {edge.source_task_id for edge in self._requirements.edges}
        for rule in self._requirements.decisions:
            self._reviewable.update((rule.detector_task_id, rule.source_task_id))

    def _validate_proof(self, proof):
        _need(type(proof) is ReviewedFinding and _valid_anchor(proof.anchor),
              "CONDITIONAL_EVIDENCE_SCHEMA")
        anchor = proof.anchor
        task_id = anchor.task_id
        _need(task_id in self._orders and task_id in self._reviewable
              and anchor.project == self._projects[task_id],
              "CONDITIONAL_EVIDENCE_SCOPE")
        _need(_valid_family(proof.writer_family) and _valid_family(proof.reviewer_family),
              "CONDITIONAL_EVIDENCE_SCHEMA")
        _need(proof.writer_family.casefold() != proof.reviewer_family.casefold(),
              "CONDITIONAL_REVIEW_INDEPENDENCE")
        _need(type(proof.findings) is tuple, "CONDITIONAL_EVIDENCE_SCHEMA")

        findings = {}
        for entry in proof.findings:
            _need(type(entry) is tuple and len(entry) == 2,
                  "CONDITIONAL_EVIDENCE_SCHEMA")
            literal, verdict = entry
            _need(type(literal) is str and literal in self._query_terms[task_id]
                  and type(verdict) is str and verdict in VERDICTS,
                  "CONDITIONAL_FINDING_SCOPE")
            if literal in findings:
                code = ("CONDITIONAL_FINDING_CONTRADICTION"
                        if findings[literal] != verdict else "CONDITIONAL_FINDING_DUPLICATE")
                raise Refusal(code)
            findings[literal] = verdict
        return findings

    def _proofs_by_task(self, reviewed_findings):
        _need(type(reviewed_findings) is tuple, "CONDITIONAL_EVIDENCE_SCHEMA")
        proofs = {}
        decoded = {}
        for proof in reviewed_findings:
            findings = self._validate_proof(proof)
            task_id = proof.anchor.task_id
            # Even byte-identical duplicates are ambiguous: the controller must
            # select one acknowledged decision anchor, never merge or vote.
            _need(task_id not in proofs, "CONDITIONAL_DECISION_ANCHOR_AMBIGUOUS")
            proofs[task_id] = proof
            decoded[task_id] = findings
        return proofs, decoded

    @staticmethod
    def _blocked_public(reason):
        if reason is None:
            return READY, None
        if reason.endswith("_NOT_REVIEWED"):
            return PENDING, reason
        return BLOCKED, reason

    def evaluate(self, reviewed_findings=()):
        """Return deterministic readiness; perform no task or archive mutation.

        ``PENDING`` means the first reviewed result is absent.  A reviewed
        negative, incomplete, stale, or result-free proof is ``BLOCKED`` rather
        than an invitation to replay.  Invalid or ambiguous lineage raises the
        existing ``Refusal`` type and produces no partial result.
        """
        proofs, decoded = self._proofs_by_task(reviewed_findings)
        requirements = self._requirements

        def finding_state(source, literal, checked):
            # Keep the same state names and ordering as FixtureBatch._finding_state.
            if source not in proofs:
                return "NOT_REVIEWED"
            if not decoded[source]:
                return "HAS_NO_RESULT"
            if source not in checked:
                current = self._current_anchors.get(source)
                if (current is None or proofs[source].anchor != current
                        or blocked_by_dependency(source, checked) is not None):
                    return "STALE"
                checked.add(source)
            # A reviewed brief can lack a required literal.  That is missing
            # coverage (UNKNOWN), never a positive or a Python lookup failure.
            return decoded[source].get(literal, "UNKNOWN")

        def blocked_by_dependency(task_id, checked=None):
            # Mirror FixtureBatch._blocked_by_dependency without consuming work.
            checked = set() if checked is None else checked
            for edge in requirements.inputs(task_id):
                condition = finding_state(edge.source_task_id, edge.literal, checked)
                if condition != "MET":
                    return "PREREQUISITE_" + condition
            for rule in requirements.decision_uses(task_id):
                discovery = finding_state(rule.detector_task_id, rule.detector_literal, checked)
                if discovery == "BELOW":
                    if task_id == rule.source_task_id:
                        return "DISCOVERY_NOT_REQUIRED"
                elif discovery == "MET":
                    if task_id == rule.dependent_task_id:
                        evidence = finding_state(rule.source_task_id, rule.source_literal, checked)
                        if evidence != "MET":
                            return "PREREQUISITE_" + evidence
                else:
                    return "DISCOVERY_" + discovery
            return None

        tasks = {}
        raw_reasons = {}
        for task_id in sorted(self._orders):
            reason = blocked_by_dependency(task_id)
            raw_reasons[task_id] = reason
            status, public_reason = self._blocked_public(reason)
            tasks[task_id] = {"status": status, "reason": public_reason}

        activated = []
        skipped = []
        for rule in self._requirements.decisions:
            source = rule.source_task_id
            discovery = finding_state(rule.detector_task_id, rule.detector_literal, set())
            if discovery == "MET" and tasks[source]["status"] == READY:
                activated.append(source)
            if raw_reasons[source] == "DISCOVERY_NOT_REQUIRED":
                skipped.append(source)

        return {
            "tasks": tasks,
            "activated_sources": tuple(sorted(activated)),
            "skipped_sources": tuple(sorted(skipped)),
            "task_mutations": 0,
            "automatic_replay": "NOT_EXECUTED",
            "authority_granted": False,
            "qualification": "DEV_CANDIDATE_ONLY",
        }


def evaluate_conditional_dependencies(*, orders, query_terms, requirements,
                                      current_anchors, reviewed_findings=()):
    """One-shot pure entry point; it retains no state for an automatic retry."""
    evaluator = ConditionalDependencyEvaluator(
        orders=orders, query_terms=query_terms, requirements=requirements,
        current_anchors=current_anchors,
    )
    return evaluator.evaluate(reviewed_findings)
