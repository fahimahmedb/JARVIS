"""R09 negative-evidence waiver gate for controller dossier verification.

Criterion: V27-AI-R09-R09-NEGATIVE-EVIDENCE-WAIV-1fa45736 (ref PRODUCT:F01).

Policy enforced here: negative evidence cannot be waived, and omitted sources
are not evidence of absence.  A dossier is a mapping of document filename to the
exact file content (bytes, str, or a pre-parsed JSON object for convenience).
``negative.json`` must be presented and assert JSON ``true`` for ``no_external``;
``proposal_only`` may be omitted but must be JSON ``true`` when present.  Strict
JSON only: UTF-8, unique keys, no NaN/Infinity; anything unusable affirms
nothing and fails closed.

Stage order is fixed: the negative-evidence gate runs first and short-circuits,
so a dossier whose ``negative.json`` misses ``no_external`` fails before schema
pass.  Every waiver attempt (file omitted, assertion omitted, assertion refused,
document invalid) is recorded in the verification receipt with its digest and
waiver status, and is never accepted.

Acceptance mapping (see test_v27_r09_negative_evidence_waiver_gate.py):
1. run_verification()/verify_dossier() reject ``no_external=false`` and
   ``proposal_only=false`` even when the rest of the dossier is perfect.
2. run_verification() returns the verification receipt, which records the
   negative evidence digest and the waiver status for each mission.
3. a ``negative.json`` missing ``no_external`` fails before schema pass
   (schema_status "not_reached", schema checker never invoked).
4. waiving negative evidence by omitting ``negative.json`` is never accepted.

Pure stdlib, no network, no writes, no secrets: ``load_dossier_dir`` is the only
file-system touchpoint and is strictly read-only.  The controller owns receipt
and log persistence; this module only computes them.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from collections.abc import Iterable, Mapping
from typing import Any

CRITERION_ID = "V27-AI-R09-R09-NEGATIVE-EVIDENCE-WAIV-1fa45736"
REF = "PRODUCT:F01"
NEGATIVE_FILENAME = "negative.json"
DIGEST_ALGORITHM = "sha256"
RECEIPT_KIND = "v27-r09-negative-evidence-verification-receipt"

# Negative evidence can never be waived; a waiver attempt is recorded, not honoured.
NEGATIVE_EVIDENCE_WAIVABLE = False

# Must be present and exactly JSON true in negative.json.
REQUIRED_AFFIRMATIONS = ("no_external",)
# May be omitted, but must be exactly JSON true when present.
TRUE_IF_PRESENT_AFFIRMATIONS = ("proposal_only",)

WAIVER_NONE = "none"
WAIVER_FILE_OMITTED = "file_omitted"
WAIVER_ASSERTION_OMITTED = "assertion_omitted"
WAIVER_ASSERTION_REFUSED = "assertion_refused"
WAIVER_DOCUMENT_INVALID = "document_invalid"
WAIVER_STATUSES = (
    WAIVER_NONE,
    WAIVER_FILE_OMITTED,
    WAIVER_ASSERTION_OMITTED,
    WAIVER_ASSERTION_REFUSED,
    WAIVER_DOCUMENT_INVALID,
)

SCHEMA_PASSED = "passed"
SCHEMA_FAILED = "failed"
SCHEMA_NOT_REACHED = "not_reached"

STAGE_NEGATIVE_EVIDENCE = "negative_evidence"
STAGE_SCHEMA = "schema"

REASON_FILE_OMITTED = "negative_evidence_file_omitted"
REASON_DOCUMENT_INVALID = "negative_evidence_document_invalid"
REASON_KEY_OMITTED = "negative_evidence_key_omitted"
REASON_ASSERTION_REFUSED = "negative_evidence_assertion_refused"

SCHEMA_UNUSABLE_DOCUMENT = "schema_unusable_document"
SCHEMA_INVALID_ARGV = "schema_invalid_argv"
SCHEMA_NON_STRING_FILENAME = "schema_non_string_filename"


def canonical(value: Any) -> str:
    """Deterministic JSON text (sorted keys) used for digests and receipts."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    """sha256 hex digest over the exact bytes presented."""
    return hashlib.sha256(data).hexdigest()


def negative_evidence_digest(content: Any) -> str:
    """Digest committing to the presented negative.json content.

    Bytes and str are hashed as the exact file bytes (str as its UTF-8 encoding);
    a pre-parsed JSON object is hashed as its canonical JSON serialization.
    """
    return digest(_digest_source(content))


def check_negative_evidence(files: Mapping) -> dict:
    """Run the negative-evidence gate over a dossier mapping.

    Returns a verdict with ``passed``, the ``negative_evidence_digest``, the
    ``waiver_status`` and the omitted/refused assertion keys.  A waiver attempt
    is reported, never honoured: ``waiver_accepted`` is always False.
    """
    if not isinstance(files, Mapping):
        raise TypeError("files must be a mapping of filename to bytes or str")
    verdict = {
        "passed": False,
        "negative_evidence_present": False,
        "negative_evidence_digest": None,
        "waiver_status": WAIVER_FILE_OMITTED,
        "negative_evidence_waived": True,
        "waiver_accepted": False,
        "omitted_keys": [],
        "refused_keys": [],
        "error": None,
        "reasons": [],
    }
    if NEGATIVE_FILENAME not in files:
        verdict["reasons"] = [f"{REASON_FILE_OMITTED}:{NEGATIVE_FILENAME}"]
        return verdict
    verdict["negative_evidence_present"] = True
    content = files[NEGATIVE_FILENAME]
    try:
        raw = _digest_source(content)
    except (TypeError, ValueError) as exc:
        verdict["error"] = str(exc)
        verdict["waiver_status"] = WAIVER_DOCUMENT_INVALID
        verdict["reasons"] = [f"{REASON_DOCUMENT_INVALID}:{exc}"]
        return verdict
    # Digest first: an unusable document still leaves tamper evidence.
    verdict["negative_evidence_digest"] = digest(raw)
    try:
        document = _require_object(_document_of(content))
    except (TypeError, ValueError) as exc:
        verdict["error"] = str(exc)
        verdict["waiver_status"] = WAIVER_DOCUMENT_INVALID
        verdict["reasons"] = [f"{REASON_DOCUMENT_INVALID}:{exc}"]
        return verdict
    omitted = [key for key in REQUIRED_AFFIRMATIONS if key not in document]
    refused = [
        key
        for key in REQUIRED_AFFIRMATIONS + TRUE_IF_PRESENT_AFFIRMATIONS
        if key in document and document[key] is not True
    ]
    verdict["omitted_keys"] = omitted
    verdict["refused_keys"] = refused
    verdict["reasons"] = [f"{REASON_KEY_OMITTED}:{key}" for key in omitted] + [
        f"{REASON_ASSERTION_REFUSED}:{key}" for key in refused
    ]
    if refused:
        verdict["waiver_status"] = WAIVER_ASSERTION_REFUSED
    elif omitted:
        verdict["waiver_status"] = WAIVER_ASSERTION_OMITTED
    else:
        verdict["waiver_status"] = WAIVER_NONE
        verdict["negative_evidence_waived"] = False
        verdict["passed"] = True
    return verdict


def schema_pass(files: Mapping) -> dict:
    """Controller schema pass; runs only after the negative-evidence gate passes.

    Every ``*.json`` document must be strict UTF-8 JSON and a JSON object;
    ``verification.json.argv``, when present, must be a non-empty list of
    non-empty token lists of non-empty strings.  Non-JSON files are ignored.
    """
    if not isinstance(files, Mapping):
        raise TypeError("files must be a mapping of filename to bytes or str")
    problems = []
    documents = {}
    for name, content in files.items():
        if not isinstance(name, str):
            problems.append(f"{SCHEMA_NON_STRING_FILENAME}:{name!r}")
            continue
        if not name.endswith(".json"):
            continue
        try:
            documents[name] = _require_object(_document_of(content))
        except (TypeError, ValueError) as exc:
            problems.append(f"{SCHEMA_UNUSABLE_DOCUMENT}:{name}:{exc}")
    verification = documents.get("verification.json")
    if isinstance(verification, dict) and "argv" in verification:
        if not _argv_ok(verification["argv"]):
            problems.append(f"{SCHEMA_INVALID_ARGV}:verification.json")
    return {
        "passed": not problems,
        "schema_status": SCHEMA_PASSED if not problems else SCHEMA_FAILED,
        "problems": problems,
    }


def verify_dossier(mission_id: str, files: Mapping, *, schema_checker=None) -> dict:
    """Controller verification runner for one dossier (mission entry).

    Stage order is fixed: when the negative-evidence gate fails, the schema pass
    is not reached and the dossier is rejected; only a gate pass runs
    ``schema_checker`` (default :func:`schema_pass`).
    """
    if not isinstance(mission_id, str) or not mission_id.strip():
        raise ValueError("mission_id must be a non-empty string")
    if not isinstance(files, Mapping):
        raise TypeError("files must be a mapping of filename to bytes or str")
    if schema_checker is None:
        schema_checker = schema_pass
    negative = check_negative_evidence(files)
    entry = {
        "mission_id": mission_id,
        "accepted": False,
        "failure_stage": STAGE_NEGATIVE_EVIDENCE,
        "negative_evidence_present": negative["negative_evidence_present"],
        "negative_evidence_digest": negative["negative_evidence_digest"],
        "negative_evidence_digest_algorithm": DIGEST_ALGORITHM,
        "waiver_status": negative["waiver_status"],
        "negative_evidence_waived": negative["negative_evidence_waived"],
        "waiver_accepted": False,
        "negative_omitted_keys": list(negative["omitted_keys"]),
        "negative_refused_keys": list(negative["refused_keys"]),
        "negative_error": negative["error"],
        "negative_reasons": list(negative["reasons"]),
        "schema_status": SCHEMA_NOT_REACHED,
        "schema_problems": [],
        "reasons": list(negative["reasons"]),
    }
    if not negative["passed"]:
        return entry
    schema = schema_checker(files)
    schema_ok = bool(schema.get("passed"))
    entry["failure_stage"] = None if schema_ok else STAGE_SCHEMA
    entry["schema_status"] = SCHEMA_PASSED if schema_ok else SCHEMA_FAILED
    entry["schema_problems"] = list(schema.get("problems", []))
    entry["reasons"] = list(negative["reasons"]) + entry["schema_problems"]
    entry["accepted"] = schema_ok
    return entry


def run_verification(missions, *, schema_checker=None) -> dict:
    """Controller verification runner over a batch of missions.

    Returns the verification receipt: one entry per mission recording the
    negative evidence digest and waiver status, whatever the verdict.  Empty
    batches are fail-closed (``all_accepted`` is False).
    """
    if isinstance(missions, (str, bytes)) or not isinstance(missions, Iterable):
        raise TypeError("missions must be an iterable of mission specifications")
    entries = []
    for index, mission in enumerate(missions):
        if not isinstance(mission, Mapping):
            raise TypeError(f"missions[{index}] must be a mapping")
        if "mission_id" not in mission or "files" not in mission:
            raise ValueError(f"missions[{index}] requires 'mission_id' and 'files'")
        entries.append(verify_dossier(mission["mission_id"], mission["files"], schema_checker=schema_checker))
    rejected_ids = [entry["mission_id"] for entry in entries if not entry["accepted"]]
    return {
        "receipt_kind": RECEIPT_KIND,
        "receipt_version": "1",
        "ref": REF,
        "criterion_id": CRITERION_ID,
        "policy": {
            "negative_evidence_waivable": NEGATIVE_EVIDENCE_WAIVABLE,
            "omitted_file_is_waiver": True,
            "required_json_true_keys": list(REQUIRED_AFFIRMATIONS),
            "json_true_if_present_keys": list(TRUE_IF_PRESENT_AFFIRMATIONS),
            "digest_algorithm": DIGEST_ALGORITHM,
            "stage_order": [STAGE_NEGATIVE_EVIDENCE, STAGE_SCHEMA],
        },
        "missions": entries,
        "mission_count": len(entries),
        "accepted_mission_ids": [entry["mission_id"] for entry in entries if entry["accepted"]],
        "rejected_mission_ids": rejected_ids,
        "all_accepted": bool(entries) and not rejected_ids,
    }


def receipt_json(receipt: Mapping) -> str:
    """Canonical JSON text of a verification receipt (the controller persists it)."""
    return canonical(receipt)


def load_dossier_dir(path) -> dict:
    """Read-only adapter: map each ``*.json`` file directly inside ``path`` to its bytes."""
    directory = pathlib.Path(path)
    files = {}
    for entry in sorted(directory.iterdir(), key=lambda item: item.name):
        if entry.is_file() and entry.name.endswith(".json"):
            files[entry.name] = entry.read_bytes()
    return files


def _digest_source(content: Any) -> bytes:
    """Exact bytes the digest commits to for presented content."""
    if isinstance(content, Mapping):
        return canonical(content).encode("utf-8")
    if isinstance(content, str):
        return content.encode("utf-8")
    if isinstance(content, (bytes, bytearray)):
        return bytes(content)
    raise TypeError(f"negative evidence content must be bytes, str or a JSON object, got {type(content).__name__}")


def _document_of(content: Any) -> Any:
    """Parse presented content as strict JSON (a pre-parsed mapping passes through)."""
    if isinstance(content, Mapping):
        return dict(content)
    return strict_json_loads(_digest_source(content))


def _require_object(document: Any) -> dict:
    if not isinstance(document, dict):
        raise ValueError(f"negative evidence document must be a JSON object, got {type(document).__name__}")
    return document


def strict_json_loads(raw: bytes) -> Any:
    """Strict JSON parse: UTF-8, unique keys, no NaN/Infinity; returns the value."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"negative evidence content is not valid UTF-8: {exc}") from exc
    return json.loads(text, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_non_finite)


def _reject_duplicate_keys(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate JSON key {key!r} affirms nothing")
        seen[key] = value
    return seen


def _reject_non_finite(constant: str):
    raise ValueError(f"non-finite number {constant!r} is not valid JSON")


def _argv_ok(argv: Any) -> bool:
    if not isinstance(argv, list) or not argv:
        return False
    for command in argv:
        if not isinstance(command, list) or not command:
            return False
        for token in command:
            if not isinstance(token, str) or not token:
                return False
    return True
