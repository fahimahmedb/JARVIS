"""M03 isolated fixture adapter consuming the verified B36-R07-CROSS-ROLE-ACK receipt.

Scope is ``DEV_CANDIDATE_ONLY``: pure stdlib, no shared runtime import, no I/O, no
thread, no clock, no network. The adapter reads the already verified local fixture
receipt delivered for task ``B36-R07-CROSS-ROLE-ACK`` and turns it into an
advice-only readback for the M03 consumer.

PRODUCT:F03 applied here: a false receipt is refused, the useful action (the single
verified readback) is pursued exactly once, advice and effect are separated, and the
result is compared to a witness at constant envelope (:data:`WITNESS_ENVELOPE`).

Hard limits of this lot, enforced as refusals instead of documentation:

* the previous B36 task is never re-run (``do_not_replay_local``),
* no effect is ever performed here (advice only),
* no product or native qualification is claimable from a local fixture,
* the original evidence digest, project/right scope and explicit unknowns are
  preserved verbatim, never re-derived or upgraded.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json

TASK_ID = "B36-R07-CROSS-ROLE-ACK"
RECEIPT_REF = "B36-RECEIPT.json"
ROLE = "R07"
BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"

# Preserved original evidence digests, carried unchanged from the verified receipt.
RECEIPT_DOCUMENT_SHA256 = "7eb85714e1ffe93a616344e8620b94e677bc5e4194fa73f8d2e45969fa874db3"
EVIDENCE_SHA256 = "87db97259a3861a9113963b25ae5de0f02b4fa751072022c3e9fd6140be428c6"
ARCHIVE_SHA256 = "363ce7a88e8897d0fa8c010800233cd536bc5f8c055b9662e2d4a3d02eb9695a"
LOG_SHA256 = "e462b96fe3288c1d99f296d0e90054f2a3e3d5ab5cb15222e4052677be9efaac"
ARCHIVE_LIBRARY_ID = "libfile_29feb3bd90988191a38356f26f7a1d61"
TEST_COUNT = 19

# Preserved scope and admission facts.
STATE = "DONE_LOCAL"
SCOPE_STATE = "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED"
CONSUMER_ACK = "PENDING"
GRANT_USD = 0
DO_NOT_REPLAY_LOCAL = True
NAMESPACE_VERIFIED = False
PRODUCT_QUALIFIED = False
AUTHORITATIVE_LIVE_BINDING = False
SOURCE_MAP_ROWS = ("F03", "F15", "F20", "F30")
SOURCE_REFS = ("PRODUCT:F03", "PRODUCT:F15", "PRODUCT:F20", "PRODUCT:F30", "INT:INT07")

# Project/right scope preserved from the two source documents.
PROJECT_SCOPE = "local input readiness, not product qualification"
RIGHT_SCOPE = "DEV_CANDIDATE_ONLY"
PROHIBITED = ("production", "native qualification without native test",
              "paid beyond watchdog", "legacy replay")

# Explicit unknowns: stated, never silently upgraded into claims.
EXPLICIT_UNKNOWNS = (
    "authoritative_live_binding=NOT_AUTHORITATIVE",
    "namespace_verified=NOT_VERIFIED",
    "product_qualified=NOT_QUALIFIED",
    "consumer_ack=PENDING",
    "live_binding=UNKNOWN",
    "native_qualification=UNKNOWN",
    "product_runtime_qualification=UNKNOWN",
)

# The exact receipt entry as delivered (byte-reproduced by receipt_document()).
VERIFIED_RECEIPT = {
    "authoritative_live_binding": False,
    "base_sha": "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d",
    "consumer_ack": "PENDING",
    "do_not_replay_local": True,
    "grant_usd": 0,
    "namespace_verified": False,
    "owned_paths": [],
    "product_qualified": False,
    "proofs": [{
        "archive_library_id": "libfile_29feb3bd90988191a38356f26f7a1d61",
        "archive_sha256": "363ce7a88e8897d0fa8c010800233cd536bc5f8c055b9662e2d4a3d02eb9695a",
        "log_sha256": "e462b96fe3288c1d99f296d0e90054f2a3e3d5ab5cb15222e4052677be9efaac",
        "receipt": "B36-RECEIPT.json",
        "receipt_sha256": "87db97259a3861a9113963b25ae5de0f02b4fa751072022c3e9fd6140be428c6",
        "test_count": 19,
    }],
    "role": "R07",
    "scope_state": "DONE_LOCAL_NOT_LIVE_NOT_QUALIFIED",
    "source_map_rows": ["F03", "F15", "F20", "F30"],
    "source_refs": ["PRODUCT:F03", "PRODUCT:F15", "PRODUCT:F20", "PRODUCT:F30", "INT:INT07"],
    "state": "DONE_LOCAL",
    "task_id": "B36-R07-CROSS-ROLE-ACK",
}

SUBJECT_FIELDS = ("task_id", "role")
EVIDENCE_FIELDS = ("archive_library_id", "archive_sha256", "log_sha256",
                   "receipt", "receipt_sha256", "test_count")
ADMISSION_FIELDS = ("authoritative_live_binding", "consumer_ack", "do_not_replay_local",
                    "grant_usd", "namespace_verified", "owned_paths", "product_qualified",
                    "scope_state", "source_map_rows", "source_refs", "state")

# Verdict vocabulary.
ADMITTED = "ADMITTED"
REFUSED = "REFUSED"
UNKNOWN = "UNKNOWN"

VERIFIED_READBACK = "VERIFIED_READBACK"
NO_CHANGE_REQUIRED = "NO_CHANGE_REQUIRED"
MISSING_SOURCE = "MISSING_SOURCE"
SOURCE_REVOKED = "SOURCE_REVOKED"
SOURCE_STALE = "SOURCE_STALE"
FAKE_RECEIPT_REFUSED = "FAKE_RECEIPT_REFUSED"
CONFLICTING_RECEIPT_REFUSED = "CONFLICTING_RECEIPT_REFUSED"

READBACK_ONCE = "READBACK_ONCE"
IDEMPOTENT_READBACK = "IDEMPOTENT_READBACK"
NO_USEFUL_ACTION = "NO_USEFUL_ACTION"

UNKNOWN_NOT_CONSUMED = ("source=UNREAD", "receipt=UNKNOWN", "evidence=UNKNOWN")


class Refusal(RuntimeError):
    """Local protocol refusal. Advice-only surface: a refusal is never an effect."""


def hex64(value) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def _norm(value):
    """JSON-shaped value to a hashable, comparable shape (lists become tuples)."""
    if isinstance(value, list):
        return tuple(_norm(item) for item in value)
    if isinstance(value, dict):
        return {key: _norm(val) for key, val in value.items()}
    return value


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def receipt_document(receipt: dict | None = None) -> bytes:
    """Exact receipt document bytes for one receipt entry (fixture builder)."""
    entry = VERIFIED_RECEIPT if receipt is None else receipt
    return canonical_json({"deps": {TASK_ID: entry}, "scope": PROJECT_SCOPE}).encode("ascii")


def verified_document() -> bytes:
    """The exact verified artifact; refuses to build anything but the pinned bytes."""
    payload = receipt_document(VERIFIED_RECEIPT)
    if hashlib.sha256(payload).hexdigest() != RECEIPT_DOCUMENT_SHA256:
        raise Refusal("FIXTURE_DIGEST_DRIFT")
    return payload


def preserved_evidence() -> tuple:
    """Original evidence record, preserved verbatim (cross-platform evidence included)."""
    return (
        ("archive_library_id", ARCHIVE_LIBRARY_ID),
        ("archive_sha256", ARCHIVE_SHA256),
        ("log_sha256", LOG_SHA256),
        ("receipt", RECEIPT_REF),
        ("receipt_sha256", EVIDENCE_SHA256),
        ("test_count", TEST_COUNT),
    )


def preserved_flags() -> tuple:
    """Project/right scope and admission facts, preserved verbatim."""
    return (
        ("authoritative_live_binding", AUTHORITATIVE_LIVE_BINDING),
        ("consumer_ack", CONSUMER_ACK),
        ("do_not_replay_local", DO_NOT_REPLAY_LOCAL),
        ("grant_usd", GRANT_USD),
        ("namespace_verified", NAMESPACE_VERIFIED),
        ("owned_paths", ()),
        ("product_qualified", PRODUCT_QUALIFIED),
        ("scope_state", SCOPE_STATE),
        ("source_map_rows", _norm(VERIFIED_RECEIPT["source_map_rows"])),
        ("source_refs", _norm(VERIFIED_RECEIPT["source_refs"])),
        ("state", STATE),
    )


@dataclass(frozen=True)
class Source:
    """Delivery state of one presented receipt document.

    ``pinned_sha256`` is what was verified when the source was bound; payload drift
    after that binding is staleness, not a new receipt.
    """

    ref: str
    payload: bytes | None
    pinned_sha256: str | None
    base_sha: str
    revoked: bool = False

    @classmethod
    def verified(cls) -> "Source":
        payload = verified_document()
        return cls(RECEIPT_REF, payload, hashlib.sha256(payload).hexdigest(), BASE_SHA, False)

    @classmethod
    def present(cls, payload: bytes, base_sha: str = BASE_SHA, revoked: bool = False,
                ref: str = RECEIPT_REF) -> "Source":
        raw = bytes(payload)
        return cls(ref, raw, hashlib.sha256(raw).hexdigest(), base_sha, revoked)

    @classmethod
    def missing(cls, base_sha: str = BASE_SHA, ref: str = RECEIPT_REF) -> "Source":
        return cls(ref, None, None, base_sha, False)


# Constant witness envelope: every verdict, admitted or refused, is observed through
# exactly this shape. A verdict that does not fit is itself refused (ENVELOPE_DRIFT).
_ENVELOPE_WITNESS = (
    ("task_id", "str"),
    ("verdict", "str"),
    ("status", "str"),
    ("detail", "str?"),
    ("evidence_sha256", "hex64?"),
    ("evidence", "pairs"),
    ("source_sha256", "hex64?"),
    ("project_scope", "str"),
    ("right_scope", "str"),
    ("flags", "pairs"),
    ("unknowns", "strs"),
    ("useful_action", "str"),
    ("effects", "empty"),
)
WITNESS_ENVELOPE = tuple("%s:%s" % (name, kind) for name, kind in _ENVELOPE_WITNESS)

_KINDS = {
    "str": lambda v: isinstance(v, str) and bool(v),
    "str?": lambda v: v is None or (isinstance(v, str) and bool(v)),
    "hex64?": lambda v: v is None or hex64(v),
    "pairs": lambda v: (isinstance(v, tuple)
                        and all(isinstance(p, tuple) and len(p) == 2 and isinstance(p[0], str)
                                for p in v)),
    "strs": lambda v: isinstance(v, tuple) and bool(v) and all(isinstance(s, str) and s for s in v),
    "empty": lambda v: v == (),
}


def envelope(readback: "Readback") -> tuple:
    """Witness comparison at constant envelope: observed shape == :data:`WITNESS_ENVELOPE`."""
    for name, kind in _ENVELOPE_WITNESS:
        if not hasattr(readback, name) or not _KINDS[kind](getattr(readback, name)):
            raise Refusal("ENVELOPE_DRIFT")
    return WITNESS_ENVELOPE


@dataclass(frozen=True)
class Readback:
    """Advice-only verdict. No field ever carries an effect or a qualification claim."""

    task_id: str
    verdict: str
    status: str
    detail: str | None
    evidence_sha256: str | None
    evidence: tuple
    source_sha256: str | None
    project_scope: str
    right_scope: str
    flags: tuple
    unknowns: tuple
    useful_action: str
    effects: tuple = ()


def _verdict(verdict, status, detail, source_sha256=None, evidence_sha256=None,
             evidence=(), flags=(), unknowns=UNKNOWN_NOT_CONSUMED,
             useful_action=NO_USEFUL_ACTION) -> Readback:
    return Readback(
        task_id=TASK_ID, verdict=verdict, status=status, detail=detail,
        evidence_sha256=evidence_sha256, evidence=evidence,
        source_sha256=source_sha256, project_scope=PROJECT_SCOPE, right_scope=RIGHT_SCOPE,
        flags=flags, unknowns=unknowns, useful_action=useful_action, effects=())


class ReceiptConsumer:
    """Consumes the verified B36 local fixture receipt once, advice only.

    One consumer performs at most one useful action (the verified readback); any
    further delivery of the same receipt is served idempotently as
    ``NO_CHANGE_REQUIRED`` and never repeats the useful action.
    """

    def __init__(self, source: Source | None = None):
        self._source = Source.verified() if source is None else source
        self._readback = None
        self.attempts = 0
        self.useful_actions = 0
        self.duplicates = 0
        self.refusals = 0
        self.unknown_verdicts = 0
        self.effects = 0  # always 0: nothing here may produce an effect

    # --- advice/effect separation, replay and qualification guards -----------------
    def consume(self, source: Source | None = None, *, replay: bool = False,
                effect=None, claim=None) -> Readback:
        """Read one presented receipt and return the constant-envelope readback."""
        if replay:
            raise Refusal("DO_NOT_REPLAY_LOCAL")
        if effect is not None:
            raise Refusal("ADVICE_ONLY_NO_EFFECT")
        if claim is not None:
            raise Refusal("QUALIFICATION_NOT_CLAIMABLE")
        self.attempts += 1
        readback = self._read(self._source if source is None else source)
        envelope(readback)
        if readback.verdict == REFUSED:
            self.refusals += 1
        elif readback.verdict == UNKNOWN:
            self.unknown_verdicts += 1
        return readback

    def readback(self) -> Readback | None:
        """Idempotent readback: always the same preserved readback object, or None."""
        return self._readback

    def ack_state(self) -> str:
        """Cross-role ack stays PENDING: recording it would be an effect."""
        return CONSUMER_ACK

    def record_ack(self, *_args, **_kwargs):
        raise Refusal("ADVICE_ONLY_NO_EFFECT")

    def apply_effect(self, *_args, **_kwargs):
        raise Refusal("ADVICE_ONLY_NO_EFFECT")

    def qualify(self, _level=None, **_kwargs):
        raise Refusal("QUALIFICATION_NOT_CLAIMABLE")

    # --- pure validation ----------------------------------------------------------
    def _read(self, source: Source) -> Readback:
        if source.ref != RECEIPT_REF:
            # Foreign receipt reference: refused without echoing anything from it.
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "SUBJECT_MISMATCH")
        if source.payload is None:
            return _verdict(UNKNOWN, MISSING_SOURCE, "MISSING_ARTIFACT", unknowns=UNKNOWN_NOT_CONSUMED)
        source_sha = hashlib.sha256(source.payload).hexdigest()
        if source.revoked:
            return _verdict(REFUSED, SOURCE_REVOKED, "REVOKED_RIGHT", source_sha256=source_sha)
        if source.pinned_sha256 is None or source.pinned_sha256 != source_sha:
            return _verdict(REFUSED, SOURCE_STALE, "SOURCE_DIGEST_DRIFT", source_sha256=source_sha)
        if source.base_sha != BASE_SHA:
            return _verdict(REFUSED, SOURCE_STALE, "SOURCE_BASE_DRIFT", source_sha256=source_sha)

        try:
            document = _norm(json.loads(source.payload.decode("utf-8")))
        except (UnicodeDecodeError, ValueError):
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "MALFORMED_DOCUMENT", source_sha256=source_sha)
        if not isinstance(document, dict) or set(document) != {"deps", "scope"}:
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "NOT_EXACT_ARTIFACT", source_sha256=source_sha)
        if document["scope"] != PROJECT_SCOPE:
            return _verdict(REFUSED, CONFLICTING_RECEIPT_REFUSED, "PROJECT_SCOPE_DIVERGENCE",
                            source_sha256=source_sha)
        deps = document["deps"]
        if not isinstance(deps, dict) or set(deps) != {TASK_ID}:
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "SUBJECT_MISMATCH", source_sha256=source_sha)

        receipt = deps[TASK_ID]
        expected = _norm(VERIFIED_RECEIPT)
        if not isinstance(receipt, dict):
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "NOT_EXACT_ARTIFACT", source_sha256=source_sha)
        if set(receipt) != set(expected):
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "NOT_EXACT_ARTIFACT", source_sha256=source_sha)
        if any(receipt[field] != expected[field] for field in SUBJECT_FIELDS):
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "SUBJECT_MISMATCH", source_sha256=source_sha)
        if receipt["base_sha"] != BASE_SHA:
            return _verdict(REFUSED, SOURCE_STALE, "RECEIPT_BASE_DRIFT", source_sha256=source_sha)
        proofs = receipt.get("proofs")
        evidence_ok = (isinstance(proofs, tuple) and len(proofs) == 1 and isinstance(proofs[0], dict)
                       and set(proofs[0]) == set(EVIDENCE_FIELDS)
                       and all(proofs[0][field] == expected["proofs"][0][field]
                               for field in EVIDENCE_FIELDS))
        if not evidence_ok:
            return _verdict(REFUSED, FAKE_RECEIPT_REFUSED, "EVIDENCE_MISMATCH", source_sha256=source_sha)
        if any(receipt[field] != expected[field] for field in ADMISSION_FIELDS):
            return _verdict(REFUSED, CONFLICTING_RECEIPT_REFUSED, "ADMISSION_DIVERGENCE",
                            source_sha256=source_sha)

        evidence = preserved_evidence()
        flags = preserved_flags()
        if self._readback is not None:
            # Duplicate delivery of the exact same receipt: idempotent readback, no
            # second useful action, no double integration (F03).
            self.duplicates += 1
            return replace(self._readback, status=NO_CHANGE_REQUIRED, detail="DUPLICATE_RECEIPT",
                           useful_action=IDEMPOTENT_READBACK)
        self.useful_actions = 1
        self._readback = _verdict(
            ADMITTED, VERIFIED_READBACK, None, source_sha256=source_sha,
            evidence_sha256=EVIDENCE_SHA256, evidence=evidence, flags=flags,
            unknowns=EXPLICIT_UNKNOWNS, useful_action=READBACK_ONCE)
        return self._readback
