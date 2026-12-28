"""M03 scoped tool result schema quarantine and restart idempotency gate.

Acceptance mapping (SFD ``V27-AI-M03-M03-SCOPED-TOOL-SCHEMA-QUA-07e6c770``):

* Nominal 1 -- M03 quarantines a scoped tool **result** whose schema version
  is unknown *before* any M04 handoff and records exactly one stable
  quarantine receipt (PRODUCT:F03).
* Nominal 2 -- restart replay of the same quarantine receipt is idempotent:
  the byte-identical original receipt is returned and no second handoff, no
  turn advance and no side effect occur (PRODUCT:F03).
* Regression -- the ungated "current candidate" hands the unknown schema
  version straight to M04 and advances the turn, while the patched gate
  quarantines it; the measurable invariant checker flags the naive trace and
  stays clean for the gated trace (PRODUCT:F03).
* Negative 1 -- a malformed schema version or a missing required field is
  rejected with no M04 commit and no partial receipt (PRODUCT:F03).
* Negative 2 -- duplicate quarantine replay after a simulated crash returns
  the original receipt and leaves the turn state unchanged (PRODUCT:F03).

Contracts
---------
* Two-tier schema-version rule.  :func:`validate_result` is a total,
  side-effect free boundary: the envelope must be a JSON object with the
  exact field set ``{schema_version, tool, idempotency_key, epoch, turn_id,
  result}``, a chat.py-shaped ``[a-f0-9]{32}`` idempotency key and turn id,
  a non-bool non-negative epoch, a ``[a-z][a-z0-9_]{0,63}`` tool name, and a
  JSON-round-trippable result object.  A *malformed* schema version (not a
  string, or not matching ``jarvis.tool-result.v<digits>``) is a hard
  rejection: no M04 commit, no turn advance, and **no receipt at all** -- not
  even a partial one.  A *well-formed but unknown* schema version (right
  grammar, not in the supported set) is quarantined.
* :class:`ScopedToolResultQuarantineGate` -- the M03 -> M04 boundary
  controller.  Quarantine persists one hash-bound receipt
  (:data:`RECEIPT_SCHEMA`) *before* any outcome is acknowledged, never calls
  the M04 target and never advances the conversation turn.  A supported
  version is handed off exactly once: M04 commit, then one turn advance,
  then one handoff receipt.
* **Restart idempotency** -- :class:`QuarantineStore`,
  :class:`M04HandoffTarget` and :class:`ConversationTurnState` are snapshot
  transparent.  After a restart (rebuild from snapshots) the same envelope
  returns the byte-identical prior receipt and performs no second handoff,
  no second turn advance and no second side effect.  The same idempotency
  key bound to a *different* result is an explicit ``IDEMPOTENCY_KEY_CONFLICT``
  rejection, never a silent absorb.
* **Crash window** -- a :class:`SimulatedCrash` injected after the quarantine
  receipt is durable but before the caller observes it is deliberately not
  converted into a fresh outcome.  Recovery is replay-only: the persisted
  receipt already determines the outcome, and a replay returns it unchanged.
* :func:`current_candidate_naive_handoff` / :func:`quarantine_invariants` --
  the measurable regression pair.  The ungated candidate commits any
  envelope to M04 and advances the turn, and re-executes on replay; the
  invariant checker exposes commits without receipts, duplicated side
  effects and duplicated turn advances.  The gated trace is contract-clean.

The reference integration targets were inspected read-only when shaping this
contract: ``candidate_next/m03/v27_m03_conversation_turn_crash_idempotent_rollback.py``
(receipt-before-acknowledgement crash discipline) and
``candidate_next/m04/civil_allocation_residual.py`` (fail-closed consumer
validation style); the M04 argument-side quarantine journey
``candidate_next/m04/v27_m04_scoped_tool_schema_quarantine_journey.py`` is the
companion *arguments* boundary -- this module closes the *result* side.

Local, stdlib-only, no network, no filesystem, no subprocess, no clock, no
secrets, no production mutation.  DEV_CANDIDATE_ONLY: fixture tests, not
product qualification.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Any, Iterable, Mapping

__all__ = [
    "SCHEMA",
    "RECEIPT_SCHEMA",
    "HANDOFF_RECEIPT_SCHEMA",
    "SOURCE_REFS",
    "M04_HANDOFF_CONSUMER",
    "RESULT_FIELDS",
    "SUPPORTED_SCHEMA_VERSIONS",
    "STATUS_QUARANTINED",
    "STATUS_HANDED_OFF",
    "STATUS_REJECTED",
    "REASON_UNKNOWN_SCHEMA_VERSION",
    "REASON_SCHEMA_INVALID",
    "REASON_KEY_CONFLICT",
    "REASON_STORE_INTEGRITY",
    "MAX_RESULT_BYTES",
    "SimulatedCrash",
    "QuarantineRefusal",
    "QuarantineStore",
    "M04HandoffTarget",
    "ConversationTurnState",
    "ScopedToolResultQuarantineGate",
    "canonical_json",
    "sha256_hex",
    "validate_result",
    "schema_version_is_known",
    "current_candidate_naive_handoff",
    "quarantine_invariants",
]

SCHEMA = "jarvis.m03.scoped-tool-result-quarantine.v1"
RECEIPT_SCHEMA = "jarvis.m03.scoped-tool-quarantine-receipt.v1"
HANDOFF_RECEIPT_SCHEMA = "jarvis.m03.m04-scoped-tool-result-handoff.v1"
SOURCE_REFS = ("PRODUCT:F03",)
M04_HANDOFF_CONSUMER = "candidate_next/m04/civil_allocation_residual.py"

RESULT_FIELDS = ("schema_version", "tool", "idempotency_key", "epoch", "turn_id", "result")
# The only schema version this gate hands off today; anything else that is
# well formed is quarantined, not dropped, so an upgrade decision stays open.
SUPPORTED_SCHEMA_VERSIONS = ("jarvis.tool-result.v1",)

STATUS_QUARANTINED = "QUARANTINED"
STATUS_HANDED_OFF = "HANDED_OFF"
STATUS_REJECTED = "REJECTED"

REASON_UNKNOWN_SCHEMA_VERSION = "UNKNOWN_SCHEMA_VERSION"
REASON_SCHEMA_INVALID = "RESULT_ENVELOPE_INVALID"
REASON_KEY_CONFLICT = "IDEMPOTENCY_KEY_CONFLICT"
REASON_STORE_INTEGRITY = "DURABLE_RECORD_INTEGRITY"

MAX_RESULT_BYTES = 64 * 1024
_ID_RE = re.compile(r"[a-f0-9]{32}\Z")
_HEX64_RE = re.compile(r"[0-9a-f]{64}\Z")
_TOOL_RE = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_VERSION_RE = re.compile(r"jarvis\.tool-result\.v[0-9]+\Z")


class QuarantineRefusal(ValueError):
    """A structural refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class SimulatedCrash(BaseException):
    """A process crash fixture.

    It intentionally derives from ``BaseException``: normal ``Exception``
    cleanup cannot accidentally turn the simulated crash into a successful
    retry.  Restart is represented by rebuilding the durable snapshots.
    """


# --------------------------------------------------------------------------- #
# Canonical encoding
# --------------------------------------------------------------------------- #
def canonical_json(value: Any) -> str:
    """Return deterministic strict JSON, rejecting NaN and infinity."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_copy(value: Any, field: str, limit: int) -> Any:
    """Validate exact JSON round-trip semantics and return a detached copy."""
    try:
        encoded = canonical_json(value)
        decoded = json.loads(encoded)
        if canonical_json(decoded) != encoded or decoded != value:
            raise QuarantineRefusal(REASON_SCHEMA_INVALID, f"{field} is not exact JSON")
    except QuarantineRefusal:
        raise
    except (TypeError, ValueError, OverflowError) as exc:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, f"{field} is not JSON-safe") from exc
    if len(encoded.encode("utf-8")) > limit:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, f"{field} exceeds {limit} UTF-8 bytes")
    return decoded


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def _safe_key(envelope: Any) -> str | None:
    if isinstance(envelope, Mapping) and _valid_id(envelope.get("idempotency_key")):
        return envelope["idempotency_key"]
    return None


def schema_version_is_known(
    version: Any, supported: Iterable[str] = SUPPORTED_SCHEMA_VERSIONS
) -> bool:
    """True when ``version`` is one of the admitted schema versions."""
    return isinstance(version, str) and version in tuple(supported)


# --------------------------------------------------------------------------- #
# Schema boundary (total, side-effect free)
# --------------------------------------------------------------------------- #
def validate_result(envelope: Any) -> dict:
    """Validate and detach one exact scoped tool result envelope.

    A malformed schema version (non-string, empty, or outside the
    ``jarvis.tool-result.v<digits>`` grammar) raises
    ``QuarantineRefusal(REASON_SCHEMA_INVALID)`` exactly like any other
    missing/extra-field refusal.  Whether a *well-formed* version is known is
    deliberately **not** decided here: admission is the gate's quarantine
    decision, validation only checks shape.
    """
    if type(envelope) is not dict:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, "result envelope must be a JSON object")
    missing = [field for field in RESULT_FIELDS if field not in envelope]
    extra = sorted(set(envelope) - set(RESULT_FIELDS), key=str)
    if missing or extra:
        raise QuarantineRefusal(
            REASON_SCHEMA_INVALID,
            f"envelope fields differ from {list(RESULT_FIELDS)!r}; "
            f"missing={missing!r}, extra={extra!r}",
        )
    version = envelope["schema_version"]
    if type(version) is not str or not version or _VERSION_RE.fullmatch(version) is None:
        raise QuarantineRefusal(
            REASON_SCHEMA_INVALID,
            "schema_version must be a string matching 'jarvis.tool-result.v<digits>'",
        )
    if type(envelope["tool"]) is not str or _TOOL_RE.fullmatch(envelope["tool"]) is None:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, "tool must match [a-z][a-z0-9_]{0,63}")
    if not _valid_id(envelope["idempotency_key"]):
        raise QuarantineRefusal(
            REASON_SCHEMA_INVALID, "idempotency_key must be 32 lowercase hex characters"
        )
    if not _valid_id(envelope["turn_id"]):
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, "turn_id must be 32 lowercase hex characters")
    if type(envelope["epoch"]) is not int or envelope["epoch"] < 0:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, "epoch must be a non-negative int, never bool")
    normalized = {
        "schema_version": version,
        "tool": envelope["tool"],
        "idempotency_key": envelope["idempotency_key"],
        "epoch": envelope["epoch"],
        "turn_id": envelope["turn_id"],
        "result": _json_copy(envelope["result"], "result", MAX_RESULT_BYTES),
    }
    if type(normalized["result"]) is not dict:
        raise QuarantineRefusal(REASON_SCHEMA_INVALID, "result must be a JSON object")
    # Hashing the complete validated envelope binds key, turn, version and payload.
    normalized["result_sha256"] = sha256_hex(canonical_json(normalized))
    return normalized


def _receipt_digest(receipt: Mapping[str, Any]) -> str:
    body = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return sha256_hex(canonical_json(body))


def _rejection(reason: str, key: str | None, detail: str = "") -> dict:
    """A pure caller-input rejection: no receipt, no mutation, no handoff."""
    return {
        "schema": SCHEMA,
        "status": STATUS_REJECTED,
        "reason": reason,
        "idempotency_key": key,
        "detail": detail[:240],
        "receipt": None,
    }


def _turn_record(envelope: Any) -> dict:
    if not isinstance(envelope, Mapping):
        return {"turn_id": None, "idempotency_key": None, "result_sha256": None}
    return {
        "turn_id": envelope.get("turn_id"),
        "idempotency_key": envelope.get("idempotency_key"),
        "result_sha256": envelope.get("result_sha256"),
    }


# --------------------------------------------------------------------------- #
# Durable state (restart-transparent fixtures)
# --------------------------------------------------------------------------- #
class QuarantineStore:
    """In-memory durable-record fixture; snapshots model committed storage."""

    def __init__(
        self,
        quarantine_receipts: dict | None = None,
        handoff_receipts: dict | None = None,
        events: list | None = None,
        replay_count: int = 0,
    ) -> None:
        self.quarantine_receipts = dict(quarantine_receipts or {})
        self.handoff_receipts = dict(handoff_receipts or {})
        self.events = list(events or [])
        self.replay_count = replay_count

    def snapshot(self) -> dict:
        return {
            "quarantine_receipts": copy.deepcopy(self.quarantine_receipts),
            "handoff_receipts": copy.deepcopy(self.handoff_receipts),
            "events": copy.deepcopy(self.events),
            "replay_count": self.replay_count,
        }

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "QuarantineStore":
        if not isinstance(snapshot, Mapping):
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "store snapshot must be a mapping")
        store = cls()
        for field in ("quarantine_receipts", "handoff_receipts"):
            value = snapshot.get(field, {})
            if type(value) is not dict:
                raise QuarantineRefusal(REASON_STORE_INTEGRITY, f"store {field} must be an object")
            setattr(store, field, copy.deepcopy(value))
        events = snapshot.get("events", [])
        replay_count = snapshot.get("replay_count", 0)
        if type(events) is not list or type(replay_count) is not int or replay_count < 0:
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "malformed store journal")
        store.events = copy.deepcopy(events)
        store.replay_count = replay_count
        return store


class M04HandoffTarget:
    """In-memory stand-in for the M04 result consumer (DEV fixture, no I/O)."""

    def __init__(self) -> None:
        self.commits: list[dict] = []
        self.commit_count = 0

    def snapshot(self) -> dict:
        return {"commits": copy.deepcopy(self.commits), "commit_count": self.commit_count}

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "M04HandoffTarget":
        if not isinstance(snapshot, Mapping):
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "target snapshot must be a mapping")
        target = cls()
        commits = snapshot.get("commits", [])
        commit_count = snapshot.get("commit_count", 0)
        if type(commits) is not list or type(commit_count) is not int or commit_count < 0:
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "malformed handoff-target snapshot")
        target.commits = copy.deepcopy(commits)
        target.commit_count = commit_count
        return target

    def commit(self, envelope: Any) -> dict:
        """Consume one result payload; deterministic id, observable count."""
        self.commit_count += 1
        payload = _turn_record(envelope)
        commit_id = "hnd-" + sha256_hex(canonical_json(payload))[:16]
        record = {"commit_id": commit_id, **payload, "sequence": self.commit_count}
        self.commits.append(copy.deepcopy(record))
        return copy.deepcopy(record)


class ConversationTurnState:
    """Restart-transparent conversation-turn ledger with one advance port."""

    def __init__(self, turns: dict | None = None, advance_count: int = 0) -> None:
        self.turns = dict(turns or {})
        self.advance_count = advance_count

    def snapshot(self) -> dict:
        return {"turns": copy.deepcopy(self.turns), "advance_count": self.advance_count}

    @classmethod
    def from_snapshot(cls, snapshot: Mapping[str, Any]) -> "ConversationTurnState":
        if not isinstance(snapshot, Mapping):
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "turn-state snapshot must be a mapping")
        turns = snapshot.get("turns", {})
        advance_count = snapshot.get("advance_count", 0)
        if type(turns) is not dict or type(advance_count) is not int or advance_count < 0:
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "malformed turn-state snapshot")
        return cls(turns=copy.deepcopy(turns), advance_count=advance_count)

    def advance(self, envelope: Any) -> dict:
        """Advance the conversation turn by one result handoff (observable)."""
        record = _turn_record(envelope)
        self.turns[str(record["turn_id"])] = copy.deepcopy(record)
        self.advance_count += 1
        return copy.deepcopy(record)


# --------------------------------------------------------------------------- #
# The M03 -> M04 quarantine gate
# --------------------------------------------------------------------------- #
class ScopedToolResultQuarantineGate:
    """Quarantine unknown result schema versions before any M04 handoff.

    ``supported_versions`` is the admission set: a well-formed version
    outside it is quarantined (durable, stable receipt, no effect); a
    version inside it is handed off to M04 exactly once with one turn
    advance.  ``crash_after_quarantine_receipt`` injects a one-shot crash
    after the quarantine receipt is durable but before the outcome is
    observed, modelling the receipt-before-acknowledgement crash window.
    """

    def __init__(
        self,
        store: QuarantineStore,
        target: M04HandoffTarget,
        turn_state: ConversationTurnState,
        *,
        supported_versions: Iterable[str] = SUPPORTED_SCHEMA_VERSIONS,
        crash_after_quarantine_receipt: bool = False,
    ) -> None:
        if (
            type(supported_versions) not in (tuple, list)
            or not supported_versions
            or any(type(version) is not str for version in supported_versions)
        ):
            raise ValueError("supported_versions must be a non-empty tuple of strings")
        versions = tuple(supported_versions)
        self.store = store
        self.target = target
        self.turn_state = turn_state
        self.supported_versions = versions
        self.crash_after_quarantine_receipt = crash_after_quarantine_receipt

    # -- bookkeeping -------------------------------------------------------- #
    def _record(self, event: str, key: str, status: str, receipt_sha256: str | None = None) -> None:
        record = {"event": event, "idempotency_key": key, "status": status}
        if receipt_sha256 is not None:
            record["receipt_sha256"] = receipt_sha256
        self.store.events.append(record)

    def _check_receipt_identity(self, receipt: Any, normalized: Mapping[str, Any]) -> dict:
        """Fail-closed receipt identity: digest first, then payload binding."""
        if type(receipt) is not dict:
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "durable receipt is not an object")
        try:
            digest = _receipt_digest(receipt)
        except (TypeError, ValueError, OverflowError) as exc:
            raise QuarantineRefusal(
                REASON_STORE_INTEGRITY, "durable receipt is not canonical JSON"
            ) from exc
        if (
            receipt.get("receipt_sha256") != digest
            or not _HEX64_RE.fullmatch(str(receipt.get("receipt_sha256", "")))
        ):
            raise QuarantineRefusal(REASON_STORE_INTEGRITY, "durable receipt digest mismatch")
        if (
            receipt.get("idempotency_key") != normalized["idempotency_key"]
            or receipt.get("result_sha256") != normalized["result_sha256"]
        ):
            raise QuarantineRefusal(
                REASON_KEY_CONFLICT,
                "idempotency key is already bound to a different result payload",
            )
        return receipt

    # -- receipts ------------------------------------------------------------ #
    def _make_quarantine_receipt(self, normalized: Mapping[str, Any]) -> dict:
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "kind": "SCOPED_TOOL_RESULT_QUARANTINE_RECEIPT",
            "status": STATUS_QUARANTINED,
            "reason": REASON_UNKNOWN_SCHEMA_VERSION,
            "tool": normalized["tool"],
            "idempotency_key": normalized["idempotency_key"],
            "epoch": normalized["epoch"],
            "turn_id": normalized["turn_id"],
            "schema_version": normalized["schema_version"],
            "supported_schema_versions": list(self.supported_versions),
            "result_sha256": normalized["result_sha256"],
            "turn_advanced": False,
            "m04_committed": False,
            "source_refs": list(SOURCE_REFS),
        }
        receipt["receipt_sha256"] = _receipt_digest(receipt)
        return receipt

    def _make_handoff_receipt(self, normalized: Mapping[str, Any], commit: Mapping[str, Any]) -> dict:
        receipt = {
            "schema": HANDOFF_RECEIPT_SCHEMA,
            "kind": "M04_SCOPED_TOOL_RESULT_HANDOFF_RECEIPT",
            "status": STATUS_HANDED_OFF,
            "reason": "",
            "tool": normalized["tool"],
            "idempotency_key": normalized["idempotency_key"],
            "epoch": normalized["epoch"],
            "turn_id": normalized["turn_id"],
            "schema_version": normalized["schema_version"],
            "result_sha256": normalized["result_sha256"],
            "commit_id": commit["commit_id"],
            "turn_advanced": True,
            "m04_committed": True,
            "source_refs": list(SOURCE_REFS),
        }
        receipt["receipt_sha256"] = _receipt_digest(receipt)
        return receipt

    # -- the boundary -------------------------------------------------------- #
    def submit(self, raw_envelope: Any) -> dict:
        """Submit or replay one scoped tool result at the M03 -> M04 boundary.

        Caller-input rejections return ``REJECTED`` and mutate nothing: no M04
        commit, no turn advance, and no receipt of any kind.  Quarantine
        persists exactly one stable receipt and never touches M04 or the
        turn.  ``SimulatedCrash`` intentionally escapes for an explicit
        restart; the persisted receipt already determines the outcome.
        """
        try:
            normalized = validate_result(raw_envelope)
        except QuarantineRefusal as exc:
            return _rejection(REASON_SCHEMA_INVALID, _safe_key(raw_envelope), str(exc))
        key = normalized["idempotency_key"]

        receipt = self.store.quarantine_receipts.get(key)
        if receipt is not None:
            try:
                checked = self._check_receipt_identity(receipt, normalized)
            except QuarantineRefusal as exc:
                return _rejection(exc.reason, key, str(exc))
            # Idempotent restart replay: the original receipt, byte for byte.
            self.store.replay_count += 1
            self._record("quarantine_replay", key, STATUS_QUARANTINED, checked["receipt_sha256"])
            return {
                "schema": SCHEMA,
                "status": STATUS_QUARANTINED,
                "replay": True,
                "receipt": copy.deepcopy(checked),
                "handoff": None,
            }

        prior = self.store.handoff_receipts.get(key)
        if prior is not None:
            try:
                checked = self._check_receipt_identity(prior, normalized)
            except QuarantineRefusal as exc:
                return _rejection(exc.reason, key, str(exc))
            self.store.replay_count += 1
            self._record("handoff_replay", key, STATUS_HANDED_OFF, checked["receipt_sha256"])
            return {
                "schema": SCHEMA,
                "status": STATUS_HANDED_OFF,
                "replay": True,
                "receipt": copy.deepcopy(checked),
                "handoff": None,
            }

        if not schema_version_is_known(normalized["schema_version"], self.supported_versions):
            receipt = self._make_quarantine_receipt(normalized)
            self.store.quarantine_receipts[key] = receipt
            self._record("quarantine_receipt", key, STATUS_QUARANTINED, receipt["receipt_sha256"])
            if self.crash_after_quarantine_receipt:
                # The receipt is already durable; no code below runs here.
                self.crash_after_quarantine_receipt = False
                raise SimulatedCrash("crash after quarantine receipt, before acknowledgement")
            return {
                "schema": SCHEMA,
                "status": STATUS_QUARANTINED,
                "replay": False,
                "receipt": copy.deepcopy(receipt),
                "handoff": None,
            }

        # Supported version: hand off exactly once (commit, advance, receipt).
        commit = self.target.commit(normalized)
        self.turn_state.advance(normalized)
        handoff_receipt = self._make_handoff_receipt(normalized, commit)
        self.store.handoff_receipts[key] = handoff_receipt
        self._record("m04_handoff", key, STATUS_HANDED_OFF, handoff_receipt["receipt_sha256"])
        return {
            "schema": SCHEMA,
            "status": STATUS_HANDED_OFF,
            "replay": False,
            "receipt": copy.deepcopy(handoff_receipt),
            "handoff": copy.deepcopy(commit),
        }


# --------------------------------------------------------------------------- #
# Regression pair: the ungated "current candidate" and the invariant checker
# --------------------------------------------------------------------------- #
def current_candidate_naive_handoff(
    raw_envelope: Any, target: M04HandoffTarget, turn_state: ConversationTurnState
) -> dict:
    """The ungated "current candidate": hand *any* envelope straight to M04.

    No schema-version boundary, no quarantine, no idempotency: a replay
    re-commits the payload and advances the turn again.  It exists so the
    sibling regression test can measure what the current behaviour does with
    an unknown schema version (hands it off) against the patched gate
    (quarantines it before any M04 commit).
    """
    envelope = copy.deepcopy(raw_envelope) if isinstance(raw_envelope, dict) else {"raw": raw_envelope}
    commit = target.commit(envelope)
    turn_state.advance(envelope)
    return {
        "schema": SCHEMA,
        "status": STATUS_HANDED_OFF,
        "replay": False,
        "receipt": None,
        "handoff": copy.deepcopy(commit),
    }


def quarantine_invariants(
    store: QuarantineStore, target: M04HandoffTarget, turn_state: ConversationTurnState
) -> list[str]:
    """Return the violations of the quarantine / exactly-once handoff contract.

    Invariants: a key is never both quarantined and handed off; every durable
    receipt matches its own digest; every M04 commit belongs to exactly one
    handoff receipt (no side effect without a receipt, no receipt without a
    side effect, no duplicated side effect); and turn advances match handoff
    receipts one-for-one with no duplicated turn advance.  An empty list
    means the observed trace is contract-clean.
    """
    violations: list[str] = []
    overlap = set(store.quarantine_receipts) & set(store.handoff_receipts)
    for key in sorted(overlap, key=str):
        violations.append(f"quarantined-and-handed-off:{key}")
    for name, receipts in (
        ("tampered-quarantine-receipt", store.quarantine_receipts),
        ("tampered-handoff-receipt", store.handoff_receipts),
    ):
        for key, receipt in receipts.items():
            try:
                digest = _receipt_digest(receipt)
            except (TypeError, ValueError, OverflowError):
                violations.append(f"{name}:{key}")
                continue
            if not isinstance(receipt, Mapping) or receipt.get("receipt_sha256") != digest:
                violations.append(f"{name}:{key}")
    commit_ids = [commit.get("commit_id") for commit in target.commits]
    if target.commit_count != len(target.commits):
        violations.append("commit-counter-divergence")
    for commit_id in sorted({cid for cid in commit_ids if commit_ids.count(cid) > 1}, key=str):
        violations.append(f"duplicate-side-effect:{commit_id}")
    handoff_ids = [
        receipt.get("commit_id")
        for receipt in store.handoff_receipts.values()
        if isinstance(receipt, Mapping)
    ]
    for commit_id in sorted(set(handoff_ids), key=str):
        if commit_id not in commit_ids:
            violations.append(f"handoff-receipt-without-commit:{commit_id}")
    for commit_id in sorted(set(commit_ids), key=str):
        if commit_id not in handoff_ids:
            violations.append(f"commit-without-handoff-receipt:{commit_id}")
    if turn_state.advance_count != len(turn_state.turns):
        violations.append("duplicate-turn-advance")
    if turn_state.advance_count != len(store.handoff_receipts):
        violations.append("turn-advance-without-handoff-receipt")
    return violations
