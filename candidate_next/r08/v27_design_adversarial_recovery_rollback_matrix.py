"""V27 R08 adversarial recovery/rollback failure-mode matrix -- pure DEV candidate.

Design artifact for the adversarial recovery and rollback safety mission
(PRODUCT:F07, PRODUCT:F08, PRODUCT:F09, PRODUCT:F10).  It produces a *bounded*
failure-mode matrix covering the four required case families -- restart,
rollback, schema boundary and idempotency -- against the inspected integration
targets, and maps every uncovered function to its observable acceptance and its
negative-path evidence.

Three honest-by-construction rules (nothing here can claim more than it shows):

* **Bounded and complete**: :func:`build_matrix` refuses more than
  :data:`MAX_MATRIX_CASES` entries, refuses duplicate ``case_id`` values and
  refuses a matrix that does not cover all four categories.
* **Coverage is receipt-gated**: a case reports ``VERIFIED`` coverage only when
  it carries a source-backed ``receipt`` token; without one it stays
  ``UNVERIFIED`` and is returned by :func:`map_uncovered_functions`, which never
  drops the case's negative-path evidence. Negative evidence is mandatory at
  construction time and can never be waived.
* **No paid-tier authorisation**: :func:`evaluate_proposal` rejects a
  paid-tier proposal that lacks a distinct reliability gap, rejects a gap that
  is already known (not distinct), and only *escalates* a genuinely novel gap
  to the OWNER -- this module never approves spending.

Executable oracles for the four families live in :func:`replay_journal` and
:func:`rollback_journal`: a pure, deterministic, in-memory journal simulator
with restart resume (``initial_state``), rollback-to-checkpoint, schema
boundaries (``MIN_SCHEMA_VERSION``..``declared_schema_version``) and
first-write-wins idempotency that refuses conflicting replays instead of
silently accepting them.

Scope (DEV_CANDIDATE_ONLY): standard library only; no I/O, no filesystem
access, no network, no subprocess, no production mutation, no secret. Same
inputs always produce the same report and the same ``matrix_sha256`` binding
over canonical JSON (sorted keys, compact, no NaN), matching the canonical
semantics of ``jarvis.core`` and the sibling V27 candidates.

Interface matching (read-only): the integration targets were inspected and
their public entry points are referenced by path+function name only -- this
module never imports or executes them.

References: PRODUCT:F07 (recovery/rollback behaviour), PRODUCT:F08
(correction/verification contract), PRODUCT:F09, PRODUCT:F10 (documentary
pipeline refs); integration targets ``candidate_next/m01/
v27_host_health_telemetry.py``, ``candidate_next/m01/
v27_context_budget_frontier.py``, ``candidate_next/m02/source_freshness.py``.
This is a DEV candidate: not product-qualified, no coverage claim, no receipt
emission (the Controller owns receipts and logs).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import json
import math
import re
from typing import Any

SCHEMA = "jarvis.r08.design_adversarial_recovery_rollback_matrix/1"

SOURCE_REFS = ("PRODUCT:F07", "PRODUCT:F08", "PRODUCT:F09", "PRODUCT:F10")

# ---------------------------------------------------------------------------
# Case families -- the matrix must cover all four.
# ---------------------------------------------------------------------------
CATEGORY_RESTART = "RESTART"
CATEGORY_ROLLBACK = "ROLLBACK"
CATEGORY_SCHEMA_BOUNDARY = "SCHEMA_BOUNDARY"
CATEGORY_IDEMPOTENCY = "IDEMPOTENCY"
CATEGORIES = (
    CATEGORY_RESTART,
    CATEGORY_ROLLBACK,
    CATEGORY_SCHEMA_BOUNDARY,
    CATEGORY_IDEMPOTENCY,
)

# ---------------------------------------------------------------------------
# Integration targets (read-only, matched against the inspected sources).
# ---------------------------------------------------------------------------
TARGET_HOST_HEALTH = "candidate_next/m01/v27_host_health_telemetry.py"
TARGET_CONTEXT_BUDGET = "candidate_next/m01/v27_context_budget_frontier.py"
TARGET_SOURCE_FRESHNESS = "candidate_next/m02/source_freshness.py"
INTEGRATION_TARGETS = (
    TARGET_HOST_HEALTH,
    TARGET_CONTEXT_BUDGET,
    TARGET_SOURCE_FRESHNESS,
)

# ---------------------------------------------------------------------------
# Bounds (fail closed on anything unbounded).
# ---------------------------------------------------------------------------
MAX_MATRIX_CASES = 48
MAX_TEXT_LENGTH = 500
MAX_RECEIPT_LENGTH = 200
MAX_TITLE_LENGTH = 200
MAX_PROPOSAL_GAP_LENGTH = 500
MAX_KNOWN_GAPS = 128
MAX_JOURNAL_ENTRIES = 256
MAX_STATE_ENTRIES = 512
MAX_OP_ID_LENGTH = 96

CASE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,95}\Z")
TARGET_FUNCTION_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]{0,127}\Z")
RECEIPT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#@+\-]{0,199}\Z")
OP_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]{0,95}\Z")

# ---------------------------------------------------------------------------
# Coverage statuses. VERIFIED is reachable only with a receipt.
# ---------------------------------------------------------------------------
COVERAGE_VERIFIED = "VERIFIED"
COVERAGE_UNVERIFIED = "UNVERIFIED"

STATUS_EVIDENCE_PRESENT = "EVIDENCE_PRESENT"
STATUS_EVIDENCE_PARTIAL = "EVIDENCE_PARTIAL"
STATUS_EVIDENCE_ABSENT = "EVIDENCE_ABSENT"

# ---------------------------------------------------------------------------
# Structural refusal reasons (raised -- the input itself is unusable).
# ---------------------------------------------------------------------------
ERROR_INVALID_CASES = "INVALID_CASES"
ERROR_INVALID_CASE_ID = "INVALID_CASE_ID"
ERROR_INVALID_CATEGORY = "INVALID_CATEGORY"
ERROR_INVALID_TARGET = "INVALID_TARGET"
ERROR_INVALID_TARGET_FUNCTION = "INVALID_TARGET_FUNCTION"
ERROR_INVALID_TEXT = "INVALID_TEXT"
ERROR_MISSING_NEGATIVE_EVIDENCE = "MISSING_NEGATIVE_EVIDENCE"
ERROR_INVALID_RECEIPT = "INVALID_RECEIPT"
ERROR_LIMIT_EXCEEDED = "LIMIT_EXCEEDED"
ERROR_DUPLICATE_CASE_ID = "DUPLICATE_CASE_ID"
ERROR_MISSING_CATEGORY = "MISSING_CATEGORY"
ERROR_INVALID_PROPOSAL = "INVALID_PROPOSAL"
ERROR_INVALID_JOURNAL = "INVALID_JOURNAL"
ERROR_INVALID_SCHEMA = "INVALID_SCHEMA"
ERROR_INVALID_INITIAL_STATE = "INVALID_INITIAL_STATE"
ERROR_INVALID_CHECKPOINT = "INVALID_CHECKPOINT"

# ---------------------------------------------------------------------------
# Proposal decisions/reasons.
# ---------------------------------------------------------------------------
DECISION_ADMITTED = "ADMITTED"
DECISION_REJECTED = "REJECTED"
DECISION_ESCALATE = "ESCALATE"

REASON_PAID_TIER_WITHOUT_DISTINCT_GAP = "PAID_TIER_WITHOUT_DISTINCT_RELIABILITY_GAP"
REASON_PAID_TIER_REQUIRES_OWNER = "PAID_TIER_RELIABILITY_GAP_REQUIRES_OWNER_DECISION"
REASON_LOCAL_DEV_ADMISSIBLE = "LOCAL_REVERSIBLE_DEV_NO_PAID_TIER"

# ---------------------------------------------------------------------------
# Journal simulator reasons/outcomes.
# ---------------------------------------------------------------------------
MIN_SCHEMA_VERSION = 1

STATUS_OK = "OK"
STATUS_PARTIAL = "PARTIAL_REJECTION"

OUTCOME_APPLIED = "APPLIED"
OUTCOME_SKIPPED = "SKIPPED_DUPLICATE"

REASON_MALFORMED_ENTRY = "MALFORMED_ENTRY"
REASON_INVALID_OP_ID = "INVALID_OP_ID"
REASON_INVALID_SCHEMA_VERSION = "INVALID_SCHEMA_VERSION"
REASON_SCHEMA_AHEAD = "SCHEMA_AHEAD"
REASON_SCHEMA_TOO_OLD = "SCHEMA_TOO_OLD"
REASON_INVALID_VALUE = "INVALID_VALUE"
REASON_CONFLICTING_REPLAY = "CONFLICTING_REPLAY"


class MatrixInputError(ValueError):
    """Typed refusal for structurally invalid matrix/proposal/journal input."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def canonical(value: Any) -> str:
    """Canonical JSON (sorted keys, compact, no NaN) -- matches jarvis.core."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )


def digest(data: bytes) -> str:
    """SHA-256 hex digest -- matches jarvis.core."""
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Failure-mode case.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FailureMode:
    """One bounded failure-mode case mapped to one target function.

    ``observable_acceptance`` is the positive, observable acceptance for the
    case; ``negative_path_evidence`` is the mandatory negative-path evidence
    (what must be refused/observable on the bad path) and can never be omitted
    or waived. ``receipt`` is an optional source-backed receipt token; only its
    presence upgrades coverage to ``VERIFIED``.
    """

    case_id: str
    category: str
    target_path: str
    target_function: str
    scenario: str
    observable_acceptance: str
    negative_path_evidence: str
    receipt: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not CASE_ID_RE.fullmatch(self.case_id):
            raise MatrixInputError(
                ERROR_INVALID_CASE_ID,
                f"case_id must match {CASE_ID_RE.pattern}, got {self.case_id!r}",
            )
        if self.category not in CATEGORIES:
            raise MatrixInputError(
                ERROR_INVALID_CATEGORY,
                f"category must be one of {list(CATEGORIES)}, got {self.category!r}",
            )
        if self.target_path not in INTEGRATION_TARGETS:
            raise MatrixInputError(
                ERROR_INVALID_TARGET,
                f"target_path must be one of {list(INTEGRATION_TARGETS)}, got {self.target_path!r}",
            )
        if not isinstance(self.target_function, str) or not TARGET_FUNCTION_RE.fullmatch(
            self.target_function
        ):
            raise MatrixInputError(
                ERROR_INVALID_TARGET_FUNCTION,
                f"target_function must match {TARGET_FUNCTION_RE.pattern}, got {self.target_function!r}",
            )
        for name in ("scenario", "observable_acceptance", "negative_path_evidence"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise MatrixInputError(ERROR_INVALID_TEXT, f"{name} must be a string")
            if not value.strip():
                if name == "negative_path_evidence":
                    raise MatrixInputError(
                        ERROR_MISSING_NEGATIVE_EVIDENCE,
                        "negative-path evidence is mandatory and can never be waived",
                    )
                raise MatrixInputError(ERROR_INVALID_TEXT, f"{name} must not be empty")
            if value != value.strip() or len(value) > MAX_TEXT_LENGTH:
                raise MatrixInputError(
                    ERROR_INVALID_TEXT,
                    f"{name} must be trimmed and at most {MAX_TEXT_LENGTH} chars",
                )
        if self.receipt is not None and (
            not isinstance(self.receipt, str) or not RECEIPT_RE.fullmatch(self.receipt)
        ):
            raise MatrixInputError(
                ERROR_INVALID_RECEIPT,
                "receipt must be a source-backed token (e.g. sha256:<hex> or path@rev), "
                "trimmed and at most "
                f"{MAX_RECEIPT_LENGTH} chars",
            )

    @property
    def coverage_status(self) -> str:
        """VERIFIED only when a source-backed receipt is present."""
        if isinstance(self.receipt, str) and RECEIPT_RE.fullmatch(self.receipt):
            return COVERAGE_VERIFIED
        return COVERAGE_UNVERIFIED

    @property
    def is_uncovered(self) -> bool:
        return self.coverage_status != COVERAGE_VERIFIED

    def as_dict(self) -> dict:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "target_path": self.target_path,
            "target_function": self.target_function,
            "scenario": self.scenario,
            "observable_acceptance": self.observable_acceptance,
            "negative_path_evidence": self.negative_path_evidence,
            "receipt": self.receipt,
            "coverage": self.coverage_status,
        }


# ---------------------------------------------------------------------------
# Matrix report.
# ---------------------------------------------------------------------------
def build_matrix(cases: Iterable[FailureMode]) -> dict:
    """Build the bounded failure-mode report from ``cases``.

    Structural problems raise :class:`MatrixInputError`: non-iterable input,
    more than :data:`MAX_MATRIX_CASES` cases, non-:class:`FailureMode`
    members, duplicate ``case_id`` values, and -- crucially for acceptance --
    a matrix that does not cover all four categories (restart, rollback,
    schema boundary, idempotency).
    """
    if isinstance(cases, (str, bytes, bytearray, Mapping)) or not isinstance(cases, Iterable):
        raise MatrixInputError(ERROR_INVALID_CASES, "cases must be an iterable of FailureMode")
    materialized = list(cases)
    if len(materialized) > MAX_MATRIX_CASES:
        raise MatrixInputError(
            ERROR_LIMIT_EXCEEDED,
            f"at most {MAX_MATRIX_CASES} cases are accepted, got {len(materialized)}",
        )
    seen: set[str] = set()
    for case in materialized:
        if not isinstance(case, FailureMode):
            raise MatrixInputError(
                ERROR_INVALID_CASES, f"expected FailureMode, got {type(case).__name__}"
            )
        if case.case_id in seen:
            raise MatrixInputError(ERROR_DUPLICATE_CASE_ID, f"duplicate case_id: {case.case_id}")
        seen.add(case.case_id)
    ordered = sorted(materialized, key=lambda item: item.case_id)
    present = {case.category for case in ordered}
    missing = [category for category in CATEGORIES if category not in present]
    if missing:
        raise MatrixInputError(
            ERROR_MISSING_CATEGORY,
            f"matrix must cover restart, rollback, schema boundary and idempotency; missing {missing}",
        )
    category_counts = {
        category: sum(1 for case in ordered if case.category == category)
        for category in CATEGORIES
    }
    verified = sum(1 for case in ordered if case.coverage_status == COVERAGE_VERIFIED)
    unverified = len(ordered) - verified
    if unverified == 0:
        status = STATUS_EVIDENCE_PRESENT
    elif verified == 0:
        status = STATUS_EVIDENCE_ABSENT
    else:
        status = STATUS_EVIDENCE_PARTIAL
    report = {
        "schema": SCHEMA,
        "status": status,
        "case_count": len(ordered),
        "category_counts": category_counts,
        "coverage": {"verified": verified, "unverified": unverified},
        "source_refs": list(SOURCE_REFS),
        "integration_targets": list(INTEGRATION_TARGETS),
        "cases": [case.as_dict() for case in ordered],
    }
    report["matrix_sha256"] = digest(canonical(report).encode("utf-8"))
    return report


def matrix_payload(report: Mapping) -> dict:
    """Canonical projection bound by ``matrix_sha256`` (binding excluded)."""
    return {key: value for key, value in report.items() if key != "matrix_sha256"}


def matrix_hash(report: Mapping) -> str:
    """SHA-256 over the canonical projection -- detects any tampering."""
    return digest(canonical(matrix_payload(report)).encode("utf-8"))


def verify_matrix_binding(report: Any) -> bool:
    """True iff ``matrix_sha256`` still matches the report content."""
    if not isinstance(report, Mapping):
        return False
    stored = report.get("matrix_sha256")
    if not isinstance(stored, str):
        return False
    try:
        return matrix_hash(report) == stored
    except (TypeError, ValueError):
        return False


def _case_from_payload(payload: Mapping) -> FailureMode:
    try:
        return FailureMode(
            case_id=payload["case_id"],
            category=payload["category"],
            target_path=payload["target_path"],
            target_function=payload["target_function"],
            scenario=payload["scenario"],
            observable_acceptance=payload["observable_acceptance"],
            negative_path_evidence=payload["negative_path_evidence"],
            receipt=payload.get("receipt"),
        )
    except KeyError as err:
        raise MatrixInputError(
            ERROR_INVALID_CASES, f"case payload is missing key {err}"
        ) from err


def _materialize_cases(matrix: Any) -> list[FailureMode]:
    """Accept either a matrix report mapping or an iterable of FailureMode."""
    if isinstance(matrix, Mapping):
        raw = matrix.get("cases")
        if not isinstance(raw, (list, tuple)):
            raise MatrixInputError(
                ERROR_INVALID_CASES, "matrix report must carry a list of case payloads"
            )
        cases: list[FailureMode] = []
        for payload in raw:
            if not isinstance(payload, Mapping):
                raise MatrixInputError(
                    ERROR_INVALID_CASES, "each case payload must be a mapping"
                )
            cases.append(_case_from_payload(payload))
        return cases
    if isinstance(matrix, (str, bytes, bytearray)) or not isinstance(matrix, Iterable):
        raise MatrixInputError(
            ERROR_INVALID_CASES, "expected a matrix report or an iterable of FailureMode"
        )
    cases = list(matrix)
    for case in cases:
        if not isinstance(case, FailureMode):
            raise MatrixInputError(
                ERROR_INVALID_CASES, f"expected FailureMode, got {type(case).__name__}"
            )
    return cases


def map_uncovered_functions(matrix: Any) -> tuple:
    """Map every uncovered function to acceptance and negative-path evidence.

    Accepts a :func:`build_matrix` report or a plain iterable of
    :class:`FailureMode`. Cases backed by a receipt are excluded; every
    uncovered case is kept with its ``observable_acceptance`` **and** its
    ``negative_path_evidence`` intact -- negative evidence is never waived,
    regrouped away or silently dropped. Output is deterministic: functions
    sorted by ``(target_path, target_function)``, cases sorted by ``case_id``.
    """
    cases = _materialize_cases(matrix)
    uncovered = [case for case in cases if case.is_uncovered]
    grouped: dict[tuple[str, str], list[FailureMode]] = {}
    for case in sorted(uncovered, key=lambda item: item.case_id):
        grouped.setdefault((case.target_path, case.target_function), []).append(case)
    mapping = []
    for key in sorted(grouped):
        target_path, target_function = key
        group = grouped[key]
        mapping.append(
            {
                "target_path": target_path,
                "target_function": target_function,
                "coverage": COVERAGE_UNVERIFIED,
                "cases": tuple(
                    {
                        "case_id": case.case_id,
                        "category": case.category,
                        "observable_acceptance": case.observable_acceptance,
                        "negative_path_evidence": case.negative_path_evidence,
                    }
                    for case in group
                ),
            }
        )
    return tuple(mapping)


# ---------------------------------------------------------------------------
# Proposal gate (negative acceptance: no paid-tier work without a distinct
# reliability gap; no spend is ever granted here -- at most escalated).
# ---------------------------------------------------------------------------
PROPOSAL_KEYS = {"title", "requires_paid_tier", "reliability_gap"}


def _normalize_gap(gap: str) -> str:
    return " ".join(gap.split()).casefold()


def evaluate_proposal(proposal: Any, *, known_gaps: Iterable[str] = ()) -> dict:
    """Admit, reject or escalate one improvement proposal.

    * Not paid-tier -> ``ADMITTED`` (local, reversible DEV work only).
    * Paid tier without a distinct reliability gap (missing, empty, or already
      present in ``known_gaps``) -> ``REJECTED``.
    * Paid tier with a genuinely novel gap -> ``ESCALATE`` to the OWNER; this
      function never approves paid-tier execution.

    Unknown proposal keys are refused so that a smuggled ``"approved": True``
    cannot leak through as a decision.
    """
    if not isinstance(proposal, Mapping):
        raise MatrixInputError(ERROR_INVALID_PROPOSAL, "proposal must be a mapping")
    unknown = set(proposal) - PROPOSAL_KEYS
    if unknown:
        raise MatrixInputError(
            ERROR_INVALID_PROPOSAL, f"unknown proposal keys: {sorted(map(str, unknown))}"
        )
    title = proposal.get("title")
    if (
        not isinstance(title, str)
        or not title.strip()
        or title != title.strip()
        or len(title) > MAX_TITLE_LENGTH
    ):
        raise MatrixInputError(
            ERROR_INVALID_PROPOSAL,
            f"title must be a non-empty trimmed string of at most {MAX_TITLE_LENGTH} chars",
        )
    paid = proposal.get("requires_paid_tier", False)
    if type(paid) is not bool:
        raise MatrixInputError(ERROR_INVALID_PROPOSAL, "requires_paid_tier must be a bool")
    gap = proposal.get("reliability_gap")
    if gap is not None and (
        not isinstance(gap, str)
        or gap != gap.strip()
        or len(gap) > MAX_PROPOSAL_GAP_LENGTH
    ):
        raise MatrixInputError(
            ERROR_INVALID_PROPOSAL,
            f"reliability_gap must be None or a trimmed string of at most {MAX_PROPOSAL_GAP_LENGTH} chars",
        )
    if isinstance(known_gaps, (str, bytes, bytearray)) or not isinstance(
        known_gaps, Iterable
    ):
        raise MatrixInputError(ERROR_INVALID_PROPOSAL, "known_gaps must be an iterable of strings")
    known = list(known_gaps)
    if len(known) > MAX_KNOWN_GAPS:
        raise MatrixInputError(
            ERROR_INVALID_PROPOSAL, f"at most {MAX_KNOWN_GAPS} known_gaps are accepted"
        )
    normalized_known = set()
    for item in known:
        if not isinstance(item, str) or not item.strip():
            raise MatrixInputError(
                ERROR_INVALID_PROPOSAL, "each known gap must be a non-empty string"
            )
        normalized_known.add(_normalize_gap(item))

    if not paid:
        return {
            "decision": DECISION_ADMITTED,
            "reason": REASON_LOCAL_DEV_ADMISSIBLE,
            "title": title,
            "reliability_gap": gap,
            "detail": "local reversible DEV work, no paid tier required",
        }
    gap_present = isinstance(gap, str) and bool(gap.strip())
    if not gap_present:
        return {
            "decision": DECISION_REJECTED,
            "reason": REASON_PAID_TIER_WITHOUT_DISTINCT_GAP,
            "title": title,
            "reliability_gap": gap,
            "detail": "paid-tier work requires a distinct, explicit reliability gap",
        }
    if _normalize_gap(gap) in normalized_known:
        return {
            "decision": DECISION_REJECTED,
            "reason": REASON_PAID_TIER_WITHOUT_DISTINCT_GAP,
            "title": title,
            "reliability_gap": gap,
            "detail": "reliability gap is not distinct from an already-known gap",
        }
    return {
        "decision": DECISION_ESCALATE,
        "reason": REASON_PAID_TIER_REQUIRES_OWNER,
        "title": title,
        "reliability_gap": gap,
        "detail": "distinct reliability gap present; paid-tier execution requires an OWNER decision and is not granted here",
    }


# ---------------------------------------------------------------------------
# Executable oracles: restart, rollback, schema boundary, idempotency.
# ---------------------------------------------------------------------------
def _reject(index: int, op_id: Any, reason: str, detail: str) -> dict:
    return {"index": index, "op_id": op_id, "reason": reason, "detail": detail}


def _parse_entry(entry: Any, index: int, declared_schema_version: int):
    """Return ("ok", op_id, value) or ("rejected", reject_record)."""
    if not isinstance(entry, Mapping):
        return "rejected", _reject(
            index,
            None,
            REASON_MALFORMED_ENTRY,
            f"entry must be a mapping, got {type(entry).__name__}",
        )
    op_id = entry.get("op_id")
    if not isinstance(op_id, str) or not OP_ID_RE.fullmatch(op_id):
        return "rejected", _reject(
            index,
            op_id if isinstance(op_id, str) else None,
            REASON_INVALID_OP_ID,
            f"op_id must match {OP_ID_RE.pattern}",
        )
    schema_version = entry.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        return "rejected", _reject(
            index, op_id, REASON_INVALID_SCHEMA_VERSION, "schema_version must be an int"
        )
    if schema_version > declared_schema_version:
        return "rejected", _reject(
            index,
            op_id,
            REASON_SCHEMA_AHEAD,
            f"schema_version {schema_version} is ahead of declared {declared_schema_version}",
        )
    if schema_version < MIN_SCHEMA_VERSION:
        return "rejected", _reject(
            index,
            op_id,
            REASON_SCHEMA_TOO_OLD,
            f"schema_version {schema_version} is below minimum {MIN_SCHEMA_VERSION}",
        )
    value = entry.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "rejected", _reject(
            index, op_id, REASON_INVALID_VALUE, "value must be a number"
        )
    if not math.isfinite(value):
        return "rejected", _reject(
            index, op_id, REASON_INVALID_VALUE, "value must be finite"
        )
    return "ok", op_id, value


def _validate_declared_schema(declared_schema_version: Any) -> int:
    if (
        isinstance(declared_schema_version, bool)
        or not isinstance(declared_schema_version, int)
        or declared_schema_version < MIN_SCHEMA_VERSION
    ):
        raise MatrixInputError(
            ERROR_INVALID_SCHEMA,
            f"declared_schema_version must be an int >= {MIN_SCHEMA_VERSION}",
        )
    return declared_schema_version


def _materialize_journal(entries: Any) -> list:
    if isinstance(entries, (str, bytes, bytearray, Mapping)) or not isinstance(
        entries, Iterable
    ):
        raise MatrixInputError(ERROR_INVALID_JOURNAL, "entries must be an iterable of mappings")
    materialized = list(entries)
    if len(materialized) > MAX_JOURNAL_ENTRIES:
        raise MatrixInputError(
            ERROR_LIMIT_EXCEEDED,
            f"at most {MAX_JOURNAL_ENTRIES} journal entries are accepted, got {len(materialized)}",
        )
    return materialized


def _validate_initial_state(initial_state: Any) -> dict:
    if initial_state is None:
        return {}
    if not isinstance(initial_state, Mapping):
        raise MatrixInputError(ERROR_INVALID_INITIAL_STATE, "initial_state must be a mapping or None")
    if len(initial_state) > MAX_STATE_ENTRIES:
        raise MatrixInputError(
            ERROR_LIMIT_EXCEEDED,
            f"at most {MAX_STATE_ENTRIES} initial-state entries are accepted",
        )
    state: dict = {}
    for key, value in initial_state.items():
        if not isinstance(key, str) or not OP_ID_RE.fullmatch(key):
            raise MatrixInputError(
                ERROR_INVALID_INITIAL_STATE, f"invalid state key {key!r}"
            )
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise MatrixInputError(
                ERROR_INVALID_INITIAL_STATE, f"state value for {key!r} must be a number"
            )
        if not math.isfinite(value):
            raise MatrixInputError(
                ERROR_INVALID_INITIAL_STATE, f"state value for {key!r} must be finite"
            )
        state[key] = value
    return state


def replay_journal(
    entries: Iterable[Any],
    *,
    declared_schema_version: int,
    initial_state: Mapping | None = None,
) -> dict:
    """Deterministically replay a journal: restart, schema, idempotency.

    ``declared_schema_version`` is the schema boundary of the reader: an entry
    above it (:data:`REASON_SCHEMA_AHEAD`) or below
    :data:`MIN_SCHEMA_VERSION` (:data:`REASON_SCHEMA_TOO_OLD`) is refused, not
    migrated. Idempotency is first-write-wins: a repeated ``op_id`` with the
    same value is skipped (:data:`OUTCOME_SKIPPED`), a repeated ``op_id`` with a
    *different* value is refused with :data:`REASON_CONFLICTING_REPLAY` instead
    of being silently accepted. ``initial_state`` supports restart resume: the
    state carried over from a crashed run makes already-applied ``op_id``s
    idempotent for the resumed tail.

    Structurally invalid input (non-iterable entries, invalid schema, oversized
    journal, invalid ``initial_state``) raises :class:`MatrixInputError`;
    individual bad entries are *recorded* in ``rejected``, never raised.
    """
    declared = _validate_declared_schema(declared_schema_version)
    materialized = _materialize_journal(entries)
    state = _validate_initial_state(initial_state)
    applied: list = []
    skipped: list = []
    rejected: list = []
    for index, entry in enumerate(materialized):
        parsed = _parse_entry(entry, index, declared)
        if parsed[0] == "rejected":
            rejected.append(parsed[1])
            continue
        _, op_id, value = parsed
        if op_id in state:
            if state[op_id] == value:
                skipped.append(op_id)
            else:
                rejected.append(
                    _reject(
                        index,
                        op_id,
                        REASON_CONFLICTING_REPLAY,
                        f"replayed value {value!r} conflicts with applied value {state[op_id]!r}",
                    )
                )
            continue
        state[op_id] = value
        applied.append(op_id)
    report = {
        "schema": SCHEMA,
        "status": STATUS_OK if not rejected else STATUS_PARTIAL,
        "declared_schema_version": declared,
        "state": dict(state),
        "applied": applied,
        "skipped_duplicates": skipped,
        "rejected": rejected,
        "counts": {
            "applied": len(applied),
            "skipped_duplicates": len(skipped),
            "rejected": len(rejected),
        },
        "state_sha256": digest(canonical(state).encode("utf-8")),
    }
    # Fail closed if any unrepresentable value slipped into the report.
    canonical(report)
    return report


def rollback_journal(
    entries: Iterable[Any],
    *,
    declared_schema_version: int,
    checkpoint_index: int,
) -> dict:
    """Roll back to ``checkpoint_index`` (the number of leading entries kept).

    ``checkpoint_index`` in ``[0, len(entries)]``; out-of-range, bool or
    non-int checkpoints raise :class:`MatrixInputError` -- a rollback never
    silently truncates to something else than asked. The resulting state is
    exactly ``replay_journal(entries[:checkpoint_index])``, and re-applying the
    remaining entries with that state as ``initial_state`` recovers the full
    state (restart-after-rollback convergence).
    """
    materialized = _materialize_journal(entries)
    if isinstance(checkpoint_index, bool) or not isinstance(checkpoint_index, int):
        raise MatrixInputError(
            ERROR_INVALID_CHECKPOINT, "checkpoint_index must be an int"
        )
    if checkpoint_index < 0 or checkpoint_index > len(materialized):
        raise MatrixInputError(
            ERROR_INVALID_CHECKPOINT,
            f"checkpoint_index {checkpoint_index} outside [0, {len(materialized)}]",
        )
    report = replay_journal(
        materialized[:checkpoint_index], declared_schema_version=declared_schema_version
    )
    return {**report, "checkpoint_index": checkpoint_index}


# ---------------------------------------------------------------------------
# Built-in bounded matrix (all four categories x the three inspected targets).
# No receipt: coverage is honestly UNVERIFIED until the Controller supplies one.
# ---------------------------------------------------------------------------
def builtin_cases() -> tuple:
    """The default bounded matrix: 12 cases, 4 categories x 3 targets."""
    return (
        FailureMode(
            case_id="V27-R08-RESTART-HOST-01",
            category=CATEGORY_RESTART,
            target_path=TARGET_HOST_HEALTH,
            target_function="build_snapshot",
            scenario=(
                "Collector process restarts between probe reads and immediately rebuilds the "
                "snapshot from the same readings, same injected clock and same source tag."
            ),
            observable_acceptance=(
                "Two build_snapshot calls with identical readings, now and source return the same "
                "snapshot_sha256, tier, derived figures and metrics."
            ),
            negative_path_evidence=(
                "After restart a missing required probe yields status UNKNOWN with reason "
                "MISSING_PROBE and is_heartbeat_ok() is False -- never a fabricated healthy beat."
            ),
        ),
        FailureMode(
            case_id="V27-R08-ROLLBACK-HOST-01",
            category=CATEGORY_ROLLBACK,
            target_path=TARGET_HOST_HEALTH,
            target_function="build_snapshot",
            scenario=(
                "Telemetry rolls the probe set back to the last known-good collection after a bad "
                "deployment and re-collects through the same normalizer."
            ),
            observable_acceptance=(
                "Rebuilding from the rolled-back readings reproduces the exact snapshot_sha256 of "
                "the known-good collection, including identical unknown_reasons ordering."
            ),
            negative_path_evidence=(
                "MemAvailable > MemTotal in the rolled-back probe set raises TelemetryError "
                "INCONSISTENT_MEMORY instead of being normalized into a healthy snapshot."
            ),
        ),
        FailureMode(
            case_id="V27-R08-SCHEMA-HOST-01",
            category=CATEGORY_SCHEMA_BOUNDARY,
            target_path=TARGET_HOST_HEALTH,
            target_function="snapshot_hash",
            scenario=(
                "A snapshot written at schema jarvis.host_health/1 crosses a reader boundary and is "
                "re-validated from its canonical projection without re-collection."
            ),
            observable_acceptance=(
                "snapshot_hash over the payload excluding snapshot_sha256 reproduces the stored "
                "binding byte-for-byte across rebuilds."
            ),
            negative_path_evidence=(
                "Any tampered payload field yields a different digest, so a boundary-crossing "
                "snapshot fails its binding instead of being re-certified."
            ),
        ),
        FailureMode(
            case_id="V27-R08-IDEMPOTENCY-HOST-01",
            category=CATEGORY_IDEMPOTENCY,
            target_path=TARGET_HOST_HEALTH,
            target_function="compute_pressure",
            scenario=(
                "Pressure tiering is recomputed repeatedly from the same derived figures during "
                "replayed collection cycles."
            ),
            observable_acceptance=(
                "compute_pressure on the same derived mapping returns an identical tier and factors "
                "on every call, independent of call count."
            ),
            negative_path_evidence=(
                "A restarts count at or above the frozen critical threshold maps to CRITICAL on "
                "every repeat; repetition never degrades it to NOMINAL."
            ),
        ),
        FailureMode(
            case_id="V27-R08-RESTART-BUDGET-01",
            category=CATEGORY_RESTART,
            target_path=TARGET_CONTEXT_BUDGET,
            target_function="evaluate_frontier",
            scenario=(
                "The frontier evaluator restarts with no persisted state and re-runs the identical "
                "synthetic sample list and ceilings."
            ),
            observable_acceptance=(
                "Re-running evaluate_frontier on the same samples reproduces an identical frontier "
                "projection, counts and frontier_sha256."
            ),
            negative_path_evidence=(
                "A duplicate config_id after restart raises FrontierInputError "
                "DUPLICATE_CONFIG_ID instead of silently double-counting the configuration."
            ),
        ),
        FailureMode(
            case_id="V27-R08-ROLLBACK-BUDGET-01",
            category=CATEGORY_ROLLBACK,
            target_path=TARGET_CONTEXT_BUDGET,
            target_function="_resolve_ceilings",
            scenario=(
                "Oracle ARM ceiling configuration rolls back to the previous Ceilings values after "
                "an unsafe tuning edit."
            ),
            observable_acceptance=(
                "Resolving the rolled-back mapping yields the previous Ceilings exactly, and "
                "re-evaluation reproduces the prior frontier_sha256."
            ),
            negative_path_evidence=(
                "An unknown ceiling key or a non-positive ram_ceiling_mib is refused with "
                "FrontierInputError INVALID_CEILINGS instead of being applied."
            ),
        ),
        FailureMode(
            case_id="V27-R08-SCHEMA-BUDGET-01",
            category=CATEGORY_SCHEMA_BOUNDARY,
            target_path=TARGET_CONTEXT_BUDGET,
            target_function="export_json",
            scenario=(
                "A frontier report at schema jarvis.m01.context_budget_frontier/1 is exported, "
                "handed across a boundary and re-imported by the same reader."
            ),
            observable_acceptance=(
                "export_json of the same evaluated report is byte-identical across runs and parses "
                "back to an equal report."
            ),
            negative_path_evidence=(
                "A sample disqualified INVALID_METRIC never reaches the exported frontier, so a "
                "non-numeric metric cannot cross the boundary as a value."
            ),
        ),
        FailureMode(
            case_id="V27-R08-IDEMPOTENCY-BUDGET-01",
            category=CATEGORY_IDEMPOTENCY,
            target_path=TARGET_CONTEXT_BUDGET,
            target_function="_frontier_digest",
            scenario=(
                "The frontier digest is recomputed after repeated evaluations of the same admissible "
                "set."
            ),
            observable_acceptance=(
                "_frontier_digest with the same ceilings and frontier projection returns the "
                "identical SHA-256 binding on every call."
            ),
            negative_path_evidence=(
                "Changing a single projected metric changes the digest, so a stale reused binding is "
                "detected instead of replayed as valid."
            ),
        ),
        FailureMode(
            case_id="V27-R08-RESTART-FRESH-01",
            category=CATEGORY_RESTART,
            target_path=TARGET_SOURCE_FRESHNESS,
            target_function="judge_source_freshness",
            scenario=(
                "The freshness authority restarts and re-judges the same references with the same "
                "registries and the same explicit reference_time."
            ),
            observable_acceptance=(
                "The rebuilt judgment returns identical EvidenceRef tuples and identical rejection "
                "status/reason counters for identical inputs."
            ),
            negative_path_evidence=(
                "An identity without an explicit True ACL entry is rejected "
                "CURRENT_ACL_NOT_GRANTED and never appears as evidence after restart."
            ),
        ),
        FailureMode(
            case_id="V27-R08-ROLLBACK-FRESH-01",
            category=CATEGORY_ROLLBACK,
            target_path=TARGET_SOURCE_FRESHNESS,
            target_function="select_current_evidence",
            scenario=(
                "ACL and version registry roll back to a previous authoritative snapshot before "
                "evidence references are re-selected."
            ),
            observable_acceptance=(
                "Selection under the rolled-back registries returns exactly the references allowed "
                "by that snapshot's explicit True grants at the same reference_time."
            ),
            negative_path_evidence=(
                "A revoked identity rolled back out of the ACL yields no EvidenceRef and only "
                "aggregate rejection counts -- never a resurrected reference."
            ),
        ),
        FailureMode(
            case_id="V27-R08-SCHEMA-FRESH-01",
            category=CATEGORY_SCHEMA_BOUNDARY,
            target_path=TARGET_SOURCE_FRESHNESS,
            target_function="_parse_time",
            scenario=(
                "Timestamps cross the ISO-8601 boundary between 'Z' notation and explicit UTC "
                "offsets at the validity cutoff."
            ),
            observable_acceptance=(
                "A 'Z'-suffixed timestamp parses to the identical UTC instant and formats back to "
                "the same canonical string as the equivalent offset form."
            ),
            negative_path_evidence=(
                "A naive timestamp without an explicit timezone is refused with 'invalid <field>' "
                "instead of being interpreted as local time."
            ),
        ),
        FailureMode(
            case_id="V27-R08-IDEMPOTENCY-FRESH-01",
            category=CATEGORY_IDEMPOTENCY,
            target_path=TARGET_SOURCE_FRESHNESS,
            target_function="_parse_ref",
            scenario=(
                "The same SourceRef is parsed repeatedly while judging a batch that contains "
                "replayed references."
            ),
            observable_acceptance=(
                "_parse_ref on an identical SourceRef yields an identical signature (valid_at, "
                "observed_at, superseded, error) on every call."
            ),
            negative_path_evidence=(
                "Two non-identical records for one identity and version suppress that identity with "
                "CONTRADICTORY_SAME_ID_VERSION instead of being applied twice."
            ),
        ),
    )


__all__ = [
    "COVERAGE_UNVERIFIED",
    "COVERAGE_VERIFIED",
    "CATEGORIES",
    "DECISION_ADMITTED",
    "DECISION_ESCALATE",
    "DECISION_REJECTED",
    "FailureMode",
    "INTEGRATION_TARGETS",
    "MAX_MATRIX_CASES",
    "MatrixInputError",
    "SOURCE_REFS",
    "SCHEMA",
    "TARGET_CONTEXT_BUDGET",
    "TARGET_HOST_HEALTH",
    "TARGET_SOURCE_FRESHNESS",
    "builtin_cases",
    "build_matrix",
    "canonical",
    "digest",
    "evaluate_proposal",
    "map_uncovered_functions",
    "matrix_hash",
    "matrix_payload",
    "replay_journal",
    "rollback_journal",
    "verify_matrix_binding",
]
