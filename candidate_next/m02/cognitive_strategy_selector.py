"""Deterministic cognitive-strategy proposals for authorized synthetic requests.

This module selects a *strategy*, never an answer and never an execution.  All
facts are explicit, typed fixture descriptors supplied by the caller.  It has no
I/O, model, retrieval or tool adapter and cannot enlarge the request's authority.
Repeated readbacks are deliberately excluded from evidence independence.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import re
from typing import Any

FIXTURE_POLICY = "JARVIS-M02-COGNITIVE-STRATEGY-FIXTURE/1"
SCOPE = "FIXTURE_POLICY_ONLY"
MAX_PLAN_STEPS = 2
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,95}\Z")


class AuthorityStatus(str, Enum):
    CURRENT = "CURRENT"
    STALE = "STALE"
    REVOKED = "REVOKED"
    UNKNOWN = "UNKNOWN"


class IntentConfidence(str, Enum):
    CLEAR = "CLEAR"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"


class Completeness(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNKNOWN = "UNKNOWN"


class Conflict(str, Enum):
    NONE = "NONE"
    UNRESOLVED = "UNRESOLVED"
    UNKNOWN = "UNKNOWN"


class Freshness(str, Enum):
    CURRENT = "CURRENT"
    STALE = "STALE"
    UNKNOWN = "UNKNOWN"


class Complexity(str, Enum):
    SIMPLE = "SIMPLE"
    COMPLEX = "COMPLEX"
    UNKNOWN = "UNKNOWN"


class ToolPurpose(str, Enum):
    RETRIEVE = "RETRIEVE"
    VERIFY = "VERIFY"


class ToolEffect(str, Enum):
    READ_ONLY = "READ_ONLY"
    WRITE = "WRITE"
    NETWORK = "NETWORK"
    EXECUTE = "EXECUTE"
    UNKNOWN = "UNKNOWN"


class CapabilityCertainty(str, Enum):
    VERIFIED = "VERIFIED"
    UNKNOWN = "UNKNOWN"


class Strategy(str, Enum):
    DIRECT_ANSWER = "DIRECT_ANSWER"
    CLARIFY = "CLARIFY"
    RETRIEVE = "RETRIEVE"
    DECOMPOSE = "DECOMPOSE"
    VERIFY = "VERIFY"
    TOOL_PROPOSAL = "TOOL_PROPOSAL"
    ABSTAIN = "ABSTAIN"
    STOP = "STOP"


class Consumer(str, Enum):
    M03 = "M03"
    M04 = "M04"


@dataclass(frozen=True)
class Authorization:
    status: AuthorityStatus
    source_ref: str
    scope: str = FIXTURE_POLICY


@dataclass(frozen=True)
class Ambiguity:
    """A question reference, not request text or private user content."""

    question_ref: str
    answer_changes_result: bool


@dataclass(frozen=True)
class IntentDescriptor:
    confidence: IntentConfidence
    required_aspects: tuple[str, ...]
    ambiguities: tuple[Ambiguity, ...] = ()


@dataclass(frozen=True)
class EvidenceDescriptor:
    source_ref: str
    observation_ref: str
    completeness: Completeness
    conflict: Conflict
    freshness: Freshness
    covers_aspects: tuple[str, ...] = ()
    conflict_refs: tuple[str, ...] = ()
    readback_of: str | None = None


@dataclass(frozen=True)
class WorkDescriptor:
    complexity: Complexity = Complexity.SIMPLE
    dependency_grounds: tuple[str, ...] = ()


@dataclass(frozen=True)
class ToolRequest:
    tool_id: str
    purpose: ToolPurpose
    actual_effect: ToolEffect
    source_ref: str
    effect_ambiguous: bool = False


@dataclass(frozen=True)
class ToolCapability:
    tool_id: str
    purposes: tuple[ToolPurpose, ...]
    permitted_effects: tuple[ToolEffect, ...]
    source_ref: str
    supported: bool = True
    admitted: bool = True
    certainty: CapabilityCertainty = CapabilityCertainty.VERIFIED


@dataclass(frozen=True)
class Request:
    request_id: str
    authorization: Authorization
    intent: IntentDescriptor
    evidence: tuple[EvidenceDescriptor, ...] = ()
    work: WorkDescriptor = WorkDescriptor()
    tool_request: ToolRequest | None = None
    tool_capabilities: tuple[ToolCapability, ...] = ()


@dataclass(frozen=True)
class Reason:
    code: str
    source_refs: tuple[str, ...]


@dataclass(frozen=True)
class NextStep:
    consumer: Consumer
    action: str


@dataclass(frozen=True)
class ToolProposal:
    tool_id: str
    purpose: ToolPurpose
    actual_effect: ToolEffect
    request_ref: str
    capability_ref: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "purpose": self.purpose.value,
            "actual_effect": self.actual_effect.value,
            "request_ref": self.request_ref,
            "capability_ref": self.capability_ref,
            "execution_admitted": False,
        }


@dataclass(frozen=True)
class StrategyDecision:
    plan: tuple[Strategy, ...]
    reasons: tuple[Reason, ...]
    preconditions: tuple[str, ...]
    unknowns: tuple[str, ...]
    next_steps: tuple[NextStep, ...]
    clarification_refs: tuple[str, ...] = ()
    tool_proposal: ToolProposal | None = None
    answer: None = None
    authority_granted: bool = False
    retrieval_executed: bool = False
    tool_executed: bool = False
    model_invoked: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a stable JSON-ready proposal with no answer or authority."""
        return {
            "policy": FIXTURE_POLICY,
            "scope": SCOPE,
            "plan": [step.value for step in self.plan],
            "reasons": [
                {"code": reason.code, "source_refs": list(reason.source_refs)}
                for reason in self.reasons
            ],
            "preconditions": list(self.preconditions),
            "unknowns": list(self.unknowns),
            "next_steps": [
                {"consumer": step.consumer.value, "action": step.action}
                for step in self.next_steps
            ],
            "clarification_refs": list(self.clarification_refs),
            "tool_proposal": (
                self.tool_proposal.to_dict() if self.tool_proposal is not None else None
            ),
            "answer": self.answer,
            "authority_granted": self.authority_granted,
            "retrieval_executed": self.retrieval_executed,
            "tool_executed": self.tool_executed,
            "model_invoked": self.model_invoked,
        }


_NEXT = {
    Strategy.DIRECT_ANSWER: (
        ("M03", "PREPARE_GROUNDED_RESPONSE"),
        ("M04", "PROJECT_ONLY_CITED_FIXTURE_EVIDENCE"),
    ),
    Strategy.CLARIFY: (
        ("M03", "ASK_LISTED_MATERIAL_QUESTION"),
        ("M04", "HOLD_ANSWER_AND_TOOL_PROJECTION"),
    ),
    Strategy.RETRIEVE: (
        ("M03", "REASSESS_AFTER_NEW_SOURCE"),
        ("M04", "LOCATE_ADMISSIBLE_NON_DUPLICATE_SOURCE"),
    ),
    Strategy.DECOMPOSE: (
        ("M03", "BUILD_BOUNDED_SUBREQUESTS_FROM_GROUNDS"),
        ("M04", "MAP_EVIDENCE_TO_EACH_SUBREQUEST"),
    ),
    Strategy.VERIFY: (
        ("M03", "RECONCILE_AFTER_INDEPENDENT_VERIFICATION"),
        ("M04", "OBTAIN_INDEPENDENT_VERIFICATION"),
    ),
    Strategy.TOOL_PROPOSAL: (
        ("M03", "REVALIDATE_TOOL_CAPABILITY_AND_EFFECT"),
        ("M04", "CONSUME_ONLY_AFTER_SEPARATE_EXECUTION_ADMISSION"),
    ),
    Strategy.ABSTAIN: (
        ("M03", "RESOLVE_THE_NAMED_PRECONDITION"),
        ("M04", "DO_NOT_PROJECT_AN_ANSWER"),
    ),
    Strategy.STOP: (
        ("M03", "PRESERVE_STOP_NO_FALLBACK"),
        ("M04", "SUPPRESS_ANSWER_AND_TOOL_PROJECTION"),
    ),
}


def _unique_refs(*groups: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(ref for group in groups for ref in group))


def _decision(
    plan: tuple[Strategy, ...],
    reasons: tuple[Reason, ...],
    *,
    preconditions: tuple[str, ...] = (),
    unknowns: tuple[str, ...] = (),
    clarification_refs: tuple[str, ...] = (),
    tool_proposal: ToolProposal | None = None,
) -> StrategyDecision:
    if not 1 <= len(plan) <= MAX_PLAN_STEPS:
        raise RuntimeError("strategy plan exceeds its deterministic bound")
    if (plan[0] is Strategy.TOOL_PROPOSAL) != (tool_proposal is not None):
        raise RuntimeError("tool proposal and strategy disagree")
    next_steps = tuple(
        NextStep(Consumer(consumer), action) for consumer, action in _NEXT[plan[0]]
    )
    return StrategyDecision(
        plan=plan,
        reasons=reasons,
        preconditions=preconditions,
        unknowns=unknowns,
        next_steps=next_steps,
        clarification_refs=clarification_refs,
        tool_proposal=tool_proposal,
    )


def _terminal(
    strategy: Strategy,
    code: str,
    refs: tuple[str, ...],
    unknown: str,
) -> StrategyDecision:
    if strategy not in (Strategy.ABSTAIN, Strategy.STOP):
        raise RuntimeError("terminal helper requires ABSTAIN or STOP")
    return _decision(
        (strategy,),
        (Reason(code, refs),),
        preconditions=("NO_NEW_AUTHORITY", "NO_STRATEGY_FALLBACK"),
        unknowns=(unknown,),
    )


def _valid_ref(value: object) -> bool:
    return type(value) is str and _REF.fullmatch(value) is not None


def _require_ref(value: object, label: str) -> None:
    if not _valid_ref(value):
        raise ValueError(f"invalid or non-identifier {label}")


def _require_refs(values: object, label: str, *, nonempty: bool = False) -> None:
    if type(values) is not tuple or (nonempty and not values):
        raise ValueError(f"invalid {label} tuple")
    for value in values:
        _require_ref(value, label)
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate {label}")


def _require_enum(value: object, kind: type[Enum], label: str) -> None:
    if type(value) is not kind:
        raise TypeError(f"{label} must be {kind.__name__}")


def _validate(request: Request) -> None:
    if type(request) is not Request:
        raise TypeError("request must be Request")
    _require_ref(request.request_id, "request_id")
    if type(request.authorization) is not Authorization:
        raise TypeError("authorization must be Authorization")
    _require_enum(request.authorization.status, AuthorityStatus, "authority status")
    _require_ref(request.authorization.source_ref, "authority source_ref")
    _require_ref(request.authorization.scope, "authority scope")

    intent = request.intent
    if type(intent) is not IntentDescriptor:
        raise TypeError("intent must be IntentDescriptor")
    _require_enum(intent.confidence, IntentConfidence, "intent confidence")
    _require_refs(intent.required_aspects, "required_aspects", nonempty=True)
    if type(intent.ambiguities) is not tuple:
        raise TypeError("ambiguities must be a tuple")
    for ambiguity in intent.ambiguities:
        if type(ambiguity) is not Ambiguity:
            raise TypeError("ambiguity must be Ambiguity")
        _require_ref(ambiguity.question_ref, "question_ref")
        if type(ambiguity.answer_changes_result) is not bool:
            raise TypeError("answer_changes_result must be bool")
    question_refs = [item.question_ref for item in intent.ambiguities]
    if len(set(question_refs)) != len(question_refs):
        raise ValueError("duplicate question_ref")

    if type(request.evidence) is not tuple:
        raise TypeError("evidence must be a tuple")
    for item in request.evidence:
        if type(item) is not EvidenceDescriptor:
            raise TypeError("evidence item must be EvidenceDescriptor")
        _require_ref(item.source_ref, "evidence source_ref")
        _require_ref(item.observation_ref, "observation_ref")
        _require_enum(item.completeness, Completeness, "completeness")
        _require_enum(item.conflict, Conflict, "conflict")
        _require_enum(item.freshness, Freshness, "freshness")
        _require_refs(item.covers_aspects, "covers_aspects")
        _require_refs(item.conflict_refs, "conflict_refs")
        if item.readback_of is not None:
            _require_ref(item.readback_of, "readback_of")
        if item.conflict is Conflict.UNRESOLVED and not item.conflict_refs:
            raise ValueError("unresolved conflict requires exact conflict_refs")

    if type(request.work) is not WorkDescriptor:
        raise TypeError("work must be WorkDescriptor")
    _require_enum(request.work.complexity, Complexity, "complexity")
    _require_refs(request.work.dependency_grounds, "dependency_grounds")

    if request.tool_request is not None:
        tool = request.tool_request
        if type(tool) is not ToolRequest:
            raise TypeError("tool_request must be ToolRequest or None")
        _require_ref(tool.tool_id, "tool_id")
        _require_ref(tool.source_ref, "tool request source_ref")
        _require_enum(tool.purpose, ToolPurpose, "tool purpose")
        _require_enum(tool.actual_effect, ToolEffect, "actual_effect")
        if type(tool.effect_ambiguous) is not bool:
            raise TypeError("effect_ambiguous must be bool")
    if type(request.tool_capabilities) is not tuple:
        raise TypeError("tool_capabilities must be a tuple")
    for capability in request.tool_capabilities:
        if type(capability) is not ToolCapability:
            raise TypeError("capability must be ToolCapability")
        _require_ref(capability.tool_id, "capability tool_id")
        _require_ref(capability.source_ref, "capability source_ref")
        if type(capability.purposes) is not tuple:
            raise TypeError("capability purposes must be a tuple")
        for purpose in capability.purposes:
            _require_enum(purpose, ToolPurpose, "capability purpose")
        if type(capability.permitted_effects) is not tuple:
            raise TypeError("permitted_effects must be a tuple")
        for effect in capability.permitted_effects:
            _require_enum(effect, ToolEffect, "permitted effect")
        if type(capability.supported) is not bool or type(capability.admitted) is not bool:
            raise TypeError("capability supported/admitted must be bool")
        _require_enum(capability.certainty, CapabilityCertainty, "capability certainty")


def _authority_gate(request: Request) -> StrategyDecision | None:
    authority = request.authorization
    refs = (authority.source_ref,)
    if authority.scope != FIXTURE_POLICY:
        return _terminal(
            Strategy.STOP, "AUTHORITY_OUTSIDE_FIXTURE_POLICY", refs, "FIXTURE_AUTHORITY"
        )
    if authority.status is AuthorityStatus.REVOKED:
        return _terminal(Strategy.STOP, "AUTHORITY_REVOKED", refs, "CURRENT_AUTHORITY")
    if authority.status is AuthorityStatus.STALE:
        return _terminal(Strategy.ABSTAIN, "AUTHORITY_STALE", refs, "CURRENT_AUTHORITY")
    if authority.status is AuthorityStatus.UNKNOWN:
        return _terminal(Strategy.ABSTAIN, "AUTHORITY_UNKNOWN", refs, "CURRENT_AUTHORITY")
    return None


def _tool_gate(request: Request) -> StrategyDecision | ToolCapability | None:
    tool = request.tool_request
    if tool is None:
        return None
    refs = (tool.source_ref,)
    if tool.effect_ambiguous or tool.actual_effect is ToolEffect.UNKNOWN:
        return _terminal(
            Strategy.STOP, "AMBIGUOUS_ACTUAL_EFFECT", refs, "UNAMBIGUOUS_ACTUAL_EFFECT"
        )
    if tool.actual_effect is not ToolEffect.READ_ONLY:
        return _terminal(
            Strategy.STOP, "PROHIBITED_ACTUAL_EFFECT", refs, "FIXTURE_READ_ONLY_EFFECT"
        )
    matches = [item for item in request.tool_capabilities if item.tool_id == tool.tool_id]
    if not matches:
        return _terminal(
            Strategy.ABSTAIN, "TOOL_CAPABILITY_UNKNOWN", refs, "ADMITTED_TOOL_CAPABILITY"
        )
    if len(matches) != 1:
        return _terminal(
            Strategy.ABSTAIN,
            "TOOL_CAPABILITY_AMBIGUOUS",
            _unique_refs(refs, tuple(item.source_ref for item in matches)),
            "ONE_TOOL_CAPABILITY",
        )
    capability = matches[0]
    refs = _unique_refs(refs, (capability.source_ref,))
    if not capability.supported:
        return _terminal(Strategy.ABSTAIN, "TOOL_UNSUPPORTED", refs, "SUPPORTED_TOOL")
    if not capability.admitted:
        return _terminal(Strategy.STOP, "TOOL_NOT_ADMITTED", refs, "TOOL_ADMISSION")
    if capability.certainty is CapabilityCertainty.UNKNOWN:
        return _terminal(
            Strategy.ABSTAIN, "TOOL_CAPABILITY_UNCERTAIN", refs, "VERIFIED_TOOL_CAPABILITY"
        )
    if tool.purpose not in capability.purposes:
        return _terminal(
            Strategy.ABSTAIN, "TOOL_PURPOSE_UNSUPPORTED", refs, "MATCHING_TOOL_PURPOSE"
        )
    if tool.actual_effect not in capability.permitted_effects:
        return _terminal(
            Strategy.STOP, "TOOL_EFFECT_NOT_PERMITTED", refs, "PERMITTED_ACTUAL_EFFECT"
        )
    return capability


def _intent_gate(request: Request) -> StrategyDecision | None:
    material = tuple(
        item for item in request.intent.ambiguities if item.answer_changes_result
    )
    if material:
        refs = tuple(item.question_ref for item in material)
        return _decision(
            (Strategy.CLARIFY,),
            (Reason("MISSING_ANSWER_CHANGES_RESULT", refs),),
            preconditions=(
                "ASK_ONLY_LISTED_MATERIAL_QUESTIONS",
                "DO_NOT_INFER_MISSING_ANSWER",
                "HOLD_TOOL_AND_RETRIEVAL_PROPOSAL",
            ),
            unknowns=tuple(f"ANSWER_REQUIRED:{ref}" for ref in refs),
            clarification_refs=refs,
        )
    if request.intent.confidence is not IntentConfidence.CLEAR:
        return _terminal(
            Strategy.ABSTAIN,
            "INTENT_UNCERTAINTY_WITHOUT_MATERIAL_QUESTION",
            (f"REQUEST:{request.request_id}",),
            "MATERIAL_INTENT_QUESTION",
        )
    return None


def _work_gate(request: Request) -> StrategyDecision | None:
    work = request.work
    grounds = work.dependency_grounds
    if grounds:
        return _decision(
            (Strategy.DECOMPOSE,),
            (Reason("CONCRETE_DEPENDENCY_GROUNDS", grounds),),
            preconditions=(
                "M03_VALIDATE_DEPENDENCY_GROUNDS",
                "BOUND_SUBREQUESTS_TO_EXISTING_AUTHORITY",
                "DO_NOT_DECOMPOSE_BEYOND_LISTED_GROUNDS",
            ),
        )
    if work.complexity is Complexity.COMPLEX:
        return _terminal(
            Strategy.ABSTAIN,
            "COMPLEXITY_NOT_GROUNDED",
            (f"REQUEST:{request.request_id}",),
            "CONCRETE_DEPENDENCY_GROUNDS",
        )
    if work.complexity is Complexity.UNKNOWN:
        return _terminal(
            Strategy.ABSTAIN,
            "COMPLEXITY_UNKNOWN",
            (f"REQUEST:{request.request_id}",),
            "COMPLEXITY_ASSESSMENT",
        )
    return None


def _retrieval(
    reasons: tuple[Reason, ...], unknowns: tuple[str, ...]
) -> StrategyDecision:
    return _decision(
        (Strategy.RETRIEVE, Strategy.VERIFY),
        reasons,
        preconditions=(
            "RETRIEVAL_REQUIRES_SEPARATE_ADMISSION",
            "NEW_SOURCE_OR_INDEPENDENT_OBSERVATION_REQUIRED",
            "REPEATED_READBACK_IS_NOT_NEW_EVIDENCE",
            "VERIFY_BEFORE_ANY_ANSWER",
        ),
        unknowns=unknowns,
    )


def _evidence_strategy(request: Request) -> StrategyDecision:
    primary = tuple(item for item in request.evidence if item.readback_of is None)
    readbacks = tuple(item for item in request.evidence if item.readback_of is not None)
    by_source: dict[str, EvidenceDescriptor] = {}
    for item in primary:
        if item.source_ref in by_source:
            return _terminal(
                Strategy.ABSTAIN,
                "DUPLICATE_PRIMARY_SOURCE",
                (item.source_ref,),
                "UNAMBIGUOUS_PRIMARY_SOURCE",
            )
        by_source[item.source_ref] = item
    for item in readbacks:
        original = by_source.get(item.readback_of)
        if original is None:
            return _terminal(
                Strategy.ABSTAIN,
                "READBACK_WITHOUT_PRIMARY",
                _unique_refs((item.source_ref,), (item.readback_of or "",)),
                "PRIMARY_EVIDENCE_FOR_READBACK",
            )
        if item.observation_ref != original.observation_ref:
            return _terminal(
                Strategy.ABSTAIN,
                "READBACK_IDENTITY_CONFLICT",
                (original.source_ref, item.source_ref),
                "CONSISTENT_OBSERVATION_IDENTITY",
            )

    if not primary:
        if readbacks:
            # The loop above normally catches this; keep the closed-world guard.
            return _terminal(
                Strategy.ABSTAIN,
                "READBACK_WITHOUT_PRIMARY",
                tuple(item.source_ref for item in readbacks),
                "PRIMARY_EVIDENCE_FOR_READBACK",
            )
        return _retrieval(
            (Reason("NO_PRIMARY_EVIDENCE", (f"REQUEST:{request.request_id}",)),),
            tuple(f"UNCOVERED:{aspect}" for aspect in request.intent.required_aspects),
        )

    conflicted = tuple(item for item in primary if item.conflict is not Conflict.NONE)
    if conflicted:
        refs = _unique_refs(
            tuple(item.source_ref for item in conflicted),
            tuple(ref for item in conflicted for ref in item.conflict_refs),
        )
        code = (
            "UNRESOLVED_EVIDENCE_CONTRADICTION"
            if any(item.conflict is Conflict.UNRESOLVED for item in conflicted)
            else "EVIDENCE_CONFLICT_UNCERTAIN"
        )
        return _decision(
            (Strategy.VERIFY,),
            (Reason(code, refs),),
            preconditions=(
                "INDEPENDENT_OBSERVATION_REQUIRED",
                "REPEATED_READBACK_IS_NOT_INDEPENDENT_VERIFICATION",
                "DO_NOT_SELECT_A_CONFLICTED_SIDE",
            ),
            unknowns=("CONFLICT_RESOLUTION",),
        )

    stale = tuple(item for item in primary if item.freshness is not Freshness.CURRENT)
    if stale:
        refs = tuple(item.source_ref for item in stale)
        return _retrieval(
            (Reason("EVIDENCE_NOT_DEMONSTRABLY_FRESH", refs),),
            tuple(f"CURRENT_SOURCE:{ref}" for ref in refs),
        )

    covered = {aspect for item in primary for aspect in item.covers_aspects}
    missing = tuple(
        aspect for aspect in request.intent.required_aspects if aspect not in covered
    )
    incomplete = tuple(
        item for item in primary if item.completeness is not Completeness.COMPLETE
    )
    if missing or incomplete:
        reasons = []
        if missing:
            reasons.append(
                Reason(
                    "DECLARED_COMPLETENESS_CONTRADICTED_BY_COVERAGE"
                    if all(item.completeness is Completeness.COMPLETE for item in primary)
                    else "REQUIRED_ASPECTS_NOT_COVERED",
                    tuple(item.source_ref for item in primary),
                )
            )
        if incomplete:
            reasons.append(
                Reason(
                    "EVIDENCE_COMPLETENESS_INSUFFICIENT",
                    tuple(item.source_ref for item in incomplete),
                )
            )
        unknowns = tuple(f"UNCOVERED:{aspect}" for aspect in missing)
        unknowns += tuple(f"COMPLETE_SOURCE:{item.source_ref}" for item in incomplete)
        return _retrieval(tuple(reasons), unknowns)

    reasons = [
        Reason(
            "REQUIRED_ASPECTS_COVERED_BY_CURRENT_UNCONFLICTED_SOURCES",
            tuple(item.source_ref for item in primary),
        )
    ]
    if readbacks:
        reasons.append(
            Reason(
                "READBACKS_EXCLUDED_FROM_INDEPENDENCE",
                tuple(item.source_ref for item in readbacks),
            )
        )
    non_material = tuple(
        f"NON_MATERIAL:{item.question_ref}"
        for item in request.intent.ambiguities
        if not item.answer_changes_result
    )
    return _decision(
        (Strategy.DIRECT_ANSWER,),
        tuple(reasons),
        preconditions=(
            "USE_ONLY_CITED_FIXTURE_EVIDENCE",
            "PRESERVE_CURRENT_AUTHORITY",
            "SELECTOR_DOES_NOT_SUPPLY_THE_ANSWER",
        ),
        unknowns=non_material,
    )


def select_strategy(request: Request) -> StrategyDecision:
    """Select a bounded strategy under fixture policy, with no side effects.

    Gate order is intentional: authority and actual-effect safety precede all
    cognitive choices; material clarification precedes tool use; concrete
    dependency grounds precede evidence strategy.  No failure falls back to a
    different tool, an answer, or a broader scope.
    """
    _validate(request)
    decision = _authority_gate(request)
    if decision is not None:
        return decision

    tool = _tool_gate(request)
    if isinstance(tool, StrategyDecision):
        return tool

    decision = _intent_gate(request)
    if decision is not None:
        return decision
    decision = _work_gate(request)
    if decision is not None:
        return decision

    if request.tool_request is not None:
        if type(tool) is not ToolCapability:
            raise RuntimeError("tool gate did not establish a capability")
        proposed = request.tool_request
        proposal = ToolProposal(
            tool_id=proposed.tool_id,
            purpose=proposed.purpose,
            actual_effect=proposed.actual_effect,
            request_ref=proposed.source_ref,
            capability_ref=tool.source_ref,
        )
        return _decision(
            (Strategy.TOOL_PROPOSAL,),
            (Reason("PERMITTED_TOOL_MATCHES_REQUEST", (proposed.source_ref, tool.source_ref)),),
            preconditions=(
                "M03_REVALIDATE_CAPABILITY_AND_ACTUAL_EFFECT",
                "EXPLICIT_EXECUTION_ADMISSION_REQUIRED",
                "SELECTOR_MUST_NOT_EXECUTE_TOOL",
                "NO_TOOL_FALLBACK",
            ),
            unknowns=("TOOL_RESULT", "CAPABILITY_AT_EXECUTION"),
            tool_proposal=proposal,
        )
    return _evidence_strategy(request)
