"""Erasure tombstone consistency for the V28 wave 2 grounding check.

The check consumes only caller-supplied grounding claims, erasure tombstones
and current source pins.  It never reads content, retrieves anything and never
decides whether a claim is true.  A tombstone attests that one exact SHA-256
revision of one source was erased under an authority and replaced by a
retained stub.  ``ERASED`` marks a grounding reference that quotes a digest a
tombstone attests as erased: grounding on erased content is a consistency
violation, never silently accepted or silently dropped.

Reference statuses are exhaustive and deterministic per claim reference:

  SUPPORTED  the reference digest is exactly the current pin digest
  ERASED     a tombstone attests this (source, digest) as erased (violation)
  otherwise  fail-closed refusal ``STALE_GROUNDING_SHA256`` (stale SHA pin)

A tombstone is internally consistent only when it names a declared source,
carries the envelope's project and base SHA, its authority is well formed, its
erasure time is not after the envelope reference time, its retained stub
digest differs from the erased digest, and it does not erase the revision the
current pin still attests.  Malformed shapes, missing or unexpected fields,
stale SHA pins, unknown sources, project scope mismatches, duplicate or
contradictory erasure records raise :class:`GroundingRefusal`.

Empty claim lists and empty tombstone lists are valid inputs producing an
explicit ``UNKNOWN`` decision with ``CLAIMS_EMPTY`` / ``TOMBSTONES_EMPTY``:
absent evidence is recorded, never guessed either way.  Every valid result is
JSON-serializable, independent of input list ordering and carries digests for
each tombstone, each claim, each reference, each input set and the complete
canonical result body.

Scope: isolated M02 DEV candidate for F16/F17 and INT02; complements
``source_freshness`` (current-version judgment) and ``argument_lineage``
(digest verification) without sharing authority.  Pure stdlib: no I/O, no
network, no wall clock, no randomness, no model call, no authority grant and
no production mutation.  A result is evidence metadata, not a qualification.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

INPUT_SCHEMA = "JARVIS-M02-V28-W2-GROUNDING-CHECK-REQUEST/1"
RESULT_SCHEMA = "JARVIS-M02-V28-W2-GROUNDING-CHECK-RESULT/1"

PASS = "PASS"
PARTIAL = "PARTIAL"
FAIL = "FAIL"
UNKNOWN = "UNKNOWN"

SUPPORTED = "SUPPORTED"
ERASED = "ERASED"
GROUNDED_ON_ERASED_CONTENT = "GROUNDED_ON_ERASED_CONTENT"

MAX_CLAIMS = 128
MAX_TOMBSTONES = 128
MAX_SOURCE_PINS = 256
MAX_REFERENCES_PER_CLAIM = 16
MAX_TOTAL_REFERENCES = 512
MAX_CLAIM_ID_LENGTH = 96
MAX_TOMBSTONE_ID_LENGTH = 96
MAX_SOURCE_LENGTH = 512
MAX_AUTHORITY_LENGTH = 128
MAX_TIMESTAMP_LENGTH = 64

_PROJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_ITEM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
_AUTHORITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}")
_BASE_SHA = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

_ENVELOPE_KEYS = frozenset(
    {"schema", "project", "base_sha", "reference_time", "claims", "tombstones", "pins"}
)
_PIN_KEYS = frozenset({"source", "project", "base_sha", "sha256"})
_TOMBSTONE_KEYS = frozenset(
    {
        "id",
        "source",
        "base_sha",
        "erased_sha256",
        "retained_stub_sha256",
        "authority",
        "erased_at",
    }
)
_CLAIM_KEYS = frozenset({"id", "references"})
_REFERENCE_KEYS = frozenset({"source", "sha256"})

LIMITS = (
    "ERASED marks grounding references quoting attested-erased digests; it is a consistency violation, not a factual verdict.",
    "PASS certifies consistency between the supplied claims, tombstones and current pins only; it grants no authority and is not a product qualification.",
    "UNKNOWN records absent claims or tombstones and is never a negative factual verdict.",
    "No source content is retrieved or read; only caller-declared digests are compared and digested.",
)


class GroundingRefusal(ValueError):
    """Stable fail-closed admission error with a machine-readable code/path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise GroundingRefusal(code, path)


def _exact_keys(value: object, required: frozenset[str], prefix: str, path: str) -> dict:
    _need(type(value) is dict, f"{prefix}_SHAPE_INVALID", path)
    keys = set(value)
    _need(required <= keys, f"{prefix}_FIELDS_MISSING", path)
    _need(keys == required, f"{prefix}_FIELDS_UNEXPECTED", path)
    return value


def _clean_text(value: object, limit: int, code: str, path: str) -> str:
    _need(
        type(value) is str
        and 0 < len(value) <= limit
        and value == value.strip()
        and not any(ord(character) < 32 or ord(character) == 127 for character in value),
        code,
        path,
    )
    return value


def _item_id(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _ITEM_ID.fullmatch(value) is not None, code, path)
    return value


def _project(value: object, path: str) -> str:
    _need(type(value) is str and _PROJECT.fullmatch(value) is not None, "PROJECT_INVALID", path)
    return value


def _base_sha(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _BASE_SHA.fullmatch(value) is not None, code, path)
    return value


def _sha256(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _SHA256.fullmatch(value) is not None, code, path)
    return value


def _parse_time(value: object, code: str, path: str) -> datetime:
    text = None
    if type(value) is str and 0 < len(value) <= MAX_TIMESTAMP_LENGTH:
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
    if text is not None:
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise GroundingRefusal(code, path) from exc
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise GroundingRefusal(code, path)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise GroundingRefusal(code, path)
    return parsed.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def canonical_json(value: object) -> str:
    """Return strict canonical JSON: sorted keys, compact separators, no NaN."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def provenance_digest(value: object) -> str:
    """SHA-256 of the exact UTF-8 canonical JSON representation."""

    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def result_digest(result: object) -> str:
    """Recompute a result digest, excluding only its top-level self-reference."""

    _need(type(result) is dict, "RESULT_SHAPE_INVALID", "result")
    body = {key: value for key, value in result.items() if key != "result_sha256"}
    return provenance_digest(body)


def _parse_pins(raw_pins: object, project: str, base_sha: str) -> tuple[list[dict], dict]:
    path = "pins"
    _need(type(raw_pins) is list, "PINS_SHAPE_INVALID", path)
    _need(len(raw_pins) <= MAX_SOURCE_PINS, "TOO_MANY_SOURCE_PINS", path)

    normalized = []
    by_source = {}
    for index, raw in enumerate(raw_pins):
        item_path = f"pins[{index}]"
        pin = _exact_keys(raw, _PIN_KEYS, "PIN", item_path)
        source = _clean_text(
            pin["source"], MAX_SOURCE_LENGTH, "PIN_SOURCE_INVALID", f"{item_path}.source"
        )
        pin_project = _project(pin["project"], f"{item_path}.project")
        pin_base = _base_sha(pin["base_sha"], "PIN_BASE_SHA_INVALID", f"{item_path}.base_sha")
        source_sha = _sha256(pin["sha256"], "PIN_SHA256_INVALID", f"{item_path}.sha256")
        _need(source not in by_source, "DUPLICATE_SOURCE_PIN", f"{item_path}.source")
        _need(pin_project == project, "PROJECT_SCOPE_MISMATCH", f"{item_path}.project")
        _need(pin_base == base_sha, "STALE_BASE_SHA_PIN", f"{item_path}.base_sha")

        clean = {
            "source": source,
            "project": pin_project,
            "base_sha": pin_base,
            "sha256": source_sha,
        }
        normalized.append(clean)
        by_source[source] = clean

    normalized.sort(key=lambda pin: pin["source"])
    return normalized, by_source


def _parse_tombstones(
    raw_tombstones: object,
    project: str,
    base_sha: str,
    pins: dict,
    reference: datetime | None,
) -> tuple[list[dict], dict]:
    path = "tombstones"
    _need(type(raw_tombstones) is list, "TOMBSTONES_SHAPE_INVALID", path)
    _need(len(raw_tombstones) <= MAX_TOMBSTONES, "TOO_MANY_TOMBSTONES", path)

    normalized = []
    by_id = set()
    erasures: dict[tuple[str, str], dict] = {}
    chronology: list[tuple[str, int, datetime]] = []
    for index, raw in enumerate(raw_tombstones):
        item_path = f"tombstones[{index}]"
        record = _exact_keys(raw, _TOMBSTONE_KEYS, "TOMBSTONE", item_path)
        tombstone_id = _item_id(
            record["id"], "TOMBSTONE_ID_INVALID", f"{item_path}.id"
        )
        _need(tombstone_id not in by_id, "DUPLICATE_TOMBSTONE_ID", f"{item_path}.id")
        by_id.add(tombstone_id)
        source = _clean_text(
            record["source"],
            MAX_SOURCE_LENGTH,
            "TOMBSTONE_SOURCE_INVALID",
            f"{item_path}.source",
        )
        record_base = _base_sha(
            record["base_sha"], "TOMBSTONE_BASE_SHA_INVALID", f"{item_path}.base_sha"
        )
        _need(record_base == base_sha, "STALE_BASE_SHA_PIN", f"{item_path}.base_sha")
        _need(source in pins, "TOMBSTONE_SOURCE_UNKNOWN", f"{item_path}.source")
        authority = _clean_text(
            record["authority"],
            MAX_AUTHORITY_LENGTH,
            "TOMBSTONE_AUTHORITY_INVALID",
            f"{item_path}.authority",
        )
        _need(
            _AUTHORITY.fullmatch(authority) is not None,
            "TOMBSTONE_AUTHORITY_INVALID",
            f"{item_path}.authority",
        )
        erased_sha = _sha256(
            record["erased_sha256"],
            "TOMBSTONE_ERASED_SHA256_INVALID",
            f"{item_path}.erased_sha256",
        )
        stub_sha = _sha256(
            record["retained_stub_sha256"],
            "TOMBSTONE_STUB_SHA256_INVALID",
            f"{item_path}.retained_stub_sha256",
        )
        _need(stub_sha != erased_sha, "ERASURE_INEFFECTIVE", f"{item_path}.retained_stub_sha256")
        _need(
            erased_sha != pins[source]["sha256"],
            "TOMBSTONE_ATTESTES_CURRENT_PIN",
            f"{item_path}.erased_sha256",
        )
        erased_at = _parse_time(
            record["erased_at"], "TOMBSTONE_TIME_INVALID", f"{item_path}.erased_at"
        )
        chronology.append((tombstone_id, index, erased_at))

        identity = (source, erased_sha)
        body = {
            "schema": INPUT_SCHEMA,
            "kind": "tombstone",
            "project": project,
            "base_sha": base_sha,
            "id": tombstone_id,
            "source": source,
            "erased_sha256": erased_sha,
            "retained_stub_sha256": stub_sha,
            "authority": authority,
            "erased_at": _format_time(erased_at),
        }
        digest = provenance_digest(body)
        previous = erasures.get(identity)
        if previous is not None:
            same_erasure = (
                previous["authority"] == authority
                and previous["erased_at"] == body["erased_at"]
                and previous["retained_stub_sha256"] == stub_sha
            )
            _need(
                not same_erasure,
                "DUPLICATE_TOMBSTONE_ERASURE",
                item_path,
            )
            raise GroundingRefusal("CONFLICTING_TOMBSTONE_RECORDS", item_path)

        normalized.append(
            {
                "id": tombstone_id,
                "source": source,
                "erased_sha256": erased_sha,
                "retained_stub_sha256": stub_sha,
                "authority": authority,
                "erased_at": _format_time(erased_at),
                "tombstone_sha256": digest,
            }
        )
        erasures[identity] = normalized[-1]

    normalized.sort(key=lambda tombstone: tombstone["id"])
    # Deterministic chronological check: strongest id first, refusal paths use
    # the canonical ``tombstones[index].erased_at`` form of the raw input slot.
    chronology.sort(key=lambda entry: entry[0])
    if chronology:
        _need(reference is not None, "REFERENCE_TIME_MISSING", "envelope.reference_time")
        for _, source_index, erased_at in chronology:
            _need(erased_at <= reference, "FUTURE_ERASURE", f"tombstones[{source_index}].erased_at")
    return normalized, erasures


def _parse_claims(
    raw_claims: object,
    project: str,
    base_sha: str,
    pins: dict,
    erasures: dict,
) -> tuple[list[dict], list[dict]]:
    path = "claims"
    _need(type(raw_claims) is list, "CLAIMS_SHAPE_INVALID", path)
    _need(len(raw_claims) <= MAX_CLAIMS, "TOO_MANY_CLAIMS", path)

    normalized = []
    violations = []
    seen = set()
    total_references = 0
    for index, raw in enumerate(raw_claims):
        item_path = f"claims[{index}]"
        record = _exact_keys(raw, _CLAIM_KEYS, "CLAIM", item_path)
        claim_id = _item_id(record["id"], "CLAIM_ID_INVALID", f"{item_path}.id")
        _need(claim_id not in seen, "DUPLICATE_CLAIM_ID", f"{item_path}.id")
        seen.add(claim_id)
        _need(
            type(record["references"]) is list,
            "REFERENCES_SHAPE_INVALID",
            f"{item_path}.references",
        )
        _need(
            len(record["references"]) <= MAX_REFERENCES_PER_CLAIM,
            "TOO_MANY_CLAIM_REFERENCES",
            f"{item_path}.references",
        )
        total_references += len(record["references"])
        _need(total_references <= MAX_TOTAL_REFERENCES, "TOO_MANY_TOTAL_REFERENCES", path)

        references = []
        seen_refs = set()
        statuses = set()
        for ref_index, raw_ref in enumerate(record["references"]):
            ref_path = f"{item_path}.references[{ref_index}]"
            raw_reference = _exact_keys(raw_ref, _REFERENCE_KEYS, "REFERENCE", ref_path)
            source = _clean_text(
                raw_reference["source"],
                MAX_SOURCE_LENGTH,
                "REFERENCE_SOURCE_INVALID",
                f"{ref_path}.source",
            )
            source_sha = _sha256(
                raw_reference["sha256"], "REFERENCE_SHA256_INVALID", f"{ref_path}.sha256"
            )
            identity = (source, source_sha)
            _need(identity not in seen_refs, "DUPLICATE_GROUNDING_REFERENCE", ref_path)
            seen_refs.add(identity)
            _need(source in pins, "GROUNDING_SOURCE_UNKNOWN", f"{ref_path}.source")

            if source_sha == pins[source]["sha256"]:
                status = SUPPORTED
            elif identity in erasures:
                status = ERASED
                tombstone = erasures[identity]
                violations.append(
                    {
                        "claim": claim_id,
                        "source": source,
                        "sha256": source_sha,
                        "tombstone": tombstone["id"],
                        "authority": tombstone["authority"],
                        "reason": GROUNDED_ON_ERASED_CONTENT,
                    }
                )
            else:
                raise GroundingRefusal("STALE_GROUNDING_SHA256", f"{ref_path}.sha256")
            statuses.add(status)

            reference_body = {
                "schema": INPUT_SCHEMA,
                "kind": "reference",
                "claim": claim_id,
                "project": project,
                "base_sha": base_sha,
                "source": source,
                "sha256": source_sha,
                "status": status,
            }
            references.append(
                {
                    "source": source,
                    "sha256": source_sha,
                    "status": status,
                    "reference_sha256": provenance_digest(reference_body),
                }
            )

        references.sort(key=lambda reference: (reference["source"], reference["sha256"]))
        if not references:
            claim_status = UNKNOWN
        elif ERASED in statuses:
            claim_status = ERASED
        else:
            claim_status = SUPPORTED

        claim_body = {
            "schema": INPUT_SCHEMA,
            "kind": "claim",
            "project": project,
            "base_sha": base_sha,
            "id": claim_id,
            "references": references,
            "status": claim_status,
        }
        normalized.append(
            {
                "id": claim_id,
                "status": claim_status,
                "references": references,
                "claim_sha256": provenance_digest(claim_body),
            }
        )

    normalized.sort(key=lambda claim: claim["id"])
    violations.sort(key=lambda violation: (violation["claim"], violation["source"], violation["sha256"]))
    return normalized, violations


def run_grounding_check(envelope: object) -> dict:
    """Judge erasure tombstone consistency or raise :class:`GroundingRefusal`.

    Required envelope keys are ``schema``, ``project``, ``base_sha``,
    ``reference_time``, ``claims``, ``tombstones`` and ``pins``.  Every pin and
    tombstone must match the envelope project/base SHA; a tombstone without a
    reference time is refused while any tombstone is supplied.  Every claim
    reference digest must equal the current pin digest or a tombstoned erased
    digest; anything else is a stale SHA pin and fails closed.

    Empty ``claims`` yields ``UNKNOWN/CLAIMS_EMPTY`` and empty ``tombstones``
    yields ``UNKNOWN/TOMBSTONES_EMPTY``: with absent erasure or claim evidence
    no consistency verdict is invented.  A graph with both evidence sets and no
    violation is ``PASS``; claims mixing supported and reference-free claims
    are ``PARTIAL``; any reference quoting erased content is ``FAIL``.  Inputs
    are never mutated and valid outputs do not depend on input list ordering.
    """

    request = _exact_keys(envelope, _ENVELOPE_KEYS, "ENVELOPE", "envelope")
    _need(request["schema"] == INPUT_SCHEMA, "SCHEMA_MISMATCH", "envelope.schema")
    project = _project(request["project"], "envelope.project")
    base_sha = _base_sha(request["base_sha"], "BASE_SHA_INVALID", "envelope.base_sha")

    raw_reference = request["reference_time"]
    if raw_reference is None:
        reference = None
    else:
        reference = _parse_time(
            raw_reference, "REFERENCE_TIME_INVALID", "envelope.reference_time"
        )

    normalized_pins, pins_by_source = _parse_pins(request["pins"], project, base_sha)
    tombstones, erasures = _parse_tombstones(
        request["tombstones"], project, base_sha, pins_by_source, reference
    )
    claims, violations = _parse_claims(
        request["claims"], project, base_sha, pins_by_source, erasures
    )

    unknowns = []
    if not claims:
        unknowns.append({"claim": UNKNOWN, "reason": "CLAIMS_EMPTY", "status": UNKNOWN})
    if not tombstones:
        unknowns.append(
            {"claim": UNKNOWN, "reason": "TOMBSTONES_EMPTY", "status": UNKNOWN}
        )
    for claim in claims:
        if not claim["references"]:
            unknowns.append(
                {"claim": claim["id"], "reason": "EVIDENCE_ABSENT", "status": UNKNOWN}
            )
    unknowns.sort(key=lambda unknown: (unknown["claim"], unknown["reason"]))

    if unknowns and all(item["reason"] in ("CLAIMS_EMPTY", "TOMBSTONES_EMPTY") for item in unknowns):
        decision = UNKNOWN
    elif violations:
        decision = FAIL
    elif any(claim["status"] is UNKNOWN for claim in claims):
        supported = any(claim["status"] is SUPPORTED for claim in claims)
        decision = PARTIAL if supported else UNKNOWN
    else:
        decision = PASS

    result = {
        "schema": RESULT_SCHEMA,
        "decision": decision,
        "truth_status": UNKNOWN,
        "project": project,
        "base_sha": base_sha,
        "reference_time": None if reference is None else _format_time(reference),
        "claims": claims,
        "tombstones": tombstones,
        "violations": violations,
        "unknowns": unknowns,
        "digests": {
            "claim_set_sha256": provenance_digest(claims),
            "tombstone_set_sha256": provenance_digest(tombstones),
            "pin_registry_sha256": provenance_digest(normalized_pins),
        },
        "authority_granted": False,
        "external_effects": "NONE",
        "limits": list(LIMITS),
    }
    result["result_sha256"] = result_digest(result)
    return result


def encode_result(result: object) -> str:
    """Encode an already built result as deterministic strict JSON."""

    return canonical_json(result)


# Short integration aliases; all use the same strict check and canonical form.
grounding_check = run_grounding_check
check_grounding = run_grounding_check


__all__ = [
    "ERASED",
    "FAIL",
    "GROUNDED_ON_ERASED_CONTENT",
    "INPUT_SCHEMA",
    "LIMITS",
    "MAX_CLAIMS",
    "MAX_REFERENCES_PER_CLAIM",
    "MAX_SOURCE_PINS",
    "MAX_TOMBSTONES",
    "MAX_TOTAL_REFERENCES",
    "PARTIAL",
    "PASS",
    "RESULT_SCHEMA",
    "SUPPORTED",
    "GroundingRefusal",
    "UNKNOWN",
    "canonical_json",
    "check_grounding",
    "encode_result",
    "grounding_check",
    "provenance_digest",
    "result_digest",
    "run_grounding_check",
]
