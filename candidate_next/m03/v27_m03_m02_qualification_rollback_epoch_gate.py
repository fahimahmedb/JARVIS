"""M02/M03 qualification receipt bound to the current M01 rollback epoch.

Modelled caller boundary: ``deploy/conversation/chat.py::handle_turn`` -- the
turn-admission step of the real conversation caller.  Like the real
``submit()`` it validates 32-hex ``cid``/``tid`` identifiers and a bounded
question, acknowledges a lost-ack resend of an already-admitted turn with the
original receipt, and refuses a reused turn id carrying different input
("Identifiant déjà utilisé").

The caller admits a turn only through an M02/M03 qualification receipt that
presents two observed interfaces -- the M02 grounding qualification SHA and the
M03 qualification SHA -- plus the M01 rollback epoch the qualification was
issued at.  The receipt is bound to the CURRENT M01 rollback manifest epoch,
read strictly from the caller-supplied manifest:

* ``receipt.rollback_epoch == current manifest epoch`` admits the turn and
  emits exactly one integration receipt binding cid, tid, question digest, both
  observed qualification SHAs, the epoch and the qualification receipt digest;
* an older epoch is STALE and the caller refuses: after an M01 rollback the
  previous M02/M03 qualification no longer covers new turns, even though both
  observed SHAs still match;
* a newer epoch is ahead of the caller's manifest and is refused too (equality
  is the binding; the caller never extrapolates);
* a missing ``rollback_epoch`` is refused with a dedicated reason and is never
  defaulted to the current manifest epoch -- a correctly re-signed receipt
  without the field is still refused.

Every refusal is a receipt: the decision records both observed interfaces
(observed M02 grounding qualification SHA, observed M03 qualification receipt
epoch) plus the current M01 rollback epoch, so a cockpit can show exactly what
the caller saw.  Refusals leave the admission ledger unchanged, and the ledger
is only written after the full gate has accepted (one assignment per admission).

Regression baseline: :class:`NaiveInterfaceShaCaller` reproduces the pre-change
caller that compared only the two qualification SHAs and ignored the receipt's
rollback epoch entirely (a missing epoch was ignored as well).  It exists so
the stale-epoch regression test fails against it and passes against the gated
caller; it is never a supported path.

Acceptance mapping (PRODUCT:F19):

* stale rollback epoch refused by the caller --
  :meth:`QualificationRollbackEpochCaller.handle_turn` returns ``REFUSED`` with
  ``STALE_QUALIFICATION_ROLLBACK_EPOCH`` and emits no integration receipt;
* the refusal receipt records both observed interfaces plus the current M01
  rollback epoch (``observed_m02_grounding_qualification_sha256``,
  ``observed_m03_qualification_receipt_epoch``, ``m01_rollback_epoch``);
* qualified integration at the current rollback epoch still succeeds and emits
  one receipt (``ACCEPTED`` + ``integration_receipt``, one admission in the
  ledger, lost-ack resend acknowledged without a second receipt);
* matching M02/M03 SHAs with a stale epoch are not accepted;
* a missing ``rollback_epoch`` is refused, never defaulted to the current
  epoch;
* :func:`stale_epoch_regression_probe` measures baseline-vs-gate on the same
  inputs.

Pure stdlib Python.  No wall clock, network, model call, subprocess,
filesystem write, production mutation, secret, or product-qualification claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import hashlib
import hmac
import json
import re
from typing import Any

SOURCE_REFS = ("PRODUCT:F19",)

M01_MANIFEST_SCHEMA = "JARVIS-M01-ROLLBACK-MANIFEST/1"
QUALIFICATION_RECEIPT_SCHEMA = "JARVIS-M02-M03-QUALIFICATION-RECEIPT/1"
INTEGRATION_RECEIPT_SCHEMA = "JARVIS-M02-M03-QUALIFIED-INTEGRATION-RECEIPT/1"
DECISION_SCHEMA = "JARVIS-M03-QUALIFICATION-ROLLBACK-EPOCH-DECISION/1"
REGRESSION_PROBE_SCHEMA = "JARVIS-M03-ROLLBACK-EPOCH-REGRESSION-PROBE/1"

ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"

MAX_QUESTION_BYTES = 6000  # deploy/conversation/chat.py submit()

MANIFEST_FIELDS = frozenset({"schema", "rollback_epoch", "manifest_sha256"})
# ``rollback_epoch`` is a required semantic field validated separately so a
# missing epoch gets its own refusal reason instead of a shape error.
RECEIPT_BASE_FIELDS = frozenset(
    {
        "schema",
        "m02_grounding_qualification_sha256",
        "m03_qualification_sha256",
        "receipt_sha256",
    }
)
TURN_FIELDS = frozenset({"cid", "tid", "question"})
INTEGRATION_FIELDS = frozenset(
    {
        "schema",
        "cid",
        "tid",
        "question_sha256",
        "m02_grounding_qualification_sha256",
        "m03_qualification_sha256",
        "rollback_epoch",
        "qualification_receipt_sha256",
        "receipt_sha256",
    }
)
DECISION_FIELDS = frozenset(
    {
        "schema",
        "source_refs",
        "verdict",
        "accepted",
        "refused",
        "reason",
        "cid",
        "tid",
        "m01_rollback_epoch",
        "observed_m02_grounding_qualification_sha256",
        "observed_m03_qualification_sha256",
        "observed_m03_qualification_receipt_epoch",
        "observed_qualification_receipt_sha256",
        "integration_receipt",
        "decision_sha256",
    }
)

# Stable refusal reasons.
REASON_NONE = "M02_M03_QUALIFIED_AT_CURRENT_ROLLBACK_EPOCH"
REASON_TURN_INVALID = "M03_TURN_INVALID"
REASON_MANIFEST_INVALID = "M01_ROLLBACK_MANIFEST_INVALID"
REASON_MISSING_M01_ROLLBACK_EPOCH = "MISSING_M01_ROLLBACK_MANIFEST_EPOCH"
REASON_INVALID_M01_ROLLBACK_EPOCH = "INVALID_M01_ROLLBACK_MANIFEST_EPOCH"
REASON_MANIFEST_DIGEST_MISMATCH = "M01_ROLLBACK_MANIFEST_DIGEST_MISMATCH"
REASON_CALLER_INTERFACE_INVALID = "CALLER_INTERFACE_INVALID"
REASON_RECEIPT_INVALID = "QUALIFICATION_RECEIPT_INVALID"
REASON_RECEIPT_DIGEST_MISMATCH = "QUALIFICATION_RECEIPT_DIGEST_MISMATCH"
REASON_MISSING_ROLLBACK_EPOCH = "MISSING_QUALIFICATION_ROLLBACK_EPOCH"
REASON_INVALID_ROLLBACK_EPOCH = "INVALID_QUALIFICATION_ROLLBACK_EPOCH"
REASON_M02_INTERFACE_MISMATCH = "M02_GROUNDING_QUALIFICATION_SHA_MISMATCH"
REASON_M03_INTERFACE_MISMATCH = "M03_QUALIFICATION_SHA_MISMATCH"
REASON_STALE_ROLLBACK_EPOCH = "STALE_QUALIFICATION_ROLLBACK_EPOCH"
REASON_ROLLBACK_EPOCH_AHEAD = "QUALIFICATION_ROLLBACK_EPOCH_AHEAD_OF_MANIFEST"
REASON_TURN_REPLAY_CONFLICT = "TURN_REPLAY_CONFLICT"

_ID_RE = re.compile(r"[a-f0-9]{32}")
_HEX64_RE = re.compile(r"[a-f0-9]{64}")


# ------------------------------------------------------------- primitives --
def canonical_json(value: Any) -> str:
    """Byte-stable JSON, rejecting NaN and non-JSON values."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _value_sha256(value: Any) -> str:
    return sha256_hex(canonical_json(value).encode("utf-8"))


def question_sha256(question: str) -> str:
    """SHA-256 over the exact question text bytes (chat.py ``sha``)."""
    return sha256_hex(question.encode("utf-8"))


def _plain_mapping(value: Any) -> dict | None:
    if not isinstance(value, Mapping):
        return None
    try:
        result = dict(value)
    except (TypeError, ValueError, RuntimeError):
        return None
    if any(type(key) is not str for key in result):
        return None
    return result


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and _HEX64_RE.fullmatch(value) is not None


def _valid_epoch(value: Any) -> bool:
    """A rollback epoch is a plain non-negative int; bool is not an int here."""
    return type(value) is int and value >= 0


# ------------------------------------------------- M01 rollback manifest --
def manifest_digest(rollback_epoch: int) -> str:
    """Digest of the M01 rollback manifest content (schema + epoch)."""
    return _value_sha256(
        {"schema": M01_MANIFEST_SCHEMA, "rollback_epoch": rollback_epoch}
    )


def make_m01_rollback_manifest(rollback_epoch: int) -> dict:
    """Build the caller-side view of the current M01 rollback manifest."""
    if not _valid_epoch(rollback_epoch):
        raise ValueError("rollback_epoch must be a non-negative integer")
    return {
        "schema": M01_MANIFEST_SCHEMA,
        "rollback_epoch": rollback_epoch,
        "manifest_sha256": manifest_digest(rollback_epoch),
    }


def current_m01_rollback_epoch(manifest: Any) -> int | None:
    """Strictly read the current M01 rollback epoch.

    Any irregular shape, schema, epoch type or digest mismatch returns
    ``None``: the caller has no current epoch and the gate must fail closed
    rather than default to any value.
    """
    body = _plain_mapping(manifest)
    if body is None or set(body) != MANIFEST_FIELDS:
        return None
    if body["schema"] != M01_MANIFEST_SCHEMA:
        return None
    if not _valid_epoch(body["rollback_epoch"]):
        return None
    claimed = body["manifest_sha256"]
    if not _valid_hash(claimed):
        return None
    if not hmac.compare_digest(manifest_digest(body["rollback_epoch"]), claimed):
        return None
    return body["rollback_epoch"]


def _manifest_reason(manifest: Any) -> str:
    """Why ``current_m01_rollback_epoch`` refused the manifest (diagnostics)."""
    body = _plain_mapping(manifest)
    if body is None or body.get("schema") != M01_MANIFEST_SCHEMA:
        return REASON_MANIFEST_INVALID
    if "rollback_epoch" not in body:
        return REASON_MISSING_M01_ROLLBACK_EPOCH
    if not _valid_epoch(body["rollback_epoch"]):
        return REASON_INVALID_M01_ROLLBACK_EPOCH
    claimed = body.get("manifest_sha256")
    if not _valid_hash(claimed):
        return REASON_MANIFEST_INVALID
    if not hmac.compare_digest(
        manifest_digest(body["rollback_epoch"]), claimed
    ):
        return REASON_MANIFEST_DIGEST_MISMATCH
    # Only an unexpected extra field can still reach this point.
    return REASON_MANIFEST_INVALID


# ------------------------------------------- M02/M03 qualification receipt --
def qualification_receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Digest all receipt content except the receipt's own digest field."""
    payload = dict(receipt)
    payload.pop("receipt_sha256", None)
    return _value_sha256(payload)


def issue_m02_m03_qualification_receipt(
    *,
    m02_grounding_qualification_sha256: str,
    m03_qualification_sha256: str,
    rollback_epoch: int,
) -> dict:
    """Build the deterministic qualification receipt consumed by the gate.

    The helper defines the candidate handoff; it does not claim that a real
    M02 or M03 service emitted or qualified anything.  Invalid construction
    arguments are programmer errors and raise ``ValueError``.
    """
    if not _valid_hash(m02_grounding_qualification_sha256):
        raise ValueError(
            "m02_grounding_qualification_sha256 must be 64 lowercase hex chars"
        )
    if not _valid_hash(m03_qualification_sha256):
        raise ValueError("m03_qualification_sha256 must be 64 lowercase hex chars")
    if not _valid_epoch(rollback_epoch):
        raise ValueError("rollback_epoch must be a non-negative integer")
    receipt = {
        "schema": QUALIFICATION_RECEIPT_SCHEMA,
        "m02_grounding_qualification_sha256": m02_grounding_qualification_sha256,
        "m03_qualification_sha256": m03_qualification_sha256,
        "rollback_epoch": rollback_epoch,
    }
    receipt["receipt_sha256"] = qualification_receipt_digest(receipt)
    return receipt


def _observed_interfaces(receipt: Any) -> dict:
    """What the caller observed on the presented receipt, before any verdict.

    Values are recorded only when they have the observed field's type, so the
    refusal receipt stays JSON-safe; the refusal reason distinguishes a
    missing from a malformed value.
    """
    body = _plain_mapping(receipt) or {}
    m02 = body.get("m02_grounding_qualification_sha256")
    m03 = body.get("m03_qualification_sha256")
    epoch = body.get("rollback_epoch")
    digest = body.get("receipt_sha256")
    return {
        "m02": m02 if isinstance(m02, str) else None,
        "m03": m03 if isinstance(m03, str) else None,
        "epoch": epoch if type(epoch) is int else None,
        "digest": digest if isinstance(digest, str) else None,
    }


def _validate_receipt_envelope(receipt: Any) -> tuple[dict | None, str | None]:
    """Shape, schema, digest-format and digest checks, without epoch semantics."""
    body = _plain_mapping(receipt)
    if body is None:
        return None, REASON_RECEIPT_INVALID
    keys = set(body)
    if not RECEIPT_BASE_FIELDS <= keys or keys - RECEIPT_BASE_FIELDS - {"rollback_epoch"}:
        return None, REASON_RECEIPT_INVALID
    if body["schema"] != QUALIFICATION_RECEIPT_SCHEMA:
        return None, REASON_RECEIPT_INVALID
    for field in (
        "m02_grounding_qualification_sha256",
        "m03_qualification_sha256",
        "receipt_sha256",
    ):
        if not _valid_hash(body[field]):
            return None, REASON_RECEIPT_INVALID
    try:
        computed = qualification_receipt_digest(body)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError):
        return None, REASON_RECEIPT_INVALID
    if not hmac.compare_digest(computed, body["receipt_sha256"]):
        return None, REASON_RECEIPT_DIGEST_MISMATCH
    return body, None


def _validate_receipt(receipt: Any) -> tuple[dict | None, str | None]:
    """Full gated-path receipt validation, including the rollback epoch."""
    body, reason = _validate_receipt_envelope(receipt)
    if body is None:
        return None, reason
    if "rollback_epoch" not in body:
        # Refused, never defaulted to the current manifest epoch.
        return None, REASON_MISSING_ROLLBACK_EPOCH
    if not _valid_epoch(body["rollback_epoch"]):
        return None, REASON_INVALID_ROLLBACK_EPOCH
    return body, None


# ------------------------------------------------------- turn validation --
def _validate_turn(turn: Any) -> tuple[dict | None, str | None]:
    """Mirror ``chat.py``: 32-hex ids, non-blank question, 6000-byte bound."""
    body = _plain_mapping(turn)
    if body is None or set(body) != TURN_FIELDS:
        return None, REASON_TURN_INVALID
    if not _valid_id(body["cid"]) or not _valid_id(body["tid"]):
        return None, REASON_TURN_INVALID
    question = body["question"]
    if type(question) is not str or not question.strip():
        return None, REASON_TURN_INVALID
    try:
        size = len(question.encode("utf-8"))
    except UnicodeEncodeError:
        return None, REASON_TURN_INVALID
    if size > MAX_QUESTION_BYTES:
        return None, REASON_TURN_INVALID
    return {
        "cid": body["cid"],
        "tid": body["tid"],
        "question": question,
    }, None


# -------------------------------------------------------------- decisions --
def integration_receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Digest all integration-receipt content except its own digest field."""
    payload = dict(receipt)
    payload.pop("receipt_sha256", None)
    return _value_sha256(payload)


def decision_digest(decision: Mapping[str, Any]) -> str:
    """Digest a complete decision except its own ``decision_sha256``."""
    payload = dict(decision)
    payload.pop("decision_sha256", None)
    return _value_sha256(payload)


def _make_decision(
    *,
    accepted: bool,
    reason: str,
    current_epoch: int | None,
    observed: dict,
    cid: str | None,
    tid: str | None,
    integration_receipt: dict | None,
) -> dict:
    """Build one caller decision (the refusal receipt when not accepted)."""
    decision = {
        "schema": DECISION_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "verdict": ACCEPTED if accepted else REFUSED,
        "accepted": accepted,
        "refused": not accepted,
        "reason": reason,
        "cid": cid,
        "tid": tid,
        "m01_rollback_epoch": current_epoch,
        "observed_m02_grounding_qualification_sha256": observed["m02"],
        "observed_m03_qualification_sha256": observed["m03"],
        "observed_m03_qualification_receipt_epoch": observed["epoch"],
        "observed_qualification_receipt_sha256": observed["digest"],
        "integration_receipt": integration_receipt,
    }
    decision["decision_sha256"] = decision_digest(decision)
    return decision


def _epoch_binding_reason(receipt_epoch: int, current_epoch: int) -> str | None:
    """None binds, an older epoch is stale, a newer epoch is ahead."""
    if receipt_epoch < current_epoch:
        return REASON_STALE_ROLLBACK_EPOCH
    if receipt_epoch > current_epoch:
        return REASON_ROLLBACK_EPOCH_AHEAD
    return None


def _integration_receipt(
    turn_core: dict,
    *,
    m02_sha: str,
    m03_sha: str,
    rollback_epoch: int,
    qualification_receipt_sha256: str,
) -> dict:
    receipt = {
        "schema": INTEGRATION_RECEIPT_SCHEMA,
        "cid": turn_core["cid"],
        "tid": turn_core["tid"],
        "question_sha256": question_sha256(turn_core["question"]),
        "m02_grounding_qualification_sha256": m02_sha,
        "m03_qualification_sha256": m03_sha,
        "rollback_epoch": rollback_epoch,
        "qualification_receipt_sha256": qualification_receipt_sha256,
    }
    receipt["receipt_sha256"] = integration_receipt_digest(receipt)
    return receipt


def evaluate_rollback_epoch_binding(
    receipt: Any,
    *,
    current_rollback_epoch: int,
    expected_m02_grounding_qualification_sha256: str,
    expected_m03_qualification_sha256: str,
) -> dict:
    """Bind one qualification receipt to one explicit current M01 epoch.

    The current epoch is a caller-supplied argument here: this core check
    never reads a manifest and never infers or defaults it.  Acceptance means
    the receipt's ``rollback_epoch`` equals ``current_rollback_epoch`` and both
    observed qualification SHAs match the caller's expected interfaces; it
    emits no integration receipt itself (that is the caller's admission step).
    """
    observed = _observed_interfaces(receipt)
    if not _valid_epoch(current_rollback_epoch):
        return _make_decision(
            accepted=False,
            reason=REASON_INVALID_M01_ROLLBACK_EPOCH,
            current_epoch=None,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    if not _valid_hash(
        expected_m02_grounding_qualification_sha256
    ) or not _valid_hash(expected_m03_qualification_sha256):
        return _make_decision(
            accepted=False,
            reason=REASON_CALLER_INTERFACE_INVALID,
            current_epoch=current_rollback_epoch,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    receipt_core, reason = _validate_receipt(receipt)
    if receipt_core is None:
        return _make_decision(
            accepted=False,
            reason=reason,
            current_epoch=current_rollback_epoch,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    if not hmac.compare_digest(
        receipt_core["m02_grounding_qualification_sha256"],
        expected_m02_grounding_qualification_sha256,
    ):
        return _make_decision(
            accepted=False,
            reason=REASON_M02_INTERFACE_MISMATCH,
            current_epoch=current_rollback_epoch,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    if not hmac.compare_digest(
        receipt_core["m03_qualification_sha256"],
        expected_m03_qualification_sha256,
    ):
        return _make_decision(
            accepted=False,
            reason=REASON_M03_INTERFACE_MISMATCH,
            current_epoch=current_rollback_epoch,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    binding_reason = _epoch_binding_reason(
        receipt_core["rollback_epoch"], current_rollback_epoch
    )
    if binding_reason is not None:
        return _make_decision(
            accepted=False,
            reason=binding_reason,
            current_epoch=current_rollback_epoch,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
    return _make_decision(
        accepted=True,
        reason=REASON_NONE,
        current_epoch=current_rollback_epoch,
        observed=observed,
        cid=None,
        tid=None,
        integration_receipt=None,
    )


def _decide(
    turn: Any,
    receipt: Any,
    manifest: Any,
    *,
    expected_m02_grounding_qualification_sha256: str,
    expected_m03_qualification_sha256: str,
) -> tuple[dict, dict | None]:
    """One stateless caller decision: (decision, validated turn core or None)."""
    observed = _observed_interfaces(receipt)
    turn_core, turn_reason = _validate_turn(turn)
    if turn_core is None:
        decision = _make_decision(
            accepted=False,
            reason=turn_reason or REASON_TURN_INVALID,
            current_epoch=None,
            observed=observed,
            cid=None,
            tid=None,
            integration_receipt=None,
        )
        return decision, None

    current_epoch = current_m01_rollback_epoch(manifest)
    if current_epoch is None:
        decision = _make_decision(
            accepted=False,
            reason=_manifest_reason(manifest),
            current_epoch=None,
            observed=observed,
            cid=turn_core["cid"],
            tid=turn_core["tid"],
            integration_receipt=None,
        )
        return decision, None

    binding = evaluate_rollback_epoch_binding(
        receipt,
        current_rollback_epoch=current_epoch,
        expected_m02_grounding_qualification_sha256=(
            expected_m02_grounding_qualification_sha256
        ),
        expected_m03_qualification_sha256=expected_m03_qualification_sha256,
    )
    if not binding["accepted"]:
        decision = _make_decision(
            accepted=False,
            reason=binding["reason"],
            current_epoch=current_epoch,
            observed=observed,
            cid=turn_core["cid"],
            tid=turn_core["tid"],
            integration_receipt=None,
        )
        return decision, None

    integration = _integration_receipt(
        turn_core,
        m02_sha=observed["m02"],
        m03_sha=observed["m03"],
        rollback_epoch=current_epoch,
        qualification_receipt_sha256=observed["digest"],
    )
    decision = _make_decision(
        accepted=True,
        reason=REASON_NONE,
        current_epoch=current_epoch,
        observed=observed,
        cid=turn_core["cid"],
        tid=turn_core["tid"],
        integration_receipt=integration,
    )
    return decision, turn_core


def evaluate_handle_turn(
    turn: Any,
    receipt: Any,
    manifest: Any,
    *,
    expected_m02_grounding_qualification_sha256: str,
    expected_m03_qualification_sha256: str,
) -> dict:
    """Stateless ``handle_turn`` decision for one turn/receipt/manifest triple."""
    decision, _turn_core = _decide(
        turn,
        receipt,
        manifest,
        expected_m02_grounding_qualification_sha256=(
            expected_m02_grounding_qualification_sha256
        ),
        expected_m03_qualification_sha256=expected_m03_qualification_sha256,
    )
    return decision


# ------------------------------------------------- the modelled caller -----
class QualificationRollbackEpochCaller:
    """Turn-admission ledger for the gated ``handle_turn`` boundary.

    Replay handling mirrors ``chat.py::submit``: a known tid is compared on
    its immutable content BEFORE any re-evaluation.  An identical resend (same
    cid/tid/question, same receipt, same manifest epoch) is a lost-ack
    acknowledgement returning the original decision -- admission is never
    re-evaluated.  Any other reuse of the tid is refused as a replay conflict
    ("Identifiant déjà utilisé"); an unreadable current manifest cannot prove
    a resend identical, so it is also refused rather than acknowledged.

    For a new tid the full gate runs first and the single ledger assignment
    happens only after acceptance, so every refusal leaves the ledger
    unchanged.
    """

    def __init__(self) -> None:
        self._admitted: dict[str, dict] = {}

    @property
    def integration_count(self) -> int:
        return len(self._admitted)

    @property
    def integration_receipts(self) -> tuple[dict, ...]:
        """Accepted integration receipts in tid order, as deep copies."""
        return tuple(
            deepcopy(self._admitted[tid]["decision"]["integration_receipt"])
            for tid in sorted(self._admitted)
        )

    @staticmethod
    def _attempt_sha256(
        turn_core: dict, observed: dict, manifest_epoch: int | None
    ) -> str:
        return _value_sha256(
            {
                "cid": turn_core["cid"],
                "tid": turn_core["tid"],
                "question": turn_core["question"],
                "manifest_epoch": manifest_epoch,
                "receipt_epoch": observed["epoch"],
                "qualification_receipt_sha256": observed["digest"],
            }
        )

    def handle_turn(
        self,
        turn: Any,
        receipt: Any,
        manifest: Any,
        *,
        expected_m02_grounding_qualification_sha256: str,
        expected_m03_qualification_sha256: str,
    ) -> dict:
        observed = _observed_interfaces(receipt)
        turn_core, turn_reason = _validate_turn(turn)
        if turn_core is None:
            return _make_decision(
                accepted=False,
                reason=turn_reason or REASON_TURN_INVALID,
                current_epoch=None,
                observed=observed,
                cid=None,
                tid=None,
                integration_receipt=None,
            )
        tid = turn_core["tid"]
        manifest_epoch = current_m01_rollback_epoch(manifest)
        attempt_sha256 = self._attempt_sha256(turn_core, observed, manifest_epoch)
        previous = self._admitted.get(tid)
        if previous is not None:
            if hmac.compare_digest(previous["attempt_sha256"], attempt_sha256):
                # Lost-ack resend: already durably admitted, not re-evaluated.
                return deepcopy(previous["decision"])
            return _make_decision(
                accepted=False,
                reason=REASON_TURN_REPLAY_CONFLICT,
                current_epoch=manifest_epoch,
                observed=observed,
                cid=turn_core["cid"],
                tid=tid,
                integration_receipt=None,
            )
        decision, _turn_core = _decide(
            turn,
            receipt,
            manifest,
            expected_m02_grounding_qualification_sha256=(
                expected_m02_grounding_qualification_sha256
            ),
            expected_m03_qualification_sha256=expected_m03_qualification_sha256,
        )
        if not decision["accepted"]:
            # Refusal receipt: the ledger is untouched.
            return deepcopy(decision)
        self._admitted[tid] = {
            "attempt_sha256": attempt_sha256,
            "decision": deepcopy(decision),
        }
        return deepcopy(decision)


# --------------------------------------------------- regression baseline ---
class NaiveInterfaceShaCaller:
    """The pre-change caller, for regression measurement only.

    It validates the turn and the receipt envelope and compares both
    qualification SHAs, but it never reads the receipt's ``rollback_epoch``:
    a stale or a missing epoch neither blocks admission nor is recorded as a
    refusal, so integration proceeds exactly as if the epoch bound the caller.
    It keeps no admission ledger and emits a receipt on every accepted call.
    This is the behaviour the stale-epoch regression test measures the gate
    against; it is never a supported path.
    """

    BASELINE_SCHEMA = "ungated-current-candidate"

    def __init__(self) -> None:
        self.receipts: list[dict] = []

    def _refuse(
        self, reason: str, observed: dict, cid: str | None, tid: str | None
    ) -> dict:
        decision = {
            "schema": self.BASELINE_SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "verdict": REFUSED,
            "accepted": False,
            "refused": True,
            "reason": reason,
            "cid": cid,
            "tid": tid,
            "observed_rollback_epoch": observed["epoch"],
            "integration_receipt": None,
        }
        decision["decision_sha256"] = _value_sha256(decision)
        return decision

    def handle_turn(
        self,
        turn: Any,
        receipt: Any,
        *,
        expected_m02_grounding_qualification_sha256: str,
        expected_m03_qualification_sha256: str,
    ) -> dict:
        observed = _observed_interfaces(receipt)
        turn_core, turn_reason = _validate_turn(turn)
        if turn_core is None:
            return self._refuse(
                turn_reason or REASON_TURN_INVALID, observed, None, None
            )
        cid = turn_core["cid"]
        tid = turn_core["tid"]
        if not _valid_hash(
            expected_m02_grounding_qualification_sha256
        ) or not _valid_hash(expected_m03_qualification_sha256):
            return self._refuse(
                REASON_CALLER_INTERFACE_INVALID, observed, cid, tid
            )
        receipt_core, reason = _validate_receipt_envelope(receipt)
        if receipt_core is None:
            return self._refuse(reason, observed, cid, tid)
        if not hmac.compare_digest(
            receipt_core["m02_grounding_qualification_sha256"],
            expected_m02_grounding_qualification_sha256,
        ):
            return self._refuse(REASON_M02_INTERFACE_MISMATCH, observed, cid, tid)
        if not hmac.compare_digest(
            receipt_core["m03_qualification_sha256"],
            expected_m03_qualification_sha256,
        ):
            return self._refuse(REASON_M03_INTERFACE_MISMATCH, observed, cid, tid)
        # Pre-change defect: no rollback-epoch check at all.
        integration = {
            "schema": self.BASELINE_SCHEMA,
            "cid": cid,
            "tid": tid,
            "question_sha256": question_sha256(turn_core["question"]),
            "m02_grounding_qualification_sha256": receipt_core[
                "m02_grounding_qualification_sha256"
            ],
            "m03_qualification_sha256": receipt_core["m03_qualification_sha256"],
            "observed_rollback_epoch": receipt_core.get("rollback_epoch"),
            "qualification_receipt_sha256": receipt_core["receipt_sha256"],
        }
        integration["receipt_sha256"] = _value_sha256(integration)
        decision = {
            "schema": self.BASELINE_SCHEMA,
            "source_refs": list(SOURCE_REFS),
            "verdict": ACCEPTED,
            "accepted": True,
            "refused": False,
            "reason": "INTERFACE_SHAS_MATCHED",
            "cid": cid,
            "tid": tid,
            "observed_rollback_epoch": receipt_core.get("rollback_epoch"),
            "integration_receipt": integration,
        }
        decision["decision_sha256"] = _value_sha256(decision)
        self.receipts.append(deepcopy(integration))
        return deepcopy(decision)


def stale_epoch_regression_probe(
    turn: Any,
    receipt: Any,
    manifest: Any,
    *,
    expected_m02_grounding_qualification_sha256: str,
    expected_m03_qualification_sha256: str,
) -> dict:
    """Measure the stale-epoch regression on one and the same input.

    ``regression_discriminated`` is true exactly when the pre-change baseline
    admits the receipt while the gated caller refuses it: the stale-epoch test
    fails against the baseline (before the change) and passes against the gate
    (after the change).
    """
    observed = _observed_interfaces(receipt)
    gated = evaluate_handle_turn(
        turn,
        receipt,
        manifest,
        expected_m02_grounding_qualification_sha256=(
            expected_m02_grounding_qualification_sha256
        ),
        expected_m03_qualification_sha256=expected_m03_qualification_sha256,
    )
    baseline = NaiveInterfaceShaCaller().handle_turn(
        turn,
        receipt,
        expected_m02_grounding_qualification_sha256=(
            expected_m02_grounding_qualification_sha256
        ),
        expected_m03_qualification_sha256=expected_m03_qualification_sha256,
    )
    return {
        "schema": REGRESSION_PROBE_SCHEMA,
        "observed_qualification_receipt_sha256": observed["digest"],
        "gated_verdict": gated["verdict"],
        "gated_reason": gated["reason"],
        "baseline_verdict": baseline["verdict"],
        "baseline_reason": baseline["reason"],
        "regression_discriminated": bool(baseline["accepted"])
        and not bool(gated["accepted"]),
    }
