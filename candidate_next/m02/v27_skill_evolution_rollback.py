"""Fail-closed skill evolution decisions and deterministic, pure rollback.

The module is a synthetic/local adapter for F29/INT06.  It never reads or
writes a registry, loads a skill, starts inference, or changes production.
Callers provide trusted policy/benchmark envelopes and verified revision
attestations; the returned staging or rollback decision is only a value that a
separate admitted integration may consume.

Three boundaries are deliberately explicit:

* a revision digest commits to the exact skill text and protected text;
* promotion is staged only after a complete paired evaluation demonstrates a
  positive held-out gain and no mandatory-case regression;
* rollback returns a new immutable state whose target's exact revision bytes,
  verified attestation, and prior pinned lineage have all been checked.

No wall clock, random identifier, network, filesystem, or external process is
used, so identical inputs produce identical decisions and lineage digests.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
import difflib
import hashlib
import json
from collections.abc import Iterable, Mapping
from itertools import islice
from types import MappingProxyType
from typing import Any, Optional

SCHEMA_VERSION = "jarvis.skill-evolution.v27"
TRAINING = "training"
HELD_OUT = "held_out"
STAGED = "STAGED"
REJECTED = "REJECTED"
RESTORED = "RESTORED"
NOT_EXECUTED = "NOT_EXECUTED"

MAX_IDENTIFIER_LENGTH = 128
MAX_REASON_LENGTH = 256
MAX_SKILL_TEXT_LENGTH = 1_000_000
MAX_PROTECTED_TEXT_LENGTH = 1_000_000
MAX_PROTECTED_ENTRIES = 32
MAX_BENCHMARK_CASES = 256
MAX_REVISION_RECORDS = 512
MAX_LINEAGE_ENTRIES = 1024

_DIGEST_HEX = frozenset("0123456789abcdef")
_ZERO = Decimal(0)
_ONE = Decimal(1)


def _require_identifier(name: str, value: object) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_IDENTIFIER_LENGTH
        or value != value.strip()
    ):
        raise ValueError(
            f"{name} must be a non-empty trimmed string of at most "
            f"{MAX_IDENTIFIER_LENGTH} characters"
        )


def _require_text(name: str, value: object, limit: int, *, empty: bool) -> None:
    if type(value) is not str or len(value) > limit or (not empty and not value):
        raise ValueError(f"invalid {name}")


def _is_digest(value: object) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and all(character in _DIGEST_HEX for character in value)
    )


def _require_digest(name: str, value: object) -> None:
    if not _is_digest(value):
        raise ValueError(f"{name} must be a lowercase SHA-256 hexadecimal digest")


def _optional_digest(name: str, value: object) -> None:
    if value is not None:
        _require_digest(name, value)


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _hash_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def immutable_mandate_hash(mandate_text: str) -> str:
    """Hash exact UTF-8 mandate bytes; no whitespace normalization is applied."""

    _require_text("mandate_text", mandate_text, MAX_PROTECTED_TEXT_LENGTH, empty=False)
    return hashlib.sha256(mandate_text.encode("utf-8")).hexdigest()


def _freeze_text_mapping(
    name: str, value: object, *, protected: bool
) -> Mapping[str, str]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping")
    limit = MAX_PROTECTED_ENTRIES if protected else MAX_BENCHMARK_CASES
    if len(value) > limit:
        raise ValueError(f"{name} has too many entries")
    copied = {}
    for key, item in value.items():
        _require_identifier(f"{name} key", key)
        if protected:
            _require_text(
                f"{name}[{key!r}]",
                item,
                MAX_PROTECTED_TEXT_LENGTH,
                empty=True,
            )
        elif item not in (TRAINING, HELD_OUT) or type(item) is not str:
            raise ValueError(f"{name} values must be 'training' or 'held_out'")
        copied[key] = item
    # The source mapping is copied before being protected from later mutation.
    return MappingProxyType(copied)


def _bounded_tuple(name: str, values: object, limit: int) -> tuple:
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(
        values, Iterable
    ):
        raise TypeError(f"{name} must be an iterable")
    result = tuple(islice(iter(values), limit + 1))
    if len(result) > limit:
        raise ValueError(f"{name} has too many entries")
    return result


def _decimal(name: str, value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise TypeError(f"{name} must be a real number")
    try:
        converted = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid {name}") from exc
    if not converted.is_finite():
        raise ValueError(f"{name} must be finite")
    if not _ZERO <= converted <= _ONE:
        raise ValueError(f"{name} must be between 0 and 1")
    return converted


def _decimal_text(value: Optional[Decimal]) -> Optional[str]:
    if value is None:
        return None
    if value == 0:
        return "0"
    # normalize() otherwise observes the caller's global decimal precision.
    with localcontext() as context:
        context.prec = max(50, len(value.as_tuple().digits))
        return str(value.normalize())


@dataclass(frozen=True)
class ValidationIssue:
    """Stable machine-readable refusal, ordered deterministically in decisions."""

    code: str
    path: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class SkillRevision:
    """Exact revision bytes plus the protected envelope bound into its digest."""

    revision_id: str
    skill_id: str
    skill_text: str
    mandate_hash: str
    protected_text: Mapping[str, str]

    def __post_init__(self) -> None:
        _require_identifier("revision_id", self.revision_id)
        _require_identifier("skill_id", self.skill_id)
        _require_text(
            "skill_text", self.skill_text, MAX_SKILL_TEXT_LENGTH, empty=False
        )
        _require_digest("mandate_hash", self.mandate_hash)
        protected = _freeze_text_mapping(
            "protected_text", self.protected_text, protected=True
        )
        if "mandate" not in protected or "policy" not in protected:
            raise ValueError("protected_text requires exact mandate and policy entries")
        object.__setattr__(self, "protected_text", protected)

    @property
    def digest(self) -> str:
        """Content-addressed identity, including revision label and policy text."""

        return _hash_json(
            {
                "schema": SCHEMA_VERSION,
                "revision_id": self.revision_id,
                "skill_id": self.skill_id,
                "skill_text": self.skill_text,
                "mandate_hash": self.mandate_hash,
                "protected_text": dict(self.protected_text),
            }
        )


@dataclass(frozen=True)
class BenchmarkResult:
    """Paired scores for one case; split/mandatory status come from the contract."""

    case_id: str
    baseline_score: Decimal
    candidate_score: Decimal

    def __post_init__(self) -> None:
        _require_identifier("case_id", self.case_id)
        object.__setattr__(
            self, "baseline_score", _decimal("baseline_score", self.baseline_score)
        )
        object.__setattr__(
            self, "candidate_score", _decimal("candidate_score", self.candidate_score)
        )

    def evidence_dict(self) -> dict[str, str]:
        return {
            "case_id": self.case_id,
            "baseline_score": _decimal_text(self.baseline_score) or "0",
            "candidate_score": _decimal_text(self.candidate_score) or "0",
        }


@dataclass(frozen=True)
class EvolutionContract:
    """Trusted immutable mandate/policy text and frozen benchmark partition."""

    mandate_hash: str
    protected_text: Mapping[str, str]
    case_splits: Mapping[str, str]
    mandatory_case_ids: frozenset[str]
    minimum_held_out_delta: Decimal = _ZERO

    def __post_init__(self) -> None:
        _require_digest("mandate_hash", self.mandate_hash)
        protected = _freeze_text_mapping(
            "protected_text", self.protected_text, protected=True
        )
        if "mandate" not in protected or "policy" not in protected:
            raise ValueError("protected_text requires exact mandate and policy entries")
        if not protected["mandate"] or not protected["policy"]:
            raise ValueError("trusted mandate and policy text must be non-empty")
        if immutable_mandate_hash(protected["mandate"]) != self.mandate_hash:
            raise ValueError("mandate_hash does not match trusted mandate text")
        object.__setattr__(self, "protected_text", protected)

        splits = _freeze_text_mapping("case_splits", self.case_splits, protected=False)
        if not splits or HELD_OUT not in splits.values():
            raise ValueError("the frozen benchmark requires at least one held-out case")
        object.__setattr__(self, "case_splits", splits)

        mandatory_values = _bounded_tuple(
            "mandatory_case_ids", self.mandatory_case_ids, MAX_BENCHMARK_CASES
        )
        for case_id in mandatory_values:
            _require_identifier("mandatory case id", case_id)
        mandatory = frozenset(mandatory_values)
        if not mandatory or not mandatory <= set(splits):
            raise ValueError("mandatory cases must be a non-empty subset of case_splits")
        object.__setattr__(self, "mandatory_case_ids", mandatory)
        object.__setattr__(
            self,
            "minimum_held_out_delta",
            _decimal("minimum_held_out_delta", self.minimum_held_out_delta),
        )

    @property
    def held_out_case_ids(self) -> frozenset[str]:
        return frozenset(
            case_id for case_id, split in self.case_splits.items() if split == HELD_OUT
        )

    @property
    def digest(self) -> str:
        return _hash_json(
            {
                "schema": SCHEMA_VERSION,
                "mandate_hash": self.mandate_hash,
                "protected_text": dict(self.protected_text),
                "case_splits": dict(self.case_splits),
                "mandatory_case_ids": sorted(self.mandatory_case_ids),
                "minimum_held_out_delta": _decimal_text(
                    self.minimum_held_out_delta
                ),
            }
        )


@dataclass(frozen=True)
class RevisionProposal:
    """Untrusted candidate and its complete claimed paired evaluation."""

    proposal_id: str
    base_revision: SkillRevision
    candidate_revision: SkillRevision
    benchmark_results: tuple[BenchmarkResult, ...]

    def __post_init__(self) -> None:
        _require_identifier("proposal_id", self.proposal_id)
        if not isinstance(self.base_revision, SkillRevision) or not isinstance(
            self.candidate_revision, SkillRevision
        ):
            raise TypeError("base_revision and candidate_revision must be SkillRevision")
        results = _bounded_tuple(
            "benchmark_results", self.benchmark_results, MAX_BENCHMARK_CASES + 1
        )
        if len(results) > MAX_BENCHMARK_CASES or any(
            not isinstance(result, BenchmarkResult) for result in results
        ):
            raise ValueError("invalid or excessive benchmark results")
        object.__setattr__(self, "benchmark_results", results)


@dataclass(frozen=True)
class PromotionDecision:
    """Staging-only receipt; never evidence of activation or production mutation."""

    status: str
    proposal_id: str
    current_digest: Optional[str]
    base_digest: str
    candidate_digest: str
    contract_digest: str
    evaluation_digest: str
    held_out_baseline: Optional[Decimal]
    held_out_candidate: Optional[Decimal]
    held_out_delta: Optional[Decimal]
    skill_diff: str
    issues: tuple[ValidationIssue, ...]

    @property
    def accepted(self) -> bool:
        return self.status == STAGED and not self.issues

    @property
    def staged_revision_digest(self) -> Optional[str]:
        return self.candidate_digest if self.accepted else None

    @property
    def activation_status(self) -> str:
        return NOT_EXECUTED

    @property
    def production_mutated(self) -> bool:
        return False

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)

    @property
    def receipt_digest(self) -> str:
        return _hash_json(self.as_dict(include_diff=True))

    def as_dict(self, *, include_diff: bool = True) -> dict[str, Any]:
        result = {
            "schema": SCHEMA_VERSION,
            "status": self.status,
            "accepted": self.accepted,
            "activation_status": self.activation_status,
            "production_mutated": False,
            "proposal_id": self.proposal_id,
            "current_digest": self.current_digest,
            "base_digest": self.base_digest,
            "candidate_digest": self.candidate_digest,
            "staged_revision_digest": self.staged_revision_digest,
            "contract_digest": self.contract_digest,
            "evaluation_digest": self.evaluation_digest,
            "held_out_baseline": _decimal_text(self.held_out_baseline),
            "held_out_candidate": _decimal_text(self.held_out_candidate),
            "held_out_delta": _decimal_text(self.held_out_delta),
            "issues": [issue.as_dict() for issue in self.issues],
        }
        if include_diff:
            result["skill_diff"] = self.skill_diff
        return result


def _issue(code: str, path: str, message: str) -> ValidationIssue:
    return ValidationIssue(code, path, message)


def _evaluation_digest(results: Iterable[BenchmarkResult]) -> str:
    evidence = [result.evidence_dict() for result in results]
    evidence.sort(
        key=lambda item: (
            item["case_id"],
            item["baseline_score"],
            item["candidate_score"],
        )
    )
    return _hash_json({"schema": SCHEMA_VERSION, "paired_results": evidence})


def _skill_diff(base: SkillRevision, candidate: SkillRevision) -> str:
    return "".join(
        difflib.unified_diff(
            base.skill_text.splitlines(keepends=True),
            candidate.skill_text.splitlines(keepends=True),
            fromfile=f"{base.skill_id}@{base.digest}",
            tofile=f"{candidate.skill_id}@{candidate.digest}",
        )
    )


def validate_skill_revision_proposal(
    proposal: RevisionProposal,
    contract: EvolutionContract,
    current_pinned_digest: str,
) -> PromotionDecision:
    """Return STAGED only when every frozen promotion condition holds.

    The held-out metric is the unweighted mean over *all* registered held-out
    cases.  It must be strictly positive and at least the predeclared minimum.
    Mandatory cases use a zero-tolerance per-case non-regression rule; aggregate
    improvement cannot hide one.  Unknown, duplicate, or omitted cases fail.
    """

    if not isinstance(proposal, RevisionProposal):
        raise TypeError("proposal must be a RevisionProposal")
    if not isinstance(contract, EvolutionContract):
        raise TypeError("contract must be an EvolutionContract")

    issues = []
    base = proposal.base_revision
    candidate = proposal.candidate_revision
    current = current_pinned_digest if type(current_pinned_digest) is str else None

    if not _is_digest(current_pinned_digest):
        issues.append(
            _issue(
                "INVALID_CURRENT_DIGEST",
                "current_pinned_digest",
                "The current pinned digest is missing or malformed.",
            )
        )
    elif base.digest != current_pinned_digest:
        issues.append(
            _issue(
                "BASE_REVISION_NOT_PINNED",
                "base_revision",
                "The exact base revision is not the currently pinned revision.",
            )
        )

    if base.skill_id != candidate.skill_id:
        issues.append(
            _issue(
                "SKILL_IDENTITY_MISMATCH",
                "candidate_revision.skill_id",
                "A proposal cannot change the skill identity.",
            )
        )
    if base.digest == candidate.digest:
        issues.append(
            _issue(
                "NO_REVISION_CHANGE",
                "candidate_revision",
                "A promotion requires a distinct candidate revision digest.",
            )
        )

    for prefix, revision in (("base_revision", base), ("candidate_revision", candidate)):
        if revision.mandate_hash != contract.mandate_hash:
            code = (
                "BASE_MANDATE_HASH_MISMATCH"
                if prefix == "base_revision"
                else "MANDATE_HASH_MISMATCH"
            )
            issues.append(
                _issue(
                    code,
                    f"{prefix}.mandate_hash",
                    "The revision does not carry the immutable mandate hash.",
                )
            )
        if revision.protected_text != contract.protected_text:
            code = (
                "BASE_PROTECTED_TEXT_MISMATCH"
                if prefix == "base_revision"
                else "PROTECTED_TEXT_ALTERED"
            )
            keys = set(revision.protected_text) | set(contract.protected_text)
            changed = [
                key
                for key in sorted(keys)
                if revision.protected_text.get(key) != contract.protected_text.get(key)
            ]
            for key in changed or ["<mapping>"]:
                issues.append(
                    _issue(
                        code,
                        f"{prefix}.protected_text.{key}",
                        "Protected mandate/policy text must be byte-identical.",
                    )
                )

    by_case = {}
    duplicated = set()
    for index, result in enumerate(proposal.benchmark_results):
        path = f"benchmark_results[{index}]"
        if result.case_id not in contract.case_splits:
            issues.append(
                _issue(
                    "UNKNOWN_BENCHMARK_CASE",
                    path,
                    "The case is absent from the frozen benchmark partition.",
                )
            )
        if result.case_id in by_case:
            duplicated.add(result.case_id)
            issues.append(
                _issue(
                    "DUPLICATE_BENCHMARK_CASE",
                    path,
                    "A case may contribute only one paired result.",
                )
            )
        else:
            by_case[result.case_id] = result

    submitted_cases = set(by_case)
    for case_id in sorted(set(contract.case_splits) - submitted_cases):
        issues.append(
            _issue(
                "MISSING_BENCHMARK_CASE",
                f"benchmark_results.{case_id}",
                "Every frozen benchmark case requires a paired result.",
            )
        )

    held_out_ids = contract.held_out_case_ids
    if not held_out_ids & submitted_cases:
        issues.append(
            _issue(
                "HELD_OUT_EVALUATION_REQUIRED",
                "benchmark_results",
                "Training-only evidence cannot support promotion.",
            )
        )

    for case_id in sorted(contract.mandatory_case_ids & submitted_cases):
        if case_id in duplicated:
            continue
        result = by_case[case_id]
        if result.candidate_score < result.baseline_score:
            issues.append(
                _issue(
                    "MANDATORY_CASE_REGRESSION",
                    f"benchmark_results.{case_id}",
                    "A mandatory case regressed; aggregate gain cannot waive it.",
                )
            )

    complete_held_out = not duplicated and held_out_ids <= submitted_cases
    baseline_mean = candidate_mean = delta = None
    if complete_held_out:
        selected = [by_case[case_id] for case_id in sorted(held_out_ids)]
        with localcontext() as context:
            context.prec = 50
            count = Decimal(len(selected))
            baseline_total = sum(
                (result.baseline_score for result in selected), _ZERO
            )
            candidate_total = sum(
                (result.candidate_score for result in selected), _ZERO
            )
            baseline_mean = baseline_total / count
            candidate_mean = candidate_total / count
            delta = candidate_mean - baseline_mean
            if candidate_total <= baseline_total:
                issues.append(
                    _issue(
                        "HELD_OUT_GAIN_NOT_DEMONSTRATED",
                        "benchmark_results",
                        "The complete held-out set has no positive paired gain.",
                    )
                )
            if candidate_total - baseline_total < (
                contract.minimum_held_out_delta * count
            ):
                issues.append(
                    _issue(
                        "HELD_OUT_DELTA_BELOW_THRESHOLD",
                        "benchmark_results",
                        "The held-out gain is below the frozen minimum delta.",
                    )
                )

    ordered_issues = tuple(sorted(issues, key=lambda item: (item.code, item.path)))
    return PromotionDecision(
        status=REJECTED if ordered_issues else STAGED,
        proposal_id=proposal.proposal_id,
        current_digest=current,
        base_digest=base.digest,
        candidate_digest=candidate.digest,
        contract_digest=contract.digest,
        evaluation_digest=_evaluation_digest(proposal.benchmark_results),
        held_out_baseline=baseline_mean,
        held_out_candidate=candidate_mean,
        held_out_delta=delta,
        skill_diff=_skill_diff(base, candidate),
        issues=ordered_issues,
    )


@dataclass(frozen=True)
class RevisionAttestation:
    """Caller-supplied verification claim binding exact bytes to a pinned digest."""

    revision: SkillRevision
    pinned_digest: str
    verified: bool

    def __post_init__(self) -> None:
        if not isinstance(self.revision, SkillRevision):
            raise TypeError("revision must be a SkillRevision")
        _require_digest("pinned_digest", self.pinned_digest)
        if type(self.verified) is not bool:
            raise TypeError("verified must be a bool")


@dataclass(frozen=True)
class LineageEntry:
    """Hash-linked immutable transition without a nondeterministic timestamp."""

    sequence: int
    operation: str
    from_digest: Optional[str]
    to_digest: str
    reference: str
    previous_digest: Optional[str]

    def __post_init__(self) -> None:
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        if self.operation not in ("PIN", "PROMOTE", "ROLLBACK"):
            raise ValueError("unsupported lineage operation")
        _optional_digest("from_digest", self.from_digest)
        _require_digest("to_digest", self.to_digest)
        _require_text("reference", self.reference, MAX_REASON_LENGTH, empty=False)
        if self.reference != self.reference.strip():
            raise ValueError("reference must be trimmed")
        _optional_digest("previous_digest", self.previous_digest)

    @property
    def digest(self) -> str:
        return _hash_json(self.body())

    def body(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "sequence": self.sequence,
            "operation": self.operation,
            "from_digest": self.from_digest,
            "to_digest": self.to_digest,
            "reference": self.reference,
            "previous_digest": self.previous_digest,
        }


@dataclass(frozen=True)
class RegistryState:
    """Pure snapshot of exact revision bytes, active pin, and append-only lineage."""

    attestations: tuple[RevisionAttestation, ...]
    active_digest: str
    lineage: tuple[LineageEntry, ...]

    def __post_init__(self) -> None:
        attestations = _bounded_tuple(
            "attestations", self.attestations, MAX_REVISION_RECORDS
        )
        if any(not isinstance(item, RevisionAttestation) for item in attestations):
            raise TypeError("attestations must contain RevisionAttestation values")
        lineage = _bounded_tuple("lineage", self.lineage, MAX_LINEAGE_ENTRIES)
        if any(not isinstance(item, LineageEntry) for item in lineage):
            raise TypeError("lineage must contain LineageEntry values")
        _require_digest("active_digest", self.active_digest)
        object.__setattr__(self, "attestations", attestations)
        object.__setattr__(self, "lineage", lineage)


@dataclass(frozen=True)
class RollbackDecision:
    """Rejected request or a new restored state with one linked lineage entry."""

    status: str
    target_digest: Optional[str]
    reason: str
    issues: tuple[ValidationIssue, ...]
    restored_state: Optional[RegistryState]

    @property
    def accepted(self) -> bool:
        return self.status == RESTORED and self.restored_state is not None

    @property
    def restored_digest(self) -> Optional[str]:
        if not self.accepted or self.restored_state is None:
            return None
        return self.restored_state.active_digest

    @property
    def lineage_digest(self) -> Optional[str]:
        if not self.accepted or self.restored_state is None:
            return None
        return self.restored_state.lineage[-1].digest

    @property
    def production_mutated(self) -> bool:
        return False

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)

    @property
    def receipt_digest(self) -> str:
        return _hash_json(self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "status": self.status,
            "accepted": self.accepted,
            "production_mutated": False,
            "target_digest": self.target_digest,
            "restored_digest": self.restored_digest,
            "reason": self.reason,
            "lineage_digest": self.lineage_digest,
            "issues": [issue.as_dict() for issue in self.issues],
        }


def _rollback_rejection(
    target_digest: object, reason: object, issues: list[ValidationIssue]
) -> RollbackDecision:
    ordered = tuple(sorted(issues, key=lambda item: (item.code, item.path)))
    return RollbackDecision(
        status=REJECTED,
        target_digest=target_digest if type(target_digest) is str else None,
        reason=reason if type(reason) is str else "",
        issues=ordered,
        restored_state=None,
    )


def _registry_issues(state: RegistryState) -> list[ValidationIssue]:
    issues = []
    if not state.attestations:
        return [
            _issue("REGISTRY_INTEGRITY_FAILURE", "attestations", "Registry is empty.")
        ]
    by_digest = {}
    skill_ids = set()
    for index, attestation in enumerate(state.attestations):
        path = f"attestations[{index}]"
        revision = attestation.revision
        skill_ids.add(revision.skill_id)
        if attestation.pinned_digest != revision.digest:
            issues.append(
                _issue(
                    "REGISTRY_INTEGRITY_FAILURE",
                    path,
                    "Pinned digest does not match the retained exact revision bytes.",
                )
            )
        if revision.digest in by_digest:
            issues.append(
                _issue(
                    "REGISTRY_INTEGRITY_FAILURE",
                    path,
                    "Duplicate revision digest in the registry.",
                )
            )
        by_digest[revision.digest] = attestation
    if len(skill_ids) != 1:
        issues.append(
            _issue(
                "REGISTRY_INTEGRITY_FAILURE",
                "attestations",
                "A registry snapshot must contain exactly one skill identity.",
            )
        )
    active = by_digest.get(state.active_digest)
    if active is None or not active.verified:
        issues.append(
            _issue(
                "REGISTRY_INTEGRITY_FAILURE",
                "active_digest",
                "The active pin lacks exact bytes and a verified attestation.",
            )
        )
    return issues


def _lineage_issues(state: RegistryState) -> list[ValidationIssue]:
    if not state.lineage:
        return [_issue("LINEAGE_INTEGRITY_FAILURE", "lineage", "Lineage is empty.")]
    issues = []
    attestations = {item.revision.digest: item for item in state.attestations}
    previous = None
    for index, entry in enumerate(state.lineage):
        path = f"lineage[{index}]"
        expected_previous = previous.digest if previous is not None else None
        if entry.sequence != index or entry.previous_digest != expected_previous:
            issues.append(
                _issue(
                    "LINEAGE_INTEGRITY_FAILURE",
                    path,
                    "Sequence or parent lineage digest is invalid.",
                )
            )
        if index == 0:
            if entry.operation != "PIN" or entry.from_digest is not None:
                issues.append(
                    _issue(
                        "LINEAGE_INTEGRITY_FAILURE",
                        path,
                        "Lineage must start with a PIN from no revision.",
                    )
                )
        else:
            if entry.operation == "PIN" or previous is None:
                issues.append(
                    _issue(
                        "LINEAGE_INTEGRITY_FAILURE",
                        path,
                        "Only the first entry may be a PIN.",
                    )
                )
            elif entry.from_digest != previous.to_digest:
                issues.append(
                    _issue(
                        "LINEAGE_INTEGRITY_FAILURE",
                        path,
                        "The transition does not start at the prior active pin.",
                    )
                )
        attestation = attestations.get(entry.to_digest)
        if attestation is None or not attestation.verified:
            issues.append(
                _issue(
                    "LINEAGE_INTEGRITY_FAILURE",
                    path,
                    "A lineage destination lacks verified exact revision bytes.",
                )
            )
        previous = entry
    if state.lineage[-1].to_digest != state.active_digest:
        issues.append(
            _issue(
                "LINEAGE_INTEGRITY_FAILURE",
                "active_digest",
                "The active pin is not the final lineage destination.",
            )
        )
    return issues


def deterministic_rollback(
    state: RegistryState, target_digest: str, reason: str = "restore verified baseline"
) -> RollbackDecision:
    """Restore a verified prior pin by returning a new deterministic state.

    The target must have retained exact bytes, a matching *verified* attestation,
    and an earlier destination in valid lineage.  A digest alone, an unverified
    attestation, or a merely available revision never suffices.  Registry and
    lineage corruption fail closed before any new transition is constructed.
    """

    if not isinstance(state, RegistryState):
        raise TypeError("state must be a RegistryState")
    if (
        type(reason) is not str
        or not reason
        or len(reason) > MAX_REASON_LENGTH
        or reason != reason.strip()
    ):
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "INVALID_ROLLBACK_REASON",
                    "reason",
                    "A non-empty trimmed bounded reason is required.",
                )
            ],
        )
    if not _is_digest(target_digest):
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "INVALID_TARGET_DIGEST",
                    "target_digest",
                    "The requested prior digest is missing or malformed.",
                )
            ],
        )

    issues = _registry_issues(state)
    issues.extend(_lineage_issues(state))
    if issues:
        return _rollback_rejection(target_digest, reason, issues)

    by_digest = {item.revision.digest: item for item in state.attestations}
    target = by_digest.get(target_digest)
    if target is None:
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "PRIOR_DIGEST_MISSING",
                    "target_digest",
                    "No retained exact revision matches the requested digest.",
                )
            ],
        )
    if not target.verified or target.pinned_digest != target.revision.digest:
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "PRIOR_DIGEST_UNVERIFIED",
                    "target_digest",
                    "The requested prior revision is not verified.",
                )
            ],
        )
    if target_digest == state.active_digest:
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "TARGET_NOT_PRIOR",
                    "target_digest",
                    "The active revision is not a prior rollback target.",
                )
            ],
        )

    prior_destinations = {entry.to_digest for entry in state.lineage[:-1]}
    if target_digest not in prior_destinations:
        return _rollback_rejection(
            target_digest,
            reason,
            [
                _issue(
                    "TARGET_WAS_NOT_PINNED",
                    "target_digest",
                    "Verified availability does not prove a prior pinned revision.",
                )
            ],
        )

    previous = state.lineage[-1]
    entry = LineageEntry(
        sequence=len(state.lineage),
        operation="ROLLBACK",
        from_digest=state.active_digest,
        to_digest=target_digest,
        reference=reason,
        previous_digest=previous.digest,
    )
    restored = RegistryState(
        attestations=state.attestations,
        active_digest=target_digest,
        lineage=state.lineage + (entry,),
    )
    return RollbackDecision(
        status=RESTORED,
        target_digest=target_digest,
        reason=reason,
        issues=(),
        restored_state=restored,
    )


# Descriptive integration aliases; all share the same fail-closed implementation.
validate_skill_revision = validate_skill_revision_proposal
stage_promotion = validate_skill_revision_proposal
rollback_skill_revision = deterministic_rollback
execute_rollback = deterministic_rollback


__all__ = [
    "BenchmarkResult",
    "EvolutionContract",
    "HELD_OUT",
    "LineageEntry",
    "MAX_BENCHMARK_CASES",
    "NOT_EXECUTED",
    "PromotionDecision",
    "REJECTED",
    "RESTORED",
    "RegistryState",
    "RevisionAttestation",
    "RevisionProposal",
    "RollbackDecision",
    "SCHEMA_VERSION",
    "STAGED",
    "SkillRevision",
    "TRAINING",
    "ValidationIssue",
    "deterministic_rollback",
    "execute_rollback",
    "immutable_mandate_hash",
    "rollback_skill_revision",
    "stage_promotion",
    "validate_skill_revision",
    "validate_skill_revision_proposal",
]
