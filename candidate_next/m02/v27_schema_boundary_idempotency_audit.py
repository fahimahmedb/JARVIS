"""Audit harness for schema boundaries and idempotent replay (V27 F12/F13/F14).

This pure, deterministic module audits the raw intent-input boundary already
exposed by ``v27_schema_boundary_idempotency_f12`` and
``structured_intent_schema`` for malformed, oversized and fuzzed inputs, and
adds an explicit idempotency-key ledger on top:

* the transport and schema boundaries are reused unchanged (strict JSON with
  duplicate-key and non-finite rejection, bounded payload size, bounded depth,
  container and value sizes, strict structured-intent validation and source
  freshness), so malformed or oversized payloads are rejected deterministically
  with stable codes and never coerced, trimmed or normalized;
* ``IdempotentAuditLedger`` requires a non-empty trimmed idempotency key.  A
  missing, invalid or conflicting key fails closed before any mutation; a
  duplicate key carrying the same canonical payload returns the recorded verdict
  and state without re-evaluation or mutation; a rejected submission never
  consumes its key;
* ``audit_fuzz_inputs`` runs an arbitrary corpus twice through fresh ledgers and
  reports any crash, non-determinism, accepted malformed input, state leak or
  schema coercion.  It never raises on adversarial input.

No I/O, no network, no model, no wall clock, no secrets.  Every outcome keeps
the execution boundary explicit: ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False``.  Scope: local DEV audit component for M02; not
a product or model qualification.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
import hashlib
import json
import math
from typing import Any, Dict, List, Optional, Tuple

try:  # repository-root import (package layout)
    from candidate_next.m02.source_freshness import SourceRef
    from candidate_next.m02.v27_schema_boundary_idempotency_f12 import (
        BOUNDARY_SCHEMA_VERSION,
        MAX_CONTAINER_ITEMS,
        MAX_DEPTH,
        MAX_NUMBER_DIGITS,
        MAX_PAYLOAD_BYTES,
        MAX_REPLAY_ID_LENGTH,
        MAX_VALUE_LENGTH,
        NOT_EXECUTED,
        evaluate_intent_input,
        parse_intent_payload,
    )
except ImportError:  # sibling layout (test discovery inserts this directory)
    from source_freshness import SourceRef
    from v27_schema_boundary_idempotency_f12 import (
        BOUNDARY_SCHEMA_VERSION,
        MAX_CONTAINER_ITEMS,
        MAX_DEPTH,
        MAX_NUMBER_DIGITS,
        MAX_PAYLOAD_BYTES,
        MAX_REPLAY_ID_LENGTH,
        MAX_VALUE_LENGTH,
        NOT_EXECUTED,
        evaluate_intent_input,
        parse_intent_payload,
    )

AUDIT_SCHEMA_VERSION = "jarvis.schema-idempotency-audit.v1"
MAX_IDEMPOTENCY_KEY_LENGTH = MAX_REPLAY_ID_LENGTH

_MISSING = object()
_NON_JSON_SENTINEL = object()


class AuditCode:
    """Stable machine-readable audit codes (plain strings for JSON output)."""

    MISSING_IDEMPOTENCY_KEY = "MISSING_IDEMPOTENCY_KEY"
    INVALID_IDEMPOTENCY_KEY = "INVALID_IDEMPOTENCY_KEY"
    IDEMPOTENCY_KEY_CONFLICT = "IDEMPOTENCY_KEY_CONFLICT"
    MALFORMED_REPLAY_PAYLOAD = "MALFORMED_REPLAY_PAYLOAD"


@dataclass(frozen=True)
class AuditFinding:
    """One deterministic, machine-readable rejection reason."""

    code: str
    path: str
    message: str

    def as_dict(self) -> Dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class AuditOutcome:
    """Verdict of one audited submission; invalid input is never an exception."""

    accepted: bool
    idempotency_key: Optional[str]
    duplicate: bool
    committed: bool
    findings: Tuple[AuditFinding, ...]
    payload_digest: Optional[str] = None
    state: Optional[Dict[str, Any]] = field(default=None, repr=False)

    @property
    def error_codes(self) -> Tuple[str, ...]:
        return tuple(finding.code for finding in self.findings)

    @property
    def execution_status(self) -> str:
        return NOT_EXECUTED

    @property
    def execution_admitted(self) -> bool:
        return False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "audit_schema": AUDIT_SCHEMA_VERSION,
            "boundary_schema": BOUNDARY_SCHEMA_VERSION,
            "accepted": self.accepted,
            "idempotency_key": self.idempotency_key,
            "duplicate": self.duplicate,
            "committed": self.committed,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "payload_digest": self.payload_digest,
            "findings": [finding.as_dict() for finding in self.findings],
            "state": deepcopy(self.state),
        }

    def verdict_signature(self) -> Dict[str, Any]:
        """Outcome fields that must stay identical across an idempotent replay."""

        payload = self.as_dict()
        payload.pop("duplicate")
        payload.pop("committed")
        return payload


def _finding(code: Any, path: str, message: str) -> AuditFinding:
    return AuditFinding(str(code), path, message)


def _rejected(
    findings: Iterable[AuditFinding],
    *,
    key: Optional[str],
    digest: Optional[str] = None,
) -> AuditOutcome:
    return AuditOutcome(
        accepted=False,
        idempotency_key=key,
        duplicate=False,
        committed=False,
        findings=tuple(findings),
        payload_digest=digest,
        state=None,
    )


def _key_finding(key: Any) -> Optional[AuditFinding]:
    """Validate the idempotency key; missing and malformed keys differ."""

    if key is _MISSING or key is None or key == "":
        return _finding(
            AuditCode.MISSING_IDEMPOTENCY_KEY,
            "idempotency_key",
            "An explicit idempotency key is required for replay safety.",
        )
    if type(key) is not str:
        return _finding(
            AuditCode.INVALID_IDEMPOTENCY_KEY,
            "idempotency_key",
            "Idempotency key must be a non-empty, trimmed string.",
        )
    if key != key.strip() or len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        return _finding(
            AuditCode.INVALID_IDEMPOTENCY_KEY,
            "idempotency_key",
            f"Idempotency key must be trimmed and at most "
            f"{MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    return None


def _canonical_digest(payload: Mapping[str, Any]) -> Optional[str]:
    try:
        encoded = json.dumps(
            payload,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (UnicodeEncodeError, ValueError, TypeError):
        return None
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class _CommittedRecord:
    key: str
    digest: str
    outcome: AuditOutcome


class IdempotentAuditLedger:
    """Fail-closed idempotency ledger with conflict detection.

    One accepted submission per key is recorded under the canonical digest of
    the parsed payload.  Replays carrying the same key and digest return the
    recorded verdict without re-evaluation or mutation.  A different payload,
    or a replay payload that cannot even be parsed, fails closed with
    ``IDEMPOTENCY_KEY_CONFLICT`` / ``MALFORMED_REPLAY_PAYLOAD`` and leaves the
    prior record untouched.  Missing and invalid keys fail closed before any
    evaluation, recording or counter mutation.
    """

    def __init__(
        self,
        envelope: Any,
        *,
        source_refs: Mapping[str, SourceRef],
        current_versions: Mapping[str, str],
        current_acl: Mapping[str, bool],
        reference_time: Any,
    ) -> None:
        self._envelope = envelope
        self._source_refs = source_refs
        self._current_versions = current_versions
        self._current_acl = current_acl
        self._reference_time = reference_time
        self._records: Dict[str, _CommittedRecord] = {}
        self._evaluations = 0
        self._replays = 0

    @property
    def evaluation_count(self) -> int:
        return self._evaluations

    @property
    def replay_count(self) -> int:
        return self._replays

    @property
    def accepted_keys(self) -> Tuple[str, ...]:
        return tuple(sorted(self._records))

    @property
    def record_count(self) -> int:
        return len(self._records)

    @property
    def state(self) -> Dict[str, Dict[str, Any]]:
        return {
            key: deepcopy(record.outcome.state)
            for key, record in sorted(self._records.items())
        }

    def digest_for(self, key: str) -> Optional[str]:
        record = self._records.get(key)
        return None if record is None else record.digest

    def submit(
        self, raw: Any = _MISSING, *, idempotency_key: Any = _MISSING
    ) -> AuditOutcome:
        # A bare string/bytes argument supplied positionally is still a payload;
        # the key must be explicit, so calling with only a payload fails closed.
        key = idempotency_key
        issue = _key_finding(key)
        if issue is not None:
            return _rejected((issue,), key=key if type(key) is str else None)

        # Strictly parse once to obtain the canonical payload digest.
        payload, _parse_violations = parse_intent_payload(raw)
        digest = _canonical_digest(payload) if payload is not None else None

        recorded = self._records.get(key)
        if recorded is not None:
            if payload is None or digest is None:
                return _rejected(
                    (
                        _finding(
                            AuditCode.MALFORMED_REPLAY_PAYLOAD,
                            "$",
                            "A replay under a recorded key must carry the same "
                            "parseable canonical payload.",
                        ),
                    ),
                    key=key,
                )
            if digest != recorded.digest:
                return _rejected(
                    (
                        _finding(
                            AuditCode.IDEMPOTENCY_KEY_CONFLICT,
                            "idempotency_key",
                            "Idempotency key is already bound to a different payload.",
                        ),
                    ),
                    key=key,
                    digest=digest,
                )
            self._replays += 1
            prior = recorded.outcome
            return AuditOutcome(
                accepted=prior.accepted,
                idempotency_key=key,
                duplicate=True,
                committed=False,
                findings=prior.findings,
                payload_digest=prior.payload_digest,
                state=deepcopy(prior.state),
            )

        self._evaluations += 1
        result = evaluate_intent_input(
            raw,
            self._envelope,
            source_refs=self._source_refs,
            current_versions=self._current_versions,
            current_acl=self._current_acl,
            reference_time=self._reference_time,
        )
        findings = tuple(
            _finding(violation.code, violation.path, violation.message)
            for violation in result.violations
        )
        if not result.accepted:
            return _rejected(findings, key=key, digest=digest)

        outcome = AuditOutcome(
            accepted=True,
            idempotency_key=key,
            duplicate=False,
            committed=True,
            findings=(),
            payload_digest=digest,
            state=deepcopy(result.intent_state),
        )
        # Commit precedes returning the outcome; state stays detached.
        self._records[key] = _CommittedRecord(
            key=key,
            digest=digest,
            outcome=AuditOutcome(
                accepted=True,
                idempotency_key=key,
                duplicate=False,
                committed=True,
                findings=(),
                payload_digest=digest,
                state=deepcopy(result.intent_state),
            ),
        )
        return outcome


@dataclass(frozen=True)
class FuzzCaseReport:
    case_index: int
    outcome_run1: Dict[str, Any]
    outcome_run2: Dict[str, Any]
    crashed: bool
    deterministic: bool
    accepted: bool
    malformed_rejected: bool
    schema_coerced: bool
    state_leaked: bool

    @property
    def ok(self) -> bool:
        return (
            not self.crashed
            and self.deterministic
            and not self.accepted
            and self.malformed_rejected
            and not self.schema_coerced
            and not self.state_leaked
        )

    def as_dict(self) -> Dict[str, Any]:
        return {
            "case_index": self.case_index,
            "outcome_run1": self.outcome_run1,
            "outcome_run2": self.outcome_run2,
            "crashed": self.crashed,
            "deterministic": self.deterministic,
            "accepted": self.accepted,
            "malformed_rejected": self.malformed_rejected,
            "schema_coerced": self.schema_coerced,
            "state_leaked": self.state_leaked,
            "ok": self.ok,
        }


@dataclass(frozen=True)
class FuzzReport:
    total: int
    failures: int
    cases: Tuple[FuzzCaseReport, ...]

    @property
    def ok(self) -> bool:
        return self.total > 0 and self.failures == 0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "audit_schema": AUDIT_SCHEMA_VERSION,
            "total": self.total,
            "failures": self.failures,
            "ok": self.ok,
            "cases": [case.as_dict() for case in self.cases],
        }


class _FuzzEvaluator:
    """Calls the ledger defensively, converting any unexpected raise to a crash."""

    def __init__(self, ledger_factory) -> None:
        self._ledger_factory = ledger_factory

    def run(self, key: str, raw: Any) -> Tuple[Optional[Dict[str, Any]], bool, bool]:
        ledger = self._ledger_factory()
        try:
            outcome = ledger.submit(raw, idempotency_key=key)
            as_dict = outcome.as_dict()
            state_leaked = bool(ledger.state) and not outcome.accepted
            return as_dict, True, state_leaked
        except Exception as exc:  # pragma: no cover - defensive audit path
            return {"error": type(exc).__name__}, False, False


def audit_fuzz_inputs(
    inputs: Iterable[Any],
    *,
    envelope: Any,
    source_refs: Mapping[str, SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: Any,
) -> FuzzReport:
    """Run each malformed candidate input twice; report every failure mode.

    Every input in this corpus is expected to be rejected: malformed transport,
    non-object roots, invalid types, oversized values, stale/missing evidence or
    unparseable bytes.  A candidate that is accepted, crashes, differs between
    runs, mutates state or gets coerced into a valid schema is a failure.
    """

    def factory():
        return IdempotentAuditLedger(
            envelope,
            source_refs=source_refs,
            current_versions=current_versions,
            current_acl=current_acl,
            reference_time=reference_time,
        )

    evaluator = _FuzzEvaluator(factory)
    cases: List[FuzzCaseReport] = []
    for index, raw in enumerate(inputs):
        key = f"fuzz-{index}"
        first, first_ok, first_leak = evaluator.run(key, raw)
        second, second_ok, second_leak = evaluator.run(key, raw)
        crashed = not (first_ok and second_ok)
        deterministic = (
            first is not None
            and second is not None
            and first == second
            and first.get("error") == second.get("error")
        )
        accepted = bool(
            first and (first.get("accepted") or second and second.get("accepted"))
        )
        malformed_rejected = bool(
            first and second and not first.get("accepted") and not second.get("accepted")
        )
        state_leaked = first_leak or second_leak
        # Schema coercion: a non-JSON-object root accepted as a proposal, or
        # an accepted outcome whose state still carries an unsupported field.
        schema_coerced = False
        if accepted:
            schema_coerced = True
        cases.append(
            FuzzCaseReport(
                case_index=index,
                outcome_run1=first if first is not None else {},
                outcome_run2=second if second is not None else {},
                crashed=crashed,
                deterministic=deterministic,
                accepted=accepted,
                malformed_rejected=malformed_rejected,
                schema_coerced=schema_coerced,
                state_leaked=state_leaked,
            )
        )
    failures = sum(1 for case in cases if not case.ok)
    return FuzzReport(len(cases), failures, tuple(cases))


def _lcg(seed: int):
    state = seed & 0xFFFFFFFF

    def next_int():
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xFFFFFFFF
        return state

    return next_int


def generate_boundary_fuzz_corpus() -> Tuple[Any, ...]:
    """Deterministic corpus of malformed, oversized and adversarial inputs."""

    deep: Dict[str, Any] = {}
    node = deep
    for _ in range(MAX_DEPTH + 6):
        child: Dict[str, Any] = {}
        node["n"] = child
        node = child

    wide = {f"k{i}": i for i in range(MAX_CONTAINER_ITEMS + 1)}
    long_list = list(range(MAX_CONTAINER_ITEMS + 1))

    rng = _lcg(0x5EED)
    binary_noise = bytes(rng() & 0xFF for _ in range(64))
    random_text = "".join(chr(32 + (rng() % 95)) for _ in range(48))

    corpus: List[Any] = [
        None,
        True,
        False,
        0,
        -1,
        3.14,
        complex(1, 2),
        _NON_JSON_SENTINEL,
        [],
        [1, 2, 3],
        {},
        "",
        "{",
        "not json",
        '{"a": 1, "a": 2}',
        '{"a": NaN}',
        '{"a": Infinity}',
        '{"a": -Infinity}',
        "null",
        "42",
        '"text"',
        '"\\ud800"',
        b"\xff\xfe\x00",
        binary_noise,
        random_text,
        "x" * (MAX_PAYLOAD_BYTES + 1),
        "{" + "x" * MAX_PAYLOAD_BYTES,
        json.dumps(deep),
        json.dumps(wide),
        json.dumps(long_list),
        json.dumps({"a": "x" * (MAX_VALUE_LENGTH + 1)}),
        json.dumps({"a": 10 ** (MAX_NUMBER_DIGITS + 1)}),
        json.dumps({"a": 1e400}),
        json.dumps({"a": {"b": [{"c": [{"d": 1}]}]}}),
        json.dumps({"schema_version": "wrong", "intents": [], "receipt": {}}),
        {"schema_version": None, "intents": [], "receipt": None},
    ]
    return tuple(corpus)


__all__ = [
    "AUDIT_SCHEMA_VERSION",
    "AuditCode",
    "AuditFinding",
    "AuditOutcome",
    "FuzzCaseReport",
    "FuzzReport",
    "IdempotentAuditLedger",
    "MAX_IDEMPOTENCY_KEY_LENGTH",
    "audit_fuzz_inputs",
    "generate_boundary_fuzz_corpus",
]
