"""M03 isolated pure fixture adapter — consumer of B53-R07-EVENT-DECISION-HANDOFF.

Scope: ``DEV_CANDIDATE_ONLY`` (negative.json of the Controller lot
``t85918682789646-m03-ba-da6ddae8bd51``).  This module consumes the *already
verified* local fixture receipt produced by R07 for the task
``B53-R07-EVENT-DECISION-HANDOFF``; it never re-runs that task.

Acceptance target (exact canonical product requirement PRODUCT:F18):
"Même changement une seule veille, non-événement zéro appel,
interruption/reprise/STOP et preuve consommée."

Consumer gap being closed (BA): "No product/runtime Q. Consume exact artifacts
and cross-platform evidence with current permissions."

Contract honoured here:

* original evidence digest preserved verbatim (``fcb030ad...`` of the receipt
  file ``controller/evidence/t85918682789646-m03-ba-da6ddae8bd51/receipt.json``
  at revision ``f133dc77...``) — never recomputed into the record;
* project/right scope preserved verbatim from the source record (and excess
  rights claims refused: no production, no native/product qualification, no
  external action, no producer replay);
* explicit unknowns: anything not demonstrated by the local fixture evidence is
  recorded as ``UNKNOWN ...``, never inferred;
* idempotent readback: repeated readback and repeated delivery of the same
  receipt change nothing and emit nothing;
* same change => exactly one veille (one downstream call); non-event => zero
  call; interruption before commit + resume => still exactly one veille;
  STOP halts consumption until an explicit resume.

Purity guarantee: this adapter is deterministic and side-effect free.  Standard
library only (``json``, ``hashlib``, ``copy``, ``dataclasses``, ``typing``), no
I/O, no network, no subprocess, no clock, no randomness, no model call, no
shared-runtime change.  It is a DEV candidate, not a product/native
qualification.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Tuple

__all__ = [
    "CANONICAL_RECEIPT_TEXT",
    "CONSUMER_ROLE",
    "ConsumptionRequest",
    "DEFAULT_REQUEST",
    "FixtureSource",
    "ORIGINAL_EVIDENCE_SHA256",
    "PRODUCER_BASE_SHA",
    "PROJECT_SCOPE",
    "SOURCE_TASK_ID",
    "VeilleConsumer",
    "WatchResult",
    "verify_artifacts",
]

# --------------------------------------------------------------------------
# Pinned identity of the verified local fixture evidence (preserved verbatim).
# --------------------------------------------------------------------------

CONSUMER_ROLE = "M03"
PROJECT_SCOPE = "JARVIS"

SOURCE_TASK_ID = "B53-R07-EVENT-DECISION-HANDOFF"
SOURCE_RECORD_PATH = "controller/evidence/t85918682789646-m03-ba-da6ddae8bd51/receipt.json"
SOURCE_REVISION = "f133dc777404acd6ca827fddc4e7d1a28b7bf9ef"

# Original evidence digest of the receipt file, preserved as published.
ORIGINAL_EVIDENCE_SHA256 = "fcb030adb57b3b233a84da1906d2ccf37dc2b34c2464281d03a47c89d888f53c"
# Producing base revision recorded inside the receipt.
PRODUCER_BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"

# Verbatim scope/rights text carried by the source record.
SOURCE_SCOPE_TEXT = "local input readiness, not product qualification"
SOURCE_SETTLEMENT = "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED"
SOURCE_CONSUMER_ACK = "PENDING M03/M02/M04/M05/R07/M06"
SOURCE_LEASE_EPOCH = "LOCAL_ISOLATED_NO_LIVE_LEASE"
SOURCE_HOST_OS_ARCH = "Darwin/x86_64"
DO_NOT_REPLAY_LOCAL = "NOT_PERFORMED_DO_NOT_REPLAY_LOCAL"

# Exact bytes of the verified local fixture receipt (single line, no trailing
# newline).  Their SHA-256 is ORIGINAL_EVIDENCE_SHA256.
CANONICAL_RECEIPT_TEXT = '''{"deps":{"B53-R07-EVENT-DECISION-HANDOFF":{"actual_launches":1,"artifact_sha256":{"B53-MAC-FIXTURE.zip":"c1fb6d697e05c7af19b75e162c04a05754931fef15d378b1915cad976e7da8ed","B53-MAC-RECEIPT.json":"3122773fec2ac955f0f9fda7023832ea506074b57a9ea96f484f153d0f54047d","B53-MAC-tests.log":"6585b2931afcc33e1342cff92c4ff4e1bfc9509027e4f487634d97b83d25c3ae","DEPENDENCY-PINS.sha256":"acc6b8d1641ba85f0f8800adb76709281979775ea920da2fee7a0b4cad0d53cb","README.md":"1a977ece8c9ea4313e2016042ab9561c804d97f9f1544c962cc0a28c492e11c0","candidate_next/m02/verified_fact_projection.py":"99831c0ff72e3a08a6aaed3b44d0f7eb43d5c5dbb017d2ec9efcb00e84327751","candidate_next/m03/event_projection.py":"12a06250959346476d4efcf5e3cf692273c540a63497b3118f51ee7c0c097d39","candidate_next/m04/calculation_adapter.py":"781bd6e0d7222f3e791218fb00c989df6246da14b44239f974ea35c434706ae9","candidate_next/m04/document_projection.py":"0976986adc63a7919df972caf116f4b8d583b674a36831befbbe6e33d17b6755","candidate_next/m05/mobile_read_adapter.py":"010734d5e70ec9664407f001397ac9b234114dd0a6cb2928df8cdd3159dc7e20","candidate_next/r07/cross_role_schema_contract.py":"67c4495f8758cc29a369904fdd580b78a483254386a99805e90a57adf94ceec3","candidate_next/r07/event_decision_handoff.py":"55eb50614bcfe6fd838f7a43842bdf5560229407feed5efe21f262ecce05ca54","candidate_next/r07/test_event_decision_handoff.py":"3e837cccb3d39580fb765da828aaab8c59ed5f5e2a31b84f0fd3b0d61f17bf00"},"base_sha":"61ce3728c34bafa7499c798ceb2b5c31b3e5e39d","consumer_ack":"PENDING M03/M02/M04/M05/R07/M06","do_not_replay_local":true,"host_os_arch":"Darwin/x86_64","lease_epoch":"LOCAL_ISOLATED_NO_LIVE_LEASE","log_sha256":"6585b2931afcc33e1342cff92c4ff4e1bfc9509027e4f487634d97b83d25c3ae","model_calls":0,"oracle_negative":"stale/unknown/duplicate/source/rights/material/tampered proposal denied","oracle_nominal":"B25 event→B36 sealed decision→mobile proposal, no recomposition","rc":0,"runtime_versions":"3.13.7","settlement":"DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED","spend_usd":0,"task_id":"B53-R07-EVENT-DECISION-HANDOFF","test_count":12}},"scope":"local input readiness, not product qualification"}'''

# --------------------------------------------------------------------------
# Rights preserved from the source record.  Anything outside this set is an
# excess claim and is refused (project/right scope preservation).
# --------------------------------------------------------------------------

GRANTED_RIGHTS = frozenset(
    {
        "read_local_fixture_receipt",
        "consume_verified_local_receipt",
        "emit_dev_veille",
    }
)
PROHIBITED_RIGHTS = frozenset(
    {
        "production",
        "native_qualification",
        "product_qualification",
        "external_action",
        "paid_service",
        "producer_replay",
        "shared_runtime_change",
    }
)
ALLOWED_CLAIM = "dev_candidate_fixture_consumption"

# --------------------------------------------------------------------------
# Status vocabulary.  Every refusal is explicit; nothing is inferred.
# --------------------------------------------------------------------------

CONSUMED = "CONSUMED_ONCE_ONE_VEILLE"
DUPLICATE_NO_OP = "DUPLICATE_RECEIPT_NO_OP_IDEMPOTENT"
NO_EVENT = "NO_EVENT_ZERO_CALL"
SOURCE_MISSING = "SOURCE_MISSING"
SOURCE_REVOKED = "SOURCE_REVOKED"
SOURCE_STALE = "SOURCE_STALE"
SOURCE_INVALID = "SOURCE_INVALID"
TASK_OUT_OF_SCOPE = "TASK_OUT_OF_SCOPE"
EVIDENCE_TAMPERED = "EVIDENCE_TAMPERED"
EVIDENCE_DIGEST_UNKNOWN = "EVIDENCE_DIGEST_UNKNOWN"
ARTIFACT_TAMPERED = "ARTIFACT_TAMPERED"
ARTIFACT_UNDECLARED = "ARTIFACT_UNDECLARED"
SCOPE_EXCEEDED = "SCOPE_EXCEEDED"
STOPPED = "STOP_PERSISTS_UNTIL_RESUME"
INTERRUPTED = "INTERRUPTED_BEFORE_COMMIT"
IDEMPOTENT_READBACK = "IDEMPOTENT_READBACK"
UNKNOWN_CHANGE = "UNKNOWN_CHANGE"

# Source liveness states presented by the publisher.
STATE_CURRENT = "CURRENT"
STATE_REVOKED = "REVOKED"
STATE_SUPERSEDED = "SUPERSEDED"

# Artifact verification verdicts.
ARTIFACT_VERIFIED = "VERIFIED_AGAINST_PRESERVED_DIGEST"
ARTIFACT_UNKNOWN = "UNKNOWN_NOT_AVAILABLE_UNDER_CURRENT_PERMISSIONS"
ARTIFACT_TAMPERED_MARK = "TAMPERED_DIGEST_MISMATCH"
ARTIFACT_UNDECLARED_MARK = "REFUSED_UNDECLARED_ARTIFACT"

INTERRUPT_PRE_COMMIT = "PRE_COMMIT"

_REFUSED = frozenset(
    {
        SOURCE_MISSING,
        SOURCE_REVOKED,
        SOURCE_STALE,
        SOURCE_INVALID,
        TASK_OUT_OF_SCOPE,
        EVIDENCE_TAMPERED,
        EVIDENCE_DIGEST_UNKNOWN,
        ARTIFACT_TAMPERED,
        ARTIFACT_UNDECLARED,
        SCOPE_EXCEEDED,
    }
)

_HEX = set("0123456789abcdef")

_REQUIRED_SCALARS = (
    ("actual_launches", int),
    ("base_sha", str),
    ("consumer_ack", str),
    ("do_not_replay_local", bool),
    ("host_os_arch", str),
    ("lease_epoch", str),
    ("log_sha256", str),
    ("model_calls", int),
    ("oracle_negative", str),
    ("oracle_nominal", str),
    ("rc", int),
    ("runtime_versions", str),
    ("settlement", str),
    ("task_id", str),
    ("test_count", int),
)


def _is_hex(value: Any, length: int) -> bool:
    return isinstance(value, str) and len(value) == length and set(value) <= _HEX


def digest_of(text: str) -> str:
    """SHA-256 of exact UTF-8 bytes of ``text`` (the evidence digest)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def change_id_for(task_id: str, evidence_sha256: str) -> str:
    """Identity of a change: the task bound to *its* evidence digest."""
    return "%s@%s" % (task_id, evidence_sha256)


def canonical_change_id() -> str:
    return change_id_for(SOURCE_TASK_ID, ORIGINAL_EVIDENCE_SHA256)


def verify_artifacts(
    declared: Mapping[str, str], supplied: Mapping[str, bytes]
) -> Tuple[Dict[str, str], Optional[Tuple[str, str]]]:
    """Pure artifact check against the *preserved* digests.

    Returns ``(statuses, refusal)`` where ``statuses`` maps every declared
    artifact to an explicit verdict and ``refusal`` is ``None`` or
    ``(status, reason)``.  Artifacts whose bytes are not available under the
    current permissions are recorded as explicit ``UNKNOWN``, never as verified.
    """
    statuses: Dict[str, str] = {}
    refusal: Optional[Tuple[str, str]] = None
    for name in sorted(declared):
        if name not in supplied or supplied[name] is None:
            statuses[name] = ARTIFACT_UNKNOWN
            continue
        actual = hashlib.sha256(supplied[name]).hexdigest()
        if actual == declared[name]:
            statuses[name] = ARTIFACT_VERIFIED
        else:
            statuses[name] = ARTIFACT_TAMPERED_MARK
            if refusal is None:
                refusal = (ARTIFACT_TAMPERED, "ARTIFACT_DIGEST_MISMATCH:%s" % name)
    for name in sorted(supplied):
        if name not in declared:
            statuses[name] = ARTIFACT_UNDECLARED_MARK
            if refusal is None:
                refusal = (ARTIFACT_UNDECLARED, "ARTIFACT_NOT_IN_PRESERVED_DIGEST_MAP:%s" % name)
    return statuses, refusal


def explicit_unknowns_for(
    artifact_statuses: Mapping[str, str], payload: Mapping[str, Any]
) -> Dict[str, str]:
    """Explicit unknowns: what the local fixture evidence does *not* prove."""
    unknowns = {
        "live_lease_state": (
            "UNKNOWN (%s recorded; no live lease observed by this consumer)"
            % payload.get("lease_epoch", SOURCE_LEASE_EPOCH)
        ),
        "product_qualification": (
            "UNKNOWN (settlement %s; not qualified by this evidence)"
            % payload.get("settlement", SOURCE_SETTLEMENT)
        ),
        "native_qualification_on_consumer_host": (
            "UNKNOWN (evidence produced on %s; consumed as cross-platform record, never re-executed)"
            % payload.get("host_os_arch", SOURCE_HOST_OS_ARCH)
        ),
        "other_consumers_ack": (
            "UNKNOWN (consumer_ack %s)" % payload.get("consumer_ack", SOURCE_CONSUMER_ACK)
        ),
    }
    unavailable = sorted(
        name for name, status in artifact_statuses.items() if status == ARTIFACT_UNKNOWN
    )
    if unavailable:
        unknowns["artifact_bytes"] = (
            "UNKNOWN (not supplied under current permissions: %s)" % ", ".join(unavailable)
        )
    else:
        unknowns["artifact_bytes"] = "UNKNOWN (no artifact byte supplied; digests preserved only)"
    return unknowns


@dataclasses.dataclass(frozen=True)
class ConsumptionRequest:
    """Project/right scope of the consumption attempt."""

    project: str = PROJECT_SCOPE
    rights: FrozenSet[str] = GRANTED_RIGHTS
    claim: str = ALLOWED_CLAIM


DEFAULT_REQUEST = ConsumptionRequest()


@dataclasses.dataclass(frozen=True)
class FixtureSource:
    """A presented receipt source (pure data, no I/O).

    ``receipt_text`` is ``None`` when the source is unavailable (missing).
    ``declared_evidence_sha256`` is the digest published with the record; an
    absent declaration is an explicit unknown and is refused, not waived.
    ``state`` is the publisher's liveness statement for the record.
    ``artifacts`` optionally carries artifact bytes for digest verification.
    """

    receipt_text: Optional[str] = None
    declared_evidence_sha256: Optional[str] = None
    state: str = STATE_CURRENT
    artifacts: Mapping[str, bytes] = dataclasses.field(default_factory=dict)

    @classmethod
    def missing(cls) -> "FixtureSource":
        """The source that should be there but is unavailable."""
        return cls()

    @classmethod
    def canonical(cls, artifacts: Optional[Mapping[str, bytes]] = None) -> "FixtureSource":
        """The exact verified local fixture receipt for B53-R07-EVENT-DECISION-HANDOFF."""
        return cls(
            receipt_text=CANONICAL_RECEIPT_TEXT,
            declared_evidence_sha256=ORIGINAL_EVIDENCE_SHA256,
            state=STATE_CURRENT,
            artifacts=dict(artifacts or {}),
        )


@dataclasses.dataclass(frozen=True)
class WatchResult:
    """Outcome of one veille tick; ``veille_events`` == ``downstream_calls``."""

    status: str
    reason: str
    change_id: Optional[str] = None
    veille_events: int = 0
    downstream_calls: int = 0
    proof: Optional[Dict[str, Any]] = None
    explicit_unknowns: Tuple[Tuple[str, str], ...] = ()

    def unknowns(self) -> Dict[str, str]:
        return dict(self.explicit_unknowns)


@dataclasses.dataclass(frozen=True)
class _Assessment:
    status: str
    reason: str
    payload: Optional[Dict[str, Any]] = None
    artifact_statuses: Optional[Dict[str, str]] = None
    explicit_unknowns: Tuple[Tuple[str, str], ...] = ()

    @property
    def refused(self) -> bool:
        return self.status in _REFUSED


def _check_request(request: ConsumptionRequest) -> Optional[Tuple[str, str]]:
    if request.project != PROJECT_SCOPE:
        return (SCOPE_EXCEEDED, "PROJECT_SCOPE_EXCEEDED:%s" % request.project)
    excess = sorted(set(request.rights) - set(GRANTED_RIGHTS))
    if excess:
        return (SCOPE_EXCEEDED, "RIGHTS_EXCEEDED:%s" % ",".join(excess))
    missing = sorted(set(GRANTED_RIGHTS) - set(request.rights))
    if missing:
        return (SCOPE_EXCEEDED, "RIGHTS_INCOMPLETE_FOR_CONSUMPTION:%s" % ",".join(missing))
    if request.claim != ALLOWED_CLAIM:
        return (SCOPE_EXCEEDED, "CLAIM_NOT_ADMITTED:%s" % request.claim)
    return None


def _validate_record(payload: Any) -> Optional[str]:
    """Structural validation of the record; returns a reason when invalid."""
    if not isinstance(payload, dict):
        return "RECORD_NOT_AN_OBJECT"
    if not isinstance(payload.get("scope"), str):
        return "SCOPE_MISSING"
    deps = payload.get("deps")
    if not isinstance(deps, dict) or len(deps) != 1:
        return "DEPS_MUST_HOLD_EXACTLY_ONE_TASK"
    task_id, entry = next(iter(deps.items()))
    if not isinstance(entry, dict):
        return "DEP_ENTRY_NOT_AN_OBJECT"
    if entry.get("task_id") != task_id:
        return "DEP_KEY_TASK_MISMATCH"
    for field, kind in _REQUIRED_SCALARS:
        value = entry.get(field)
        if isinstance(value, bool) and kind is not bool:
            return "FIELD_TYPE_MISMATCH:%s" % field
        if not isinstance(value, kind):
            return "FIELD_MISSING_OR_MISTYPED:%s" % field
    if not _is_hex(entry.get("base_sha"), 40):
        return "BASE_SHA_MALFORMED"
    if not _is_hex(entry.get("log_sha256"), 64):
        return "LOG_SHA_MALFORMED"
    artifacts = entry.get("artifact_sha256")
    if not isinstance(artifacts, dict) or not artifacts:
        return "ARTIFACT_DIGEST_MAP_MISSING"
    for name, value in artifacts.items():
        if not isinstance(name, str) or not _is_hex(value, 64):
            return "ARTIFACT_DIGEST_MALFORMED:%s" % name
    if artifacts.get("B53-MAC-tests.log") != entry.get("log_sha256"):
        return "LOG_SHA_NOT_BOUND_TO_TESTS_LOG_ARTIFACT"
    return None


def assess_source(
    source: FixtureSource, request: ConsumptionRequest = DEFAULT_REQUEST
) -> _Assessment:
    """Pure admission pipeline: rights -> presence -> integrity -> liveness -> scope -> artifacts."""
    excess = _check_request(request)
    if excess is not None:
        return _Assessment(excess[0], excess[1])

    if source.receipt_text is None or source.receipt_text == "":
        return _Assessment(
            SOURCE_MISSING,
            "SOURCE_RECEIPT_UNAVAILABLE",
            explicit_unknowns=(("source_content", "UNKNOWN (receipt unavailable)"),),
        )

    if source.declared_evidence_sha256 is None or source.declared_evidence_sha256 == "":
        return _Assessment(
            EVIDENCE_DIGEST_UNKNOWN,
            "DECLARED_EVIDENCE_DIGEST_UNKNOWN_NOT_WAIVED",
            explicit_unknowns=(
                ("evidence_digest", "UNKNOWN (not declared by publisher; refused, not waived)"),
            ),
        )

    actual_digest = digest_of(source.receipt_text)
    if actual_digest != source.declared_evidence_sha256:
        return _Assessment(
            EVIDENCE_TAMPERED,
            "DECLARED_DIGEST_DIFFERS_FROM_ACTUAL_BYTES:%s" % actual_digest,
        )

    if source.state == STATE_REVOKED:
        return _Assessment(SOURCE_REVOKED, "SOURCE_RIGHTS_REVOKED_BY_PUBLISHER")

    parse_error: Optional[Exception] = None
    try:
        payload = json.loads(source.receipt_text)
    except Exception as exc:  # noqa: BLE001 - any parse failure is an explicit refusal
        payload = None
        parse_error = exc
    if parse_error is not None:
        return _Assessment(SOURCE_INVALID, "RECORD_UNPARSEABLE:%s" % type(parse_error).__name__)

    invalid = _validate_record(payload)
    if invalid is not None:
        return _Assessment(SOURCE_INVALID, invalid)

    task_id = payload["deps"].__iter__().__next__()
    if task_id != SOURCE_TASK_ID:
        return _Assessment(TASK_OUT_OF_SCOPE, "TASK_OUT_OF_CONSUMER_SCOPE:%s" % task_id)

    entry = payload["deps"][task_id]
    stale = source.state == STATE_SUPERSEDED
    stale_reason = "SUPERSEDED_BY_PUBLISHER"
    if source.declared_evidence_sha256 != ORIGINAL_EVIDENCE_SHA256:
        stale = True
        stale_reason = "NOT_THE_VERIFIED_RECORD:%s" % source.declared_evidence_sha256
    elif entry["base_sha"] != PRODUCER_BASE_SHA:
        stale = True
        stale_reason = "PRODUCER_BASE_SHA_DRIFT:%s" % entry["base_sha"]
    if stale:
        return _Assessment(SOURCE_STALE, stale_reason)

    artifact_statuses, refusal = verify_artifacts(entry["artifact_sha256"], source.artifacts)
    if refusal is not None:
        return _Assessment(refusal[0], refusal[1], artifact_statuses=artifact_statuses)

    unknowns = explicit_unknowns_for(artifact_statuses, entry)
    return _Assessment(
        CONSUMED,
        "ADMITTED_VERIFIED_LOCAL_FIXTURE_RECEIPT",
        payload=payload,
        artifact_statuses=artifact_statuses,
        explicit_unknowns=tuple(sorted(unknowns.items())),
    )


def build_proof(
    payload: Mapping[str, Any],
    artifact_statuses: Mapping[str, str],
    request: ConsumptionRequest = DEFAULT_REQUEST,
) -> Dict[str, Any]:
    """Consumed proof: original evidence digest and scope preserved verbatim."""
    task_id = next(iter(payload["deps"]))
    entry = payload["deps"][task_id]
    change_id = change_id_for(task_id, ORIGINAL_EVIDENCE_SHA256)
    unknowns = explicit_unknowns_for(artifact_statuses, entry)
    return {
        "proof_id": "%s-CONSUMED::%s" % (CONSUMER_ROLE, change_id),
        "consumer_role": CONSUMER_ROLE,
        "consumer_project_scope": request.project,
        "consumer_rights": tuple(sorted(request.rights)),
        "consumer_claim": request.claim,
        "source_record_path": SOURCE_RECORD_PATH,
        "source_revision": SOURCE_REVISION,
        "source_task_id": task_id,
        "change_id": change_id,
        # --- preserved verbatim from the verified local fixture evidence ---
        "original_evidence_sha256": ORIGINAL_EVIDENCE_SHA256,
        "evidence_digest_preserved": True,
        "producer_base_sha": entry["base_sha"],
        "artifact_sha256": dict(entry["artifact_sha256"]),
        "source_scope_text": payload["scope"],
        "source_settlement": entry["settlement"],
        "source_consumer_ack": entry["consumer_ack"],
        "source_lease_epoch": entry["lease_epoch"],
        "source_host_os_arch": entry["host_os_arch"],
        "source_runtime_versions": entry["runtime_versions"],
        "source_model_calls": entry["model_calls"],
        "source_spend_usd": entry["spend_usd"],
        "source_test_count": entry["test_count"],
        "source_actual_launches": entry["actual_launches"],
        "source_rc": entry["rc"],
        "source_log_sha256": entry["log_sha256"],
        "source_do_not_replay_local": entry["do_not_replay_local"],
        "source_oracle_nominal": entry["oracle_nominal"],
        "source_oracle_negative": entry["oracle_negative"],
        # --- consumer statements (never upgrades the preserved claims) -----
        "artifact_verification": dict(artifact_statuses),
        "producer_replay": DO_NOT_REPLAY_LOCAL,
        "qualification_claims": (),
        "external_actions_performed": (),
        "explicit_unknowns": unknowns,
        "veille_events": 1,
        "consumed_once": True,
    }


class VeilleConsumer:
    """Isolated consumer state machine (pure, in-memory, deterministic).

    PRODUCT:F18 semantics:
      * same change => exactly one veille (one downstream call) whatever the
        number of duplicate deliveries;
      * non-event tick => zero call;
      * interruption before commit + resume => still exactly one veille;
      * STOP persists until an explicit resume;
      * the consumed proof is readable back idempotently.
    """

    def __init__(self, consumer_role: str = CONSUMER_ROLE) -> None:
        self._role = consumer_role
        self._proofs: Dict[str, Dict[str, Any]] = {}
        self._veille_log: List[Dict[str, Any]] = []
        self._downstream_calls = 0
        self._stopped = False

    # -- lifecycle ---------------------------------------------------------

    def stop(self) -> Dict[str, Any]:
        """STOP: persists, revokes further consumption until resume."""
        self._stopped = True
        return self.stats()

    def resume(self) -> Dict[str, Any]:
        """Explicit resume (owner/gate); consumed proofs stay idempotent."""
        self._stopped = False
        return self.stats()

    @property
    def stopped(self) -> bool:
        return self._stopped

    # -- veille ------------------------------------------------------------

    def consume(
        self,
        source: Optional[FixtureSource] = None,
        request: ConsumptionRequest = DEFAULT_REQUEST,
        interrupt: Optional[str] = None,
    ) -> WatchResult:
        """One veille tick.  ``source=None`` is a non-event tick (zero call)."""
        if interrupt not in (None, INTERRUPT_PRE_COMMIT):
            raise ValueError("unsupported interruption model: %r" % (interrupt,))

        if source is None:
            return WatchResult(
                status=NO_EVENT,
                reason="NON_EVENT_ZERO_CALL",
                explicit_unknowns=(("event", "UNKNOWN (no change observed this tick)"),),
            )

        if self._stopped:
            return WatchResult(
                status=STOPPED,
                reason="STOP_PERSISTS_UNTIL_EXPLICIT_RESUME",
                explicit_unknowns=(("consumption", "UNKNOWN (STOP active; not attempted)"),),
            )

        outcome = assess_source(source, request)
        if outcome.refused:
            return WatchResult(
                status=outcome.status,
                reason=outcome.reason,
                explicit_unknowns=outcome.explicit_unknowns,
            )

        payload = outcome.payload
        task_id = next(iter(payload["deps"]))
        change_id = change_id_for(task_id, ORIGINAL_EVIDENCE_SHA256)

        if change_id in self._proofs:
            return WatchResult(
                status=DUPLICATE_NO_OP,
                reason="SAME_CHANGE_ALREADY_ALERTED_ONCE_NO_SECOND_VEILLE",
                change_id=change_id,
                veille_events=0,
                downstream_calls=0,
                proof=copy.deepcopy(self._proofs[change_id]),
                explicit_unknowns=outcome.explicit_unknowns,
            )

        if interrupt == INTERRUPT_PRE_COMMIT:
            return WatchResult(
                status=INTERRUPTED,
                reason="INTERRUPTED_BEFORE_COMMIT_NOTHING_EMITTED_RESUME_REQUIRED",
                change_id=change_id,
                veille_events=0,
                downstream_calls=0,
                explicit_unknowns=outcome.explicit_unknowns,
            )

        proof = build_proof(payload, outcome.artifact_statuses or {}, request)
        proof["consumer_role"] = self._role
        self._proofs[change_id] = proof
        self._veille_log.append(
            {"sequence": len(self._veille_log) + 1, "change_id": change_id, "event": "ONE_VEILLE"}
        )
        self._downstream_calls += 1
        return WatchResult(
            status=CONSUMED,
            reason="NEW_CHANGE_ALERTED_EXACTLY_ONCE",
            change_id=change_id,
            veille_events=1,
            downstream_calls=1,
            proof=copy.deepcopy(proof),
            explicit_unknowns=outcome.explicit_unknowns,
        )

    # -- readback ----------------------------------------------------------

    def readback(self, change_id: Optional[str] = None) -> Dict[str, Any]:
        """Idempotent readback: pure, zero call, isolated copies out."""
        if change_id is None:
            status = IDEMPOTENT_READBACK
            proofs = tuple(copy.deepcopy(self._proofs[key]) for key in self._proofs)
        elif change_id in self._proofs:
            status = IDEMPOTENT_READBACK
            proofs = (copy.deepcopy(self._proofs[change_id]),)
        else:
            status = UNKNOWN_CHANGE
            proofs = ()
        return {
            "status": status,
            "consumer_role": self._role,
            "change_id": change_id,
            "consumed": proofs,
            "veille_events_total": len(self._veille_log),
            "downstream_calls_total": self._downstream_calls,
            "stopped": self._stopped,
        }

    def stats(self) -> Dict[str, Any]:
        return {
            "consumer_role": self._role,
            "consumed_changes": tuple(sorted(self._proofs)),
            "consumed_proofs": len(self._proofs),
            "veille_events_total": len(self._veille_log),
            "downstream_calls_total": self._downstream_calls,
            "veille_log": tuple(copy.deepcopy(self._veille_log)),
            "stopped": self._stopped,
        }
