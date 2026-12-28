"""Bind the M02 grounding provenance digest into M04 file-acceptance receipts.

The named integration targets ``M02 grounding result`` and ``M04 file
acceptance receipt`` live on opposite sides of the M02/M04 boundary.  This
module implements the narrow handoff between them without importing, mutating
or inventing either component:

1. ``file_acceptance_caller`` validates the file request and the M02 grounding
   result -- schema, content identity, grounding flag, answer digest, file
   binding, and the provenance digest recomputed from the M02 source refs;
2. only then does it invoke the M04 receipt factory, with deep copies of both
   immutable inputs;
3. it admits only a receipt carrying the exact M02 provenance digest, the exact
   grounding id, the exact source refs derived from the M02 spans, and the
   exact file binding of the request.

An M02 grounding result missing its provenance digest never reaches the
factory and no acceptance receipt is emitted.  A receipt that omits or mutates
the M02 provenance digest is refused with a stable machine-readable reason, so
the sibling regression tests fail if either check is weakened.

The provenance digest mirrors the byte scheme of
``candidate_next/m02/v27_m02_m04_grounding_provenance_caller_journey_gate.py``:
one digest per source span over ``f"{path}:{sha256}:{source_ref}"``, joined
by ``|`` in ascending path order and hashed once more.

Pure stdlib Python.  No I/O, network, wall clock, randomness, model call,
production mutation, secret, or product-qualification claim (PRODUCT:F02,
PRODUCT:F04).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
import hashlib
import hmac
import json
import re
from typing import Any

SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F04")

FILE_REQUEST_SCHEMA = "JARVIS-M04-FILE-ACCEPTANCE-REQUEST/1"
M02_GROUNDING_SCHEMA = "JARVIS-M02-GROUNDING-RESULT/1"
RECEIPT_SCHEMA = "JARVIS-M04-FILE-ACCEPTANCE-RECEIPT/1"
CALLER_RESULT_SCHEMA = "JARVIS-M04-FILE-ACCEPTANCE-CALLER-RESULT/1"

ACCEPTED = "ACCEPTED"
REFUSED = "REFUSED"

FILE_REQUEST_FIELDS = frozenset({"schema", "file_id", "file_sha256"})
M02_GROUNDING_FIELDS = frozenset(
    {
        "schema",
        "grounding_id",
        "file_id",
        "file_sha256",
        "answer",
        "answer_sha256",
        "grounded",
        "spans",
        "provenance_digest",
    }
)
SPAN_FIELDS = frozenset({"path", "sha256", "source_ref"})
RECEIPT_FIELDS = frozenset(
    {
        "schema",
        "receipt_id",
        "file_id",
        "file_sha256",
        "grounding_id",
        "provenance_digest",
        "source_refs",
    }
)

MAX_FILE_ID = 64
MAX_SPAN_PATH = 4096
MAX_SOURCE_REF = 256

REASON_FILE_INVALID = "FILE_ACCEPTANCE_REQUEST_INVALID"
REASON_MISSING_M02 = "MISSING_M02_GROUNDING_RESULT"
REASON_M02_INVALID = "M02_GROUNDING_RESULT_INVALID"
REASON_GROUNDING_ID = "M02_GROUNDING_ID_MISMATCH"
REASON_NOT_GROUNDED = "M02_CONTEXT_NOT_GROUNDED"
REASON_ANSWER_MISMATCH = "M02_ANSWER_DIGEST_MISMATCH"
REASON_DIGEST_MISSING = "M02_PROVENANCE_DIGEST_MISSING"
REASON_DIGEST_MISMATCH = "M02_PROVENANCE_DIGEST_MISMATCH"
REASON_M02_FILE_MISMATCH = "M02_GROUNDING_FILE_MISMATCH"
REASON_FACTORY_INVALID = "M04_RECEIPT_FACTORY_INVALID"
REASON_RECEIPT_INVALID = "M04_ACCEPTANCE_RECEIPT_INVALID"
REASON_RECEIPT_DIGEST_MISSING = "M04_RECEIPT_PROVENANCE_DIGEST_MISSING"
REASON_RECEIPT_DIGEST_MISMATCH = "M04_RECEIPT_PROVENANCE_DIGEST_MISMATCH"
REASON_RECEIPT_SOURCE_REFS_MISMATCH = "M04_RECEIPT_SOURCE_REFS_MISMATCH"
REASON_RECEIPT_GROUNDING_MISMATCH = "M04_RECEIPT_GROUNDING_ID_MISMATCH"
REASON_RECEIPT_FILE_MISMATCH = "M04_ACCEPTANCE_FILE_MISMATCH"
REASON_RECEIPT_ID_MISMATCH = "M04_ACCEPTANCE_RECEIPT_ID_MISMATCH"

_FILE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class AcceptanceRefusal(ValueError):
    """Fail-closed boundary error with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}")


def canonical(value: Any) -> str:
    """Return byte-stable JSON, rejecting NaN and non-JSON values."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _as_dict(value: Any, name: str) -> dict:
    """Return a plain str-keyed dict, or raise ``ValueError``."""

    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be a mapping")
    try:
        result = dict(value)
    except (TypeError, ValueError, RuntimeError) as exc:
        raise ValueError(f"{name} must be a plain mapping") from exc
    if any(type(key) is not str for key in result):
        raise ValueError(f"{name} keys must be strings")
    return result


def _valid_file_id(value: Any) -> bool:
    return type(value) is str and _FILE_ID_RE.fullmatch(value) is not None


def _valid_hash(value: Any) -> bool:
    return type(value) is str and _HASH_RE.fullmatch(value) is not None


def _receipt_id(payload: Mapping[str, Any]) -> str:
    """Content-derived receipt identity over every receipt field but itself."""

    return sha256_text(canonical(payload))


def _validated_spans(spans: Any) -> list[dict]:
    """Return detached, fully validated M02 source spans, or raise ValueError."""

    if type(spans) is not list:
        raise ValueError("spans must be a list")
    if not spans:
        raise ValueError("spans must be a non-empty list")
    validated: list[dict] = []
    seen: set[str] = set()
    for span in spans:
        item = _as_dict(span, "span")
        if set(item) != SPAN_FIELDS:
            raise ValueError(
                "each span must contain exactly path, sha256 and source_ref"
            )
        path = item["path"]
        if (
            type(path) is not str
            or not path
            or len(path) > MAX_SPAN_PATH
            or "\x00" in path
        ):
            raise ValueError("span path must be a non-empty bounded string")
        if not _valid_hash(item["sha256"]):
            raise ValueError(
                "span sha256 must be exactly 64 lowercase hexadecimal characters"
            )
        source_ref = item["source_ref"]
        if (
            type(source_ref) is not str
            or not source_ref
            or len(source_ref) > MAX_SOURCE_REF
        ):
            raise ValueError("span source_ref must be a non-empty bounded string")
        if path in seen:
            raise ValueError("span paths must be unique")
        seen.add(path)
        validated.append(
            {
                "path": path,
                "sha256": item["sha256"],
                "source_ref": source_ref,
            }
        )
    return validated


def provenance_digest(spans: Any) -> str:
    """Recompute the M02 provenance digest from raw source spans.

    The byte scheme mirrors the M02 gate: one digest per span over
    ``f"{path}:{sha256}:{source_ref}"``, joined by ``|`` in ascending path
    order and hashed once more.  Invalid spans raise ``ValueError``.
    """

    validated = _validated_spans(spans)
    parts = [
        hashlib.sha256(
            f"{span['path']}:{span['sha256']}:{span['source_ref']}".encode("utf-8")
        ).hexdigest()
        for span in sorted(validated, key=lambda span: span["path"])
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def source_refs_from_spans(spans: Any) -> list[str]:
    """Sorted unique source refs derived from validated M02 spans."""

    return sorted({span["source_ref"] for span in _validated_spans(spans)})


def _validate_file_request(file_request: Any) -> dict:
    if file_request is None:
        raise AcceptanceRefusal(
            REASON_FILE_INVALID, "a file request is required"
        )
    try:
        value = _as_dict(file_request, "file request")
    except ValueError as exc:
        raise AcceptanceRefusal(REASON_FILE_INVALID, str(exc)) from exc
    missing = sorted(FILE_REQUEST_FIELDS - set(value))
    extra = sorted(set(value) - FILE_REQUEST_FIELDS)
    if missing or extra:
        raise AcceptanceRefusal(
            REASON_FILE_INVALID,
            f"file request fields mismatch: missing={missing}, unexpected={extra}",
        )
    if value["schema"] != FILE_REQUEST_SCHEMA:
        raise AcceptanceRefusal(
            REASON_FILE_INVALID, "unexpected file request schema"
        )
    if not _valid_file_id(value["file_id"]):
        raise AcceptanceRefusal(
            REASON_FILE_INVALID,
            "file_id must be 1-64 lowercase id characters",
        )
    if not _valid_hash(value["file_sha256"]):
        raise AcceptanceRefusal(
            REASON_FILE_INVALID,
            "file_sha256 must be exactly 64 lowercase hexadecimal characters",
        )
    try:
        canonical(value)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise AcceptanceRefusal(
            REASON_FILE_INVALID, "file request must be canonical JSON"
        ) from exc
    return deepcopy(value)


def m02_grounding_result_id(result: Mapping[str, Any]) -> str:
    """Digest every M02 grounding result field except its self-referential id."""

    try:
        value = _as_dict(result, "M02 grounding result")
    except ValueError as exc:
        raise AcceptanceRefusal(REASON_M02_INVALID, str(exc)) from exc
    payload = {key: item for key, item in value.items() if key != "grounding_id"}
    try:
        return sha256_text(canonical(payload))
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise AcceptanceRefusal(
            REASON_M02_INVALID, "M02 grounding result must be canonical JSON"
        ) from exc


def _validate_m02(m02_grounding_result: Any) -> dict:
    if not isinstance(m02_grounding_result, Mapping):
        raise AcceptanceRefusal(
            REASON_M02_INVALID, "M02 grounding result must be a mapping"
        )
    try:
        value = _as_dict(m02_grounding_result, "M02 grounding result")
    except ValueError as exc:
        raise AcceptanceRefusal(REASON_M02_INVALID, str(exc)) from exc
    if value.get("provenance_digest") is None:
        raise AcceptanceRefusal(
            REASON_DIGEST_MISSING,
            "M02 grounding result must carry a provenance digest",
        )
    missing = sorted(M02_GROUNDING_FIELDS - set(value))
    extra = sorted(set(value) - M02_GROUNDING_FIELDS)
    if missing or extra:
        raise AcceptanceRefusal(
            REASON_M02_INVALID,
            f"M02 grounding result fields mismatch: missing={missing}, "
            f"unexpected={extra}",
        )
    if value["schema"] != M02_GROUNDING_SCHEMA:
        raise AcceptanceRefusal(
            REASON_M02_INVALID, "unexpected M02 grounding schema"
        )
    if not _valid_file_id(value["file_id"]):
        raise AcceptanceRefusal(
            REASON_M02_INVALID,
            "file_id must be 1-64 lowercase id characters",
        )
    if not _valid_hash(value["file_sha256"]):
        raise AcceptanceRefusal(
            REASON_M02_INVALID,
            "file_sha256 must be exactly 64 lowercase hexadecimal characters",
        )
    answer = value["answer"]
    if type(answer) is not str or not answer:
        raise AcceptanceRefusal(
            REASON_M02_INVALID, "answer must be a non-empty string"
        )
    if not _valid_hash(value["answer_sha256"]):
        raise AcceptanceRefusal(
            REASON_M02_INVALID,
            "answer_sha256 must be exactly 64 lowercase hexadecimal characters",
        )
    if not hmac.compare_digest(sha256_text(answer), value["answer_sha256"]):
        raise AcceptanceRefusal(
            REASON_ANSWER_MISMATCH, "answer_sha256 does not match answer"
        )
    if type(value["grounded"]) is not bool:
        raise AcceptanceRefusal(REASON_M02_INVALID, "grounded must be boolean")
    declared = value["provenance_digest"]
    if not _valid_hash(declared):
        raise AcceptanceRefusal(
            REASON_DIGEST_MISMATCH,
            "provenance digest must be exactly 64 lowercase hexadecimal characters",
        )
    try:
        recomputed = provenance_digest(value["spans"])
    except ValueError as exc:
        raise AcceptanceRefusal(REASON_M02_INVALID, str(exc)) from exc
    if not hmac.compare_digest(recomputed, declared):
        raise AcceptanceRefusal(
            REASON_DIGEST_MISMATCH,
            "provenance digest does not match the M02 source refs",
        )
    if not _valid_hash(value["grounding_id"]):
        raise AcceptanceRefusal(
            REASON_M02_INVALID,
            "grounding_id must be exactly 64 lowercase hexadecimal characters",
        )
    if not hmac.compare_digest(m02_grounding_result_id(value), value["grounding_id"]):
        raise AcceptanceRefusal(
            REASON_GROUNDING_ID,
            "M02 grounding id does not match its content",
        )
    if value["grounded"] is not True:
        raise AcceptanceRefusal(
            REASON_NOT_GROUNDED,
            "M02 did not accept the sources as grounded",
        )
    return deepcopy(value)


def _require_m02(m02_grounding_result: Any) -> dict:
    if m02_grounding_result is None:
        raise AcceptanceRefusal(
            REASON_MISSING_M02, "an M02 grounding result is required"
        )
    return _validate_m02(m02_grounding_result)


def validate_m02_grounding_result(m02_grounding_result: Any) -> dict:
    """Return a detached, validated M02 grounding result or raise a refusal."""

    return _require_m02(m02_grounding_result)


def _require_file_binding(request: dict, grounding: dict) -> None:
    if grounding["file_id"] != request["file_id"] or not hmac.compare_digest(
        grounding["file_sha256"], request["file_sha256"]
    ):
        raise AcceptanceRefusal(
            REASON_M02_FILE_MISMATCH,
            "M02 grounding result covers another file",
        )


def make_m02_grounding_result(
    *,
    file_id: str,
    file_sha256: str,
    answer: str,
    spans: Any,
    grounded: bool = True,
) -> dict:
    """Build the deterministic M02 handoff consumed by this candidate.

    This helper does not claim that a real M02 service emitted the result.
    ``grounded=False`` keeps negative fixtures well-formed and digest-valid;
    the acceptance boundary still refuses such a result.  Invalid arguments
    raise ``ValueError``.
    """

    if not _valid_file_id(file_id):
        raise ValueError("file_id must be 1-64 lowercase id characters")
    if not _valid_hash(file_sha256):
        raise ValueError("file_sha256 must be 64 lowercase hexadecimal characters")
    if type(answer) is not str or not answer:
        raise ValueError("answer must be a non-empty string")
    if type(grounded) is not bool:
        raise ValueError("grounded must be boolean")
    validated_spans = _validated_spans(spans)
    result = {
        "schema": M02_GROUNDING_SCHEMA,
        "file_id": file_id,
        "file_sha256": file_sha256,
        "answer": answer,
        "answer_sha256": sha256_text(answer),
        "grounded": grounded,
        "spans": validated_spans,
        "provenance_digest": provenance_digest(validated_spans),
    }
    result["grounding_id"] = m02_grounding_result_id(result)
    return result


def make_file_acceptance_receipt(
    file_request: Any, m02_grounding_result: Any
) -> dict:
    """M04 factory: write the validated M02 provenance digest into the receipt.

    The caller validates freshness of nothing and no clock exists here; this
    factory re-validates both immutable inputs so that direct use (for example
    from the caller's deep copies) still fails closed.
    """

    request = _validate_file_request(file_request)
    grounding = _require_m02(m02_grounding_result)
    _require_file_binding(request, grounding)
    payload = {
        "schema": RECEIPT_SCHEMA,
        "file_id": request["file_id"],
        "file_sha256": request["file_sha256"],
        "grounding_id": grounding["grounding_id"],
        "provenance_digest": grounding["provenance_digest"],
        "source_refs": source_refs_from_spans(grounding["spans"]),
    }
    receipt = {"receipt_id": _receipt_id(payload)}
    receipt.update(payload)
    return receipt


def current_candidate_receipt_factory(
    file_request: Any, m02_grounding_result: Any
) -> dict:
    """Pre-fix counterexample: an otherwise plausible, unbound receipt.

    It ignores the grounding result entirely, so the emitted receipt omits
    the M02 provenance digest.  ``file_acceptance_caller`` refuses it; it is
    not an acceptance path.
    """

    del m02_grounding_result
    request = _validate_file_request(file_request)
    payload = {
        "schema": RECEIPT_SCHEMA,
        "file_id": request["file_id"],
        "file_sha256": request["file_sha256"],
        "grounding_id": None,
        "source_refs": [],
    }
    receipt = {"receipt_id": _receipt_id(payload)}
    receipt.update(payload)
    return receipt


def _validate_receipt(request: dict, grounding: dict, receipt: Any) -> dict:
    if not isinstance(receipt, Mapping):
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID, "M04 acceptance receipt must be a mapping"
        )
    try:
        value = _as_dict(receipt, "M04 acceptance receipt")
    except ValueError as exc:
        raise AcceptanceRefusal(REASON_RECEIPT_INVALID, str(exc)) from exc
    # The M02 provenance digest must be present before anything else is
    # considered: an omitted digest is a binding failure, not a schema quibble.
    if value.get("provenance_digest") is None:
        raise AcceptanceRefusal(
            REASON_RECEIPT_DIGEST_MISSING,
            "M04 receipt must carry the M02 provenance digest",
        )
    missing = sorted(RECEIPT_FIELDS - set(value))
    extra = sorted(set(value) - RECEIPT_FIELDS)
    if missing or extra:
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID,
            f"M04 receipt fields mismatch: missing={missing}, unexpected={extra}",
        )
    if value["schema"] != RECEIPT_SCHEMA:
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID, "unexpected M04 acceptance receipt schema"
        )
    if (
        value["file_id"] != request["file_id"]
        or value["file_sha256"] != request["file_sha256"]
    ):
        raise AcceptanceRefusal(
            REASON_RECEIPT_FILE_MISMATCH,
            "M04 receipt names another file than the accepted request",
        )
    if not _valid_hash(value["grounding_id"]):
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID,
            "grounding_id must be exactly 64 lowercase hexadecimal characters",
        )
    if not hmac.compare_digest(value["grounding_id"], grounding["grounding_id"]):
        raise AcceptanceRefusal(
            REASON_RECEIPT_GROUNDING_MISMATCH,
            "M04 receipt names another M02 grounding result",
        )
    expected_refs = source_refs_from_spans(grounding["spans"])
    if type(value["source_refs"]) is not list or value["source_refs"] != expected_refs:
        raise AcceptanceRefusal(
            REASON_RECEIPT_SOURCE_REFS_MISMATCH,
            "M04 receipt source refs do not match the M02 source refs",
        )
    digest = value["provenance_digest"]
    if not _valid_hash(digest):
        raise AcceptanceRefusal(
            REASON_RECEIPT_DIGEST_MISMATCH,
            "receipt provenance digest must be exactly 64 lowercase "
            "hexadecimal characters",
        )
    if not hmac.compare_digest(digest, grounding["provenance_digest"]):
        raise AcceptanceRefusal(
            REASON_RECEIPT_DIGEST_MISMATCH,
            "M04 receipt does not carry the M02 provenance digest",
        )
    if not _valid_hash(value["receipt_id"]):
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID,
            "receipt_id must be exactly 64 lowercase hexadecimal characters",
        )
    payload = {key: item for key, item in value.items() if key != "receipt_id"}
    try:
        expected_id = _receipt_id(payload)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID, "M04 receipt must be canonical JSON"
        ) from exc
    if not hmac.compare_digest(expected_id, value["receipt_id"]):
        raise AcceptanceRefusal(
            REASON_RECEIPT_ID_MISMATCH,
            "M04 receipt_id does not match its content",
        )
    try:
        canonical(value)
    except (TypeError, ValueError, OverflowError, UnicodeEncodeError) as exc:
        raise AcceptanceRefusal(
            REASON_RECEIPT_INVALID, "M04 receipt must be canonical JSON"
        ) from exc
    return deepcopy(value)


def check_acceptance_receipt(
    file_request: Any, m02_grounding_result: Any, acceptance_receipt: Any
) -> dict:
    """Validate an existing M04 receipt at the acceptance boundary, no defaults."""

    request = _validate_file_request(file_request)
    grounding = _require_m02(m02_grounding_result)
    _require_file_binding(request, grounding)
    return _validate_receipt(request, grounding, acceptance_receipt)


def _safe_file_id(file_request: Any) -> str | None:
    if not isinstance(file_request, Mapping):
        return None
    try:
        value = file_request.get("file_id")
    except (AttributeError, TypeError, ValueError, RuntimeError):
        return None
    return value if _valid_file_id(value) else None


def _caller_result(
    status: str, file_id: str | None, reason: str | None, receipt: dict | None
) -> dict:
    accepted = status == ACCEPTED
    return {
        "schema": CALLER_RESULT_SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "status": status,
        "accepted": accepted,
        "refused": not accepted,
        "reason": reason,
        "file_id": file_id,
        "acceptance_receipt": receipt,
    }


def file_acceptance_caller(
    file_request: Any,
    m02_grounding_result: Any,
    *,
    m04_receipt_factory: Callable[
        [Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]
    ] = make_file_acceptance_receipt,
) -> dict:
    """Pass a fresh M02 grounding result into M04, then admit only a bound receipt.

    The factory is never called for an absent, malformed, ungrounded, digest-
    invalid or wrong-file M02 grounding result.  A factory that drops or alters
    the provenance digest is also refused.  No refused caller result carries an
    acceptance receipt.
    """

    file_id = _safe_file_id(file_request)
    try:
        request = _validate_file_request(file_request)
        grounding = _require_m02(m02_grounding_result)
        _require_file_binding(request, grounding)
        if not callable(m04_receipt_factory):
            raise AcceptanceRefusal(
                REASON_FACTORY_INVALID, "M04 receipt factory must be callable"
            )
        candidate = m04_receipt_factory(deepcopy(request), deepcopy(grounding))
        receipt = _validate_receipt(request, grounding, candidate)
    except AcceptanceRefusal as exc:
        return _caller_result(REFUSED, file_id, exc.reason, None)
    except Exception:
        # A malformed third-party factory must fail closed: never leak an
        # exception or a partial receipt through the acceptance boundary.
        return _caller_result(REFUSED, file_id, REASON_RECEIPT_INVALID, None)
    return _caller_result(ACCEPTED, file_id, None, receipt)


# Explicit integration aliases; all names execute the same fail-closed path.
make_grounding_result = make_m02_grounding_result
accept_file_with_grounding = file_acceptance_caller
emit_file_acceptance_receipt = file_acceptance_caller
validate_grounding_binding = check_acceptance_receipt


__all__ = [
    "ACCEPTED",
    "CALLER_RESULT_SCHEMA",
    "FILE_REQUEST_FIELDS",
    "FILE_REQUEST_SCHEMA",
    "M02_GROUNDING_FIELDS",
    "M02_GROUNDING_SCHEMA",
    "MAX_FILE_ID",
    "MAX_SOURCE_REF",
    "MAX_SPAN_PATH",
    "RECEIPT_FIELDS",
    "RECEIPT_SCHEMA",
    "REFUSED",
    "REASON_ANSWER_MISMATCH",
    "REASON_DIGEST_MISMATCH",
    "REASON_DIGEST_MISSING",
    "REASON_FACTORY_INVALID",
    "REASON_FILE_INVALID",
    "REASON_GROUNDING_ID",
    "REASON_M02_FILE_MISMATCH",
    "REASON_M02_INVALID",
    "REASON_MISSING_M02",
    "REASON_NOT_GROUNDED",
    "REASON_RECEIPT_DIGEST_MISMATCH",
    "REASON_RECEIPT_DIGEST_MISSING",
    "REASON_RECEIPT_FILE_MISMATCH",
    "REASON_RECEIPT_GROUNDING_MISMATCH",
    "REASON_RECEIPT_ID_MISMATCH",
    "REASON_RECEIPT_INVALID",
    "REASON_RECEIPT_SOURCE_REFS_MISMATCH",
    "SOURCE_REFS",
    "SPAN_FIELDS",
    "AcceptanceRefusal",
    "accept_file_with_grounding",
    "canonical",
    "check_acceptance_receipt",
    "current_candidate_receipt_factory",
    "emit_file_acceptance_receipt",
    "file_acceptance_caller",
    "make_file_acceptance_receipt",
    "make_m02_grounding_result",
    "make_grounding_result",
    "m02_grounding_result_id",
    "provenance_digest",
    "sha256_text",
    "source_refs_from_spans",
    "validate_grounding_binding",
    "validate_m02_grounding_result",
]
