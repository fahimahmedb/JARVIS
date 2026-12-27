"""M04 provenance -> M05 finish proof binding gate (chat.py caller journey).

DEV candidate for criterion ``V27-AI-M05-M04-M05-PROVENANCE-FINISH-c12de08d``
(references ``PRODUCT:F04`` and ``PRODUCT:F05``). Pure, standard-library only:
no network, no secrets, no production mutation, no product qualification claim.

What this module guarantees:

1. An **M04 provenance export receipt** (:func:`make_m04_export_receipt`) is a
   self-describing record that binds a journey, an M04 provenance payload and
   its SHA-256 digest into one integrity-checked receipt (``receipt_sha256``).
   The receipt is the only admitted source of the ``m04_provenance_sha256``
   value consumed by the M05 finish proof: a synthetic digest that is not
   backed by an export receipt is refused.
2. The **M05 finish proof** (:func:`build_finish_proof`) refuses candidate
   evidence lacking the M04 provenance digest binding. All provenance checks
   (presence, format, receipt integrity, payload and digest agreement) run
   *before* any finish-proof body is assembled, so a missing or mismatched
   digest fails closed before the finish proof exists.
3. The **chat.py caller journey** (:func:`run_chat_finish_journey`) mirrors the
   ``conversation`` / ``request`` receipt keys of
   ``deploy/conversation/chat.py``: it extracts the M04 provenance digest from
   the M04 export receipt, passes it into the M05 finish proof, and records
   *both* receipts (M04 export receipt and M05 finish proof) inside **one**
   journey record with exactly two recorded receipts.

Refusals (``BindingError.reason``), judged in this documented precedence order
(the first reason raised is the reported one):

  1. ``INPUT_INVALID``        - malformed value, bad type, non-relative path,
  2. ``PROVENANCE_MISSING``   - no M04 provenance digest supplied or no binding
                               field present on a finish proof,
  3. ``PROVENANCE_MALFORMED`` - digest present but not a lower-case SHA-256,
  4. ``RECEIPT_INVALID``      - M04 export receipt absent, unknown schema,
                               failed integrity re-check or bad structure,
  5. ``PROVENANCE_MISMATCH``  - digest does not agree with the receipt payload
                               or the finish-proof binding,
  6. ``EVIDENCE_INVALID``     - candidate evidence malformed or untargeted,
  7. ``JOURNEY_MISMATCH``    - journey id disagreement across records,
  8. ``MISMATCH``             - cross-record integrity failure (tampering).

Verification is total and deterministic: identical inputs yield byte-identical
records, and every verification re-derives each digest from the recorded
payload instead of trusting stored claims.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import re

CRITERION_ID = "V27-AI-M05-M04-M05-PROVENANCE-FINISH-c12de08d"
SCHEMA_EXPORT_RECEIPT = "V27-M04-PROVENANCE-EXPORT-RECEIPT/1"
SCHEMA_FINISH_PROOF = "V27-M05-FINISH-PROOF/1"
SCHEMA_JOURNEY = "V27-CHAT-M04-M05-JOURNEY/1"
TARGET_REFS = ("PRODUCT:F04", "PRODUCT:F05")
LOCAL_SCOPE = "local input readiness, not product qualification"
PROOF_STATUS = "TARGETED_PROOF"
M04_ROLE = "M04"
MAX_TEXT = 500
MAX_ID = 128

INPUT_INVALID = "INPUT_INVALID"
PROVENANCE_MISSING = "PROVENANCE_MISSING"
PROVENANCE_MALFORMED = "PROVENANCE_MALFORMED"
PROVENANCE_MISMATCH = "PROVENANCE_MISMATCH"
RECEIPT_INVALID = "RECEIPT_INVALID"
EVIDENCE_INVALID = "EVIDENCE_INVALID"
JOURNEY_MISMATCH = "JOURNEY_MISMATCH"
MISMATCH = "MISMATCH"
REASONS = (
    INPUT_INVALID, PROVENANCE_MISSING, PROVENANCE_MALFORMED,
    PROVENANCE_MISMATCH, RECEIPT_INVALID, EVIDENCE_INVALID,
    JOURNEY_MISMATCH, MISMATCH,
)

EVIDENCE_KEYS = frozenset({"journey_id", "criterion", "receipt_sha256",
                           "observed"})
RECEIPT_KEYS = frozenset({"schema", "role", "journey_id", "source_refs",
                          "provenance", "provenance_sha256",
                          "receipt_sha256"})
BINDING_KEYS = frozenset({"m04_provenance_sha256",
                          "m04_export_receipt_sha256"})
PROOF_KEYS = frozenset({"schema", "criterion_id", "scope",
                        "product_qualified", "target_refs", "status",
                        "journey_id", "candidate_evidence",
                        "provenance_binding", "evidence_path",
                        "proof_sha256"})
JOURNEY_KEYS = frozenset({"schema", "criterion_id", "scope",
                          "product_qualified", "journey_id", "conversation",
                          "request", "m04_export_receipt", "finish_proof",
                          "receipts", "receipt_count", "journey_sha256"})
JOURNEY_RECEIPT_KEYS = frozenset({"m04_export_receipt_sha256",
                                 "m05_finish_proof_sha256"})

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class BindingError(RuntimeError):
    """A refused M04-provenance -> M05-finish binding operation."""

    def __init__(self, reason: str, detail: str = ""):
        _require(reason in REASONS, INPUT_INVALID)
        self.reason = reason
        self.detail = detail
        super().__init__(reason if not detail else f"{reason}: {detail}")


def _require(condition, reason, detail=""):
    if not condition:
        raise BindingError(reason, detail)


def _is_sha256(value) -> bool:
    return type(value) is str and bool(_SHA256_RE.fullmatch(value))


def _has_text(value, *, max_chars=MAX_TEXT) -> bool:
    return (type(value) is str and bool(value.strip())
            and len(value) <= max_chars
            and not any(ch in value for ch in ("\x00", "\r", "\n")))


def _text(name, value, *, max_chars=MAX_TEXT, allow_empty=False):
    if allow_empty:
        _require(type(value) is str, INPUT_INVALID, name)
        _require(len(value) <= max_chars, INPUT_INVALID, name)
        _require(not any(ch in value for ch in ("\x00", "\r", "\n")),
                 INPUT_INVALID, name)
        return value
    _require(_has_text(value, max_chars=max_chars), INPUT_INVALID, name)
    return value


def canonical(value) -> str:
    """Deterministic, strict JSON encoding (sorted keys, no NaN)."""
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise BindingError(INPUT_INVALID, str(exc)) from exc


def sha256_hex(data: bytes) -> str:
    _require(type(data) is bytes, INPUT_INVALID, "bytes expected")
    return hashlib.sha256(data).hexdigest()


def provenance_digest(value) -> str:
    """SHA-256 of the canonical encoding of ``value``."""
    return sha256_hex(canonical(value).encode("utf-8"))


def _source_refs(source_refs, *, reason=INPUT_INVALID):
    _require(isinstance(source_refs, (list, tuple)) and len(source_refs) > 0,
             reason, "source_refs")
    seen = set()
    for ref in source_refs:
        _require(type(ref) is str and ref in TARGET_REFS, reason,
                 f"untargeted source ref: {ref!r}")
        _require(ref not in seen, reason, f"duplicate source ref: {ref}")
        seen.add(ref)
    return list(source_refs)


def _receipt_body(receipt) -> dict:
    return {k: v for k, v in receipt.items() if k != "receipt_sha256"}


# ---------------------------------------------------------------------------
# M04 provenance export receipt
# ---------------------------------------------------------------------------
def make_m04_export_receipt(journey_id, provenance, *,
                            source_refs=TARGET_REFS) -> dict:
    """Create the M04 export receipt carrying the provenance digest.

    The receipt is self-bound: ``receipt_sha256`` covers every other field,
    and ``provenance_sha256`` covers the canonical provenance payload. The
    finish proof later consumes ``provenance_sha256`` through this receipt
    only, so a digest without a receipt is never admissible.
    """
    jid = _text("journey_id", journey_id, max_chars=MAX_ID)
    _require(isinstance(provenance, Mapping) and len(provenance) > 0,
             INPUT_INVALID, "provenance payload must be a non-empty mapping")
    refs = _source_refs(source_refs)
    body = {
        "schema": SCHEMA_EXPORT_RECEIPT,
        "role": M04_ROLE,
        "journey_id": jid,
        "source_refs": refs,
        "provenance": dict(provenance),
        "provenance_sha256": provenance_digest(provenance),
    }
    receipt = dict(body)
    receipt["receipt_sha256"] = provenance_digest(body)
    return receipt


def verify_m04_export_receipt(receipt, *, journey_id, provenance_digest_):
    """Fail-closed verification of the M04 export receipt and its digest.

    ``provenance_digest_`` is the digest supplied by the caller (the value
    the chat.py caller would pass into the M05 finish proof). It must be
    present, well-formed and equal to the receipt's own provenance digest,
    which in turn must hash the receipt's recorded provenance payload.
    """
    jid = _text("journey_id", journey_id, max_chars=MAX_ID)
    if provenance_digest_ is None or provenance_digest_ == "":
        raise BindingError(PROVENANCE_MISSING, "M04 provenance digest absent")
    _require(_is_sha256(provenance_digest_), PROVENANCE_MALFORMED,
             "M04 provenance digest must be a lower-case SHA-256")
    _require(isinstance(receipt, Mapping), RECEIPT_INVALID,
             "M04 export receipt required")
    _require(set(receipt) == RECEIPT_KEYS, RECEIPT_INVALID,
             "M04 export receipt keys")
    _require(receipt.get("schema") == SCHEMA_EXPORT_RECEIPT, RECEIPT_INVALID,
             "receipt schema")
    _require(receipt.get("role") == M04_ROLE, RECEIPT_INVALID, "receipt role")
    _require(_is_sha256(receipt.get("receipt_sha256")), RECEIPT_INVALID,
             "receipt_sha256")
    _require(receipt.get("journey_id") == jid, JOURNEY_MISMATCH,
             "receipt journey_id")
    _source_refs(receipt.get("source_refs"), reason=RECEIPT_INVALID)
    provenance_payload = receipt.get("provenance")
    _require(isinstance(provenance_payload, Mapping)
             and len(provenance_payload) > 0, RECEIPT_INVALID,
             "receipt provenance payload")
    _require(receipt.get("provenance_sha256")
             == provenance_digest(provenance_payload),
             PROVENANCE_MISMATCH, "receipt provenance payload")
    _require(provenance_digest_ == receipt["provenance_sha256"],
             PROVENANCE_MISMATCH, "supplied digest vs receipt")
    _require(receipt["receipt_sha256"] == provenance_digest(_receipt_body(receipt)),
             RECEIPT_INVALID, "receipt integrity")
    return True


# ---------------------------------------------------------------------------
# Candidate evidence
# ---------------------------------------------------------------------------
def make_candidate_evidence(journey_id, criterion, receipt_sha256, observed):
    """Assemble one targeted candidate-evidence record for a journey."""
    return {
        "journey_id": journey_id,
        "criterion": criterion,
        "receipt_sha256": receipt_sha256,
        "observed": observed,
    }


def validate_candidate_evidence(candidate_evidence, journey_id):
    """Validate candidate evidence; never carries the provenance binding."""
    jid = _text("journey_id", journey_id, max_chars=MAX_ID)
    _require(isinstance(candidate_evidence, Mapping), EVIDENCE_INVALID,
             "candidate evidence must be a mapping")
    _require(frozenset(candidate_evidence) == EVIDENCE_KEYS,
             EVIDENCE_INVALID, "candidate evidence keys")
    _require(candidate_evidence.get("journey_id") == jid, JOURNEY_MISMATCH,
             "candidate evidence journey")
    _require(candidate_evidence.get("criterion") in TARGET_REFS,
             EVIDENCE_INVALID, "candidate evidence criterion")
    _require(_is_sha256(candidate_evidence.get("receipt_sha256")),
             EVIDENCE_INVALID, "candidate evidence receipt_sha256")
    _require(_has_text(candidate_evidence.get("observed")),
             EVIDENCE_INVALID, "candidate evidence observed")
    return dict(candidate_evidence)


def _evidence_path(value):
    if value == "":
        return value
    _require(_has_text(value), INPUT_INVALID, "evidence_path")
    _require(".." not in value.replace("\\", "/").split("/")
             and not value.startswith("/") and ":" not in value,
             INPUT_INVALID, "evidence_path must be relative")
    return value


# ---------------------------------------------------------------------------
# M05 finish proof bound to the M04 provenance digest
# ---------------------------------------------------------------------------
def build_finish_proof(candidate_evidence, *, journey_id,
                       m04_provenance_digest, m04_export_receipt,
                       evidence_path=""):
    """Build the M05 finish proof, bound to the M04 provenance digest.

    Precedence: journey id, then digest presence, then digest format, then
    receipt presence/verification, and only then candidate evidence. No
    finish-proof body is assembled before every provenance check passed, so a
    missing or mismatched M04 provenance digest fails closed *before* the
    finish proof.
    """
    jid = _text("journey_id", journey_id, max_chars=MAX_ID)
    # 1. fail closed before the finish proof exists
    if m04_provenance_digest is None or m04_provenance_digest == "":
        raise BindingError(PROVENANCE_MISSING,
                            "M04 provenance digest absent before finish proof")
    _require(_is_sha256(m04_provenance_digest), PROVENANCE_MALFORMED,
             "M04 provenance digest must be a lower-case SHA-256")
    # 2. the digest is only admitted through a verified M04 export receipt
    _require(m04_export_receipt is not None, RECEIPT_INVALID,
             "M04 export receipt required to back the provenance digest")
    verify_m04_export_receipt(m04_export_receipt, journey_id=jid,
                              provenance_digest_=m04_provenance_digest)
    # 3. only now is candidate evidence examined
    evidence = validate_candidate_evidence(candidate_evidence, journey_id=jid)
    path = _evidence_path(evidence_path)
    body = {
        "schema": SCHEMA_FINISH_PROOF,
        "criterion_id": CRITERION_ID,
        "scope": LOCAL_SCOPE,
        "product_qualified": False,
        "target_refs": list(TARGET_REFS),
        "status": PROOF_STATUS,
        "journey_id": jid,
        "candidate_evidence": evidence,
        "provenance_binding": {
            "m04_provenance_sha256": m04_provenance_digest,
            "m04_export_receipt_sha256": m04_export_receipt["receipt_sha256"],
        },
        "evidence_path": path,
    }
    proof = dict(body)
    proof["proof_sha256"] = provenance_digest(body)
    return proof


def verify_finish_proof(proof, *, m04_export_receipt=None) -> bool:
    """Verify a finish proof, including its M04 provenance binding.

    A proof lacking the ``provenance_binding`` mapping (or lacking either
    digest field) is refused with ``PROVENANCE_MISSING``: candidate evidence
    without the M04 provenance digest binding never verifies. When an M04
    export receipt is supplied, the binding is cross-checked against it.
    """
    _require(isinstance(proof, dict), INPUT_INVALID, "finish proof")
    _require(set(proof) == PROOF_KEYS, MISMATCH, "finish proof keys")
    _require(proof.get("schema") == SCHEMA_FINISH_PROOF, MISMATCH, "schema")
    _require(proof.get("criterion_id") == CRITERION_ID, MISMATCH, "criterion")
    _require(proof.get("scope") == LOCAL_SCOPE, MISMATCH, "scope")
    _require(proof.get("product_qualified") is False, MISMATCH,
             "product_qualified")
    _require(proof.get("status") == PROOF_STATUS, MISMATCH, "status")
    _require(proof.get("target_refs") == list(TARGET_REFS), MISMATCH,
             "target_refs")
    jid = _text("journey_id", proof.get("journey_id"), max_chars=MAX_ID)
    binding = proof.get("provenance_binding")
    _require(isinstance(binding, dict) and set(binding) == BINDING_KEYS,
             PROVENANCE_MISSING,
             "finish proof lacks the M04 provenance digest binding")
    digest = binding["m04_provenance_sha256"]
    _require(_is_sha256(digest), PROVENANCE_MALFORMED,
             "bound M04 provenance digest")
    _require(_is_sha256(binding["m04_export_receipt_sha256"]),
             RECEIPT_INVALID, "bound M04 export receipt hash")
    validate_candidate_evidence(proof.get("candidate_evidence"),
                                journey_id=jid)
    _evidence_path(proof.get("evidence_path"))
    _require(_is_sha256(proof.get("proof_sha256")), MISMATCH,
             "proof_sha256")
    body = {k: v for k, v in proof.items() if k != "proof_sha256"}
    _require(proof["proof_sha256"] == provenance_digest(body), MISMATCH,
             "proof digest")
    if m04_export_receipt is not None:
        verify_m04_export_receipt(m04_export_receipt, journey_id=jid,
                                  provenance_digest_=digest)
        _require(m04_export_receipt["receipt_sha256"]
                 == binding["m04_export_receipt_sha256"],
                 PROVENANCE_MISMATCH, "export receipt binding")
    return True


# ---------------------------------------------------------------------------
# chat.py caller journey: one journey, both receipts
# ---------------------------------------------------------------------------
def run_chat_finish_journey(journey_id, candidate_evidence,
                            m04_export_receipt, *, conversation="",
                            request=""):
    """chat.py-side caller: pass the M04 provenance digest into the finish
    proof and record both receipts in one journey record.

    Mirrors the ``conversation`` / ``request`` keys used by the turn receipt
    of ``deploy/conversation/chat.py``. The digest is *read from the M04
    export receipt* (never invented): without the receipt no journey can be
    recorded, and the finish proof refuses any digest the receipt does not
    carry.
    """
    jid = _text("journey_id", journey_id, max_chars=MAX_ID)
    conv = _text("conversation", conversation, allow_empty=True,
                 max_chars=MAX_ID)
    req = _text("request", request, allow_empty=True, max_chars=MAX_ID)
    _require(isinstance(m04_export_receipt, Mapping), RECEIPT_INVALID,
             "chat caller needs an M04 export receipt")
    digest = m04_export_receipt.get("provenance_sha256")
    if digest is None or digest == "":
        raise BindingError(PROVENANCE_MISSING,
                            "M04 export receipt carries no provenance digest")
    proof = build_finish_proof(
        candidate_evidence, journey_id=jid, m04_provenance_digest=digest,
        m04_export_receipt=m04_export_receipt,
    )
    body = {
        "schema": SCHEMA_JOURNEY,
        "criterion_id": CRITERION_ID,
        "scope": LOCAL_SCOPE,
        "product_qualified": False,
        "journey_id": jid,
        "conversation": conv,
        "request": req,
        "m04_export_receipt": dict(m04_export_receipt),
        "finish_proof": proof,
        "receipts": {
            "m04_export_receipt_sha256": m04_export_receipt["receipt_sha256"],
            "m05_finish_proof_sha256": proof["proof_sha256"],
        },
        "receipt_count": 2,
    }
    journey = dict(body)
    journey["journey_sha256"] = provenance_digest(body)
    return journey


def verify_finish_journey(journey, *, journey_id=None) -> bool:
    """Verify one journey records both receipts and the provenance binding."""
    _require(isinstance(journey, dict), INPUT_INVALID, "journey")
    _require(set(journey) == JOURNEY_KEYS, MISMATCH, "journey keys")
    _require(journey.get("schema") == SCHEMA_JOURNEY, MISMATCH, "schema")
    _require(journey.get("criterion_id") == CRITERION_ID, MISMATCH,
             "criterion")
    _require(journey.get("scope") == LOCAL_SCOPE, MISMATCH, "scope")
    _require(journey.get("product_qualified") is False, MISMATCH,
             "product_qualified")
    jid = _text("journey_id", journey.get("journey_id"), max_chars=MAX_ID)
    if journey_id is not None:
        _require(jid == _text("journey_id", journey_id, max_chars=MAX_ID),
                 JOURNEY_MISMATCH, "journey id")
    _text("conversation", journey.get("conversation"), allow_empty=True,
          max_chars=MAX_ID)
    _text("request", journey.get("request"), allow_empty=True,
          max_chars=MAX_ID)
    proof = journey.get("finish_proof")
    receipt = journey.get("m04_export_receipt")
    verify_finish_proof(proof, m04_export_receipt=receipt)
    _require(proof["journey_id"] == jid, JOURNEY_MISMATCH,
             "finish proof journey")
    verify_m04_export_receipt(
        receipt, journey_id=jid,
        provenance_digest_=proof["provenance_binding"]["m04_provenance_sha256"],
    )
    receipts = journey.get("receipts")
    _require(isinstance(receipts, dict)
             and frozenset(receipts) == JOURNEY_RECEIPT_KEYS, MISMATCH,
             "journey receipts")
    _require(receipts["m04_export_receipt_sha256"] == receipt["receipt_sha256"],
             MISMATCH, "M04 receipt not recorded as given")
    _require(receipts["m05_finish_proof_sha256"] == proof["proof_sha256"],
             MISMATCH, "M05 proof not recorded as given")
    _require(journey.get("receipt_count") == 2, MISMATCH,
             "exactly two receipts must be recorded")
    _require(_is_sha256(journey.get("journey_sha256")), MISMATCH,
             "journey_sha256")
    body = {k: v for k, v in journey.items() if k != "journey_sha256"}
    _require(journey["journey_sha256"] == provenance_digest(body), MISMATCH,
             "journey digest")
    return True
