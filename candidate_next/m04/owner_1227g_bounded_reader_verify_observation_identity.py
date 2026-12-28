"""Concordance report of one document observation against its documentary demand.

DEV candidate for OWNER-20261227-G-M04 (bounded reader, verify, observation
identity). It reads the versioned contract in
``jarvis/authorized_document_reader.py`` (``BoundedDocumentAdapter.verify``) and
reports, for one ``(request, lease binding, observation)`` triple, whether the
observation is concordant and *why* not, keeping three questions separate:

- ``request_identity`` (identite de demande): the pair is accepted by the
  versioned ``bind()`` contract and the observation's ``source_vector_sha256``
  equals the vector of this exact request. The expected vector is derived from
  the declared per-file SHA-256 values, so the decision needs no read; when the
  demand declares no SHA-256 the dimension is honestly UNKNOWN.
- ``lease_binding`` (liaison bail): the observation embeds this exact lease
  (task_id, generation, attempt_count, request_sha256, lease_id) with matching
  types, field by field, and the mismatching fields are listed.
- ``observation``: the private observation object itself is structurally valid:
  exact keys, schema, hex digests, bounded ``found`` counts, and its own
  ``observation_sha256`` self-digest.

An optional fourth dimension, ``content``, performs exact re-computation through
a caller-supplied ``rescan`` callback (normally ``BoundedDocumentAdapter.read``
over fictitious fixtures).

This module performs no filesystem, network or model access of its own. The
``rescan`` callback is invoked at most once and only when the three identity
dimensions already agree, so a receipt produced for another request or another
lease is rejected without any private read.

Verdicts: CONCORDANT only after an exact content match; NOT_CONCORDANT as soon
as any dimension mismatches; UNVERIFIED when nothing mismatches but the
observation still cannot be confirmed (no recompute, recompute refused, or
request identity underivable without a read).

Run ``python3 owner_1227g_bounded_reader_verify_observation_identity.py`` for a
self-contained in-memory demonstration.
"""
from __future__ import annotations

import re

from jarvis.authorized_document_reader import (
    BASE_FILE, LEASE, MAX_TERMS, MAX_TOTAL, PRIVATE_KEYS, REQUEST,
    V1_OBSERVATION, as_bytes, bind, freeze, hexof, path_ok, safe,
)
from jarvis.core import Refusal, digest

CONCORDANCE_SCHEMA = "JARVIS-M04-LEASE-DOCUMENT-CONCORDANCE/1"
# Mirrors the "found" object built by BoundedDocumentAdapter._scan.
FOUND_KEYS = {"documents", "queries", "matched_terms", "distinct_matched_lines", "total_occurrences"}

CONCORDANT = "CONCORDANT"
NOT_CONCORDANT = "NOT_CONCORDANT"
UNVERIFIED = "UNVERIFIED"
NONE = "NONE"

# Checked reasons are JSON-safe strings; UNKNOWN only makes a claim UNVERIFIED.
_FREEZE_ERRORS = (Refusal, ValueError, TypeError, UnicodeError, RecursionError)


def is_concordant(report):
    return type(report) is dict and report.get("verdict") == CONCORDANT


def _bound_issues(request, binding):
    """Best-effort reasons when the versioned bind() contract refuses the pair.

    Only used for reporting granularity: the caller already knows bind() failed.
    """
    issues = []
    if type(request) is not dict or request.keys() != REQUEST:
        return ["REQUEST_KEYS_INVALID"]
    if type(binding) is not dict or binding.keys() != LEASE:
        issues.append("BINDING_KEYS_INVALID")
    files = request["files"]
    if type(files) is not list or len(files) != 7:
        issues.append("REQUEST_FILE_COUNT_INVALID")
    if not safe(request["owner"], 128) or not safe(request["recipient"], 128):
        issues.append("REQUEST_PARTY_INVALID")
    repository = request["repository"]
    if not (type(repository) is str
            and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
            and len(repository) <= 180
            and all(part not in (".", "..") for part in repository.split("/"))):
        issues.append("REQUEST_REPOSITORY_INVALID")
    if not hexof(request["task_id"], 64):
        issues.append("REQUEST_TASK_ID_INVALID")
    if not hexof(request["commit"], 40):
        issues.append("REQUEST_COMMIT_INVALID")
    if type(files) is list:
        seen = set()
        for index, doc in enumerate(files):
            if type(doc) is not dict or doc.keys() not in (BASE_FILE, BASE_FILE | {"sha256"}):
                issues.append(f"REQUEST_FILE_{index}_KEYS_INVALID")
                continue
            path, blob, terms = doc["path"], doc["blob_oid"], doc["terms"]
            if not path_ok(path) or path in seen:
                issues.append(f"REQUEST_FILE_{index}_PATH_INVALID")
            if not hexof(blob, 40):
                issues.append(f"REQUEST_FILE_{index}_BLOB_INVALID")
            if not (type(terms) is list and 1 <= len(terms) <= MAX_TERMS
                    and all(safe(term, 128) for term in terms)
                    and len(terms) == len(set(terms))):
                issues.append(f"REQUEST_FILE_{index}_TERMS_INVALID")
            if "sha256" in doc and not hexof(doc["sha256"], 64):
                issues.append(f"REQUEST_FILE_{index}_SHA_INVALID")
            seen.add(path)
    if type(binding) is dict and binding.keys() == LEASE:
        for key in ("generation", "attempt_count"):
            if not (type(binding[key]) is int and 1 <= binding[key] <= 2**31 - 1):
                issues.append(f"BINDING_{key.upper()}_INVALID")
        if not hexof(binding["task_id"], 64):
            issues.append("BINDING_TASK_ID_INVALID")
        elif binding["task_id"] != request["task_id"]:
            issues.append("BINDING_NOT_FOR_REQUEST")
        if not safe(binding["lease_id"], 128):
            issues.append("BINDING_LEASE_ID_INVALID")
        if not hexof(binding["request_sha256"], 64):
            issues.append("BINDING_REQUEST_SHA_INVALID")
    if not issues:
        try:
            expected = digest(as_bytes(freeze(request)))
        except _FREEZE_ERRORS:
            issues.append("REQUEST_NOT_CANONICAL")
        else:
            if binding["request_sha256"] != expected:
                issues.append("REQUEST_DIGEST_MISMATCH")
    return issues


def _expected_vector(request):
    """Expected source_vector_sha256 derived from declared SHAs, or None."""
    if type(request) is not dict or request.keys() != REQUEST:
        return None
    files = request["files"]
    if type(files) is not list:
        return None
    vector = []
    for doc in files:
        if type(doc) is not dict or doc.keys() not in (BASE_FILE, BASE_FILE | {"sha256"}):
            return None
        if "sha256" not in doc or not hexof(doc["blob_oid"], 40) or not hexof(doc["sha256"], 64):
            return None
        vector.append([doc["blob_oid"], doc["sha256"]])
    return digest(as_bytes(vector))


def _check_observation(observation):
    """Structural integrity of the private observation object."""
    if type(observation) is not dict:
        return {"status": "MISMATCH", "reason": "OBSERVATION_NOT_OBJECT"}, None
    if observation.keys() != PRIVATE_KEYS:
        return {"status": "MISMATCH", "reason": "OBSERVATION_KEYS_INVALID",
                "keys": sorted(str(key) for key in observation)}, None
    if observation.get("schema") != V1_OBSERVATION:
        return {"status": "MISMATCH", "reason": "OBSERVATION_SCHEMA_INVALID"}, None
    if not hexof(observation.get("source_vector_sha256"), 64) \
            or not hexof(observation.get("observation_sha256"), 64):
        return {"status": "MISMATCH", "reason": "OBSERVATION_HASH_INVALID"}, None
    counts = observation.get("found")
    if type(counts) is not dict or counts.keys() != FOUND_KEYS:
        return {"status": "MISMATCH", "reason": "OBSERVATION_FOUND_INVALID"}, None
    if not all(type(value) is int and 0 <= value <= MAX_TOTAL * MAX_TERMS
               for value in counts.values()):
        return {"status": "MISMATCH", "reason": "OBSERVATION_FOUND_INVALID"}, None
    try:
        frozen = freeze(observation)
    except _FREEZE_ERRORS as exc:
        return {"status": "MISMATCH", "reason": "OBSERVATION_NOT_CANONICAL",
                "detail": str(exc)}, None
    if frozen["observation_sha256"] != digest(
            as_bytes({key: value for key, value in frozen.items()
                      if key != "observation_sha256"})):
        return {"status": "MISMATCH", "reason": "OBSERVATION_DIGEST_MISMATCH"}, None
    return {"status": "MATCH", "reason": "OBSERVATION_INTEGRAL"}, frozen


def _check_lease(binding, binding_ref, observation):
    """Field-by-field equality of the embedded lease against the expected one."""
    if type(binding) is not dict or binding.keys() != LEASE:
        return {"status": "MISMATCH", "reason": "BINDING_INVALID", "fields": []}
    lease = observation.get("lease") if type(observation) is dict else None
    if type(lease) is not dict or lease.keys() != LEASE:
        return {"status": "MISMATCH", "reason": "OBSERVATION_LEASE_INVALID", "fields": []}
    fields = sorted(key for key in LEASE
                    if not (type(lease[key]) is type(binding_ref[key])
                            and lease[key] == binding_ref[key]))
    if fields:
        return {"status": "MISMATCH", "reason": "LEASE_MISMATCH", "fields": fields}
    return {"status": "MATCH", "reason": "LEASE_BOUND", "fields": []}


def _check_identity(request, binding, observation, bound):
    """Identity of the demand: bind() acceptance plus the request source vector."""
    if bound is None:
        issues = _bound_issues(request, binding) or ["REQUEST_BINDING_REFUSED"]
        return {"status": "MISMATCH", "reason": issues[0], "issues": issues}
    vector = observation.get("source_vector_sha256") if type(observation) is dict else None
    if not hexof(vector, 64):
        return {"status": "UNKNOWN", "reason": "OBSERVATION_SOURCE_UNREADABLE", "issues": []}
    expected = _expected_vector(request)
    if expected is None:
        return {"status": "UNKNOWN", "reason": "REQUEST_SOURCE_VECTOR_UNDERIVABLE",
                "issues": []}
    if vector != expected:
        return {"status": "MISMATCH", "reason": "SOURCE_VECTOR_MISMATCH",
                "issues": [], "expected": expected, "observed": vector}
    return {"status": "MATCH", "reason": "IDENTITY_BOUND", "issues": []}


def _check_content(request, binding, frozen_observation, rescan):
    """Single exact re-computation, only reached once identity already agrees."""
    try:
        exact = rescan(request, binding)
    except Refusal as exc:
        return {"status": "UNAVAILABLE", "reason": "CONTENT_UNAVAILABLE", "detail": str(exc)}
    if type(exact) is not dict:
        return {"status": "UNAVAILABLE", "reason": "CONTENT_UNAVAILABLE",
                "detail": "rescan result is not an object"}
    try:
        frozen_exact = freeze(exact)
    except _FREEZE_ERRORS as exc:
        return {"status": "UNAVAILABLE", "reason": "CONTENT_UNAVAILABLE",
                "detail": str(exc)}
    if as_bytes(frozen_exact) == as_bytes(frozen_observation):
        return {"status": "MATCH", "reason": "CONTENT_MATCH"}
    return {"status": "MISMATCH", "reason": "CONTENT_MISMATCH"}


def _verdict(dimensions, content):
    for check in dimensions:
        if check["status"] == "MISMATCH":
            return NOT_CONCORDANT, check["reason"]
    if content["status"] == "MISMATCH":
        return NOT_CONCORDANT, content["reason"]
    if content["status"] == "MATCH":
        return CONCORDANT, NONE
    for check in dimensions:
        if check["status"] == "UNKNOWN":
            return UNVERIFIED, check["reason"]
    return UNVERIFIED, content["reason"]


def concordance_report(request, binding, observation, *, rescan=None):
    """Concordance report; never raises on adversarial input, never does I/O."""
    try:
        bound = bind(request, binding)
    except _FREEZE_ERRORS:
        bound = None
    observation_check, frozen = _check_observation(observation)
    lease_check = _check_lease(binding, bound[1] if bound is not None else binding,
                               observation)
    identity_check = _check_identity(request, binding, observation, bound)
    dimensions = (observation_check, lease_check, identity_check)
    if any(check["status"] == "MISMATCH" for check in dimensions) or frozen is None:
        content = {"status": "SKIPPED", "reason": "CONTENT_SKIPPED"}
    elif rescan is None:
        content = {"status": "NOT_COMPARED", "reason": "CONTENT_NOT_COMPARED"}
    else:
        content = _check_content(request, binding, frozen, rescan)
    verdict, reason = _verdict(dimensions, content)
    return {
        "schema": CONCORDANCE_SCHEMA,
        "verdict": verdict,
        "reason": reason,
        "checks": {
            "request_identity": identity_check,
            "lease_binding": lease_check,
            "observation": observation_check,
            "content": content,
        },
    }


def format_report(report):
    """Human-readable concordance report."""
    lines = [f"concordance {report['schema']}",
             f"verdict: {report['verdict']}",
             f"reason: {report['reason']}"]
    for name in ("request_identity", "lease_binding", "observation", "content"):
        check = report["checks"][name]
        line = f"- {name}: {check['status']} ({check['reason']})"
        if check.get("fields"):
            line += f" fields={','.join(check['fields'])}"
        if check.get("issues"):
            line += f" issues={','.join(check['issues'])}"
        lines.append(line)
    return "\n".join(lines)


def _demo():
    """Self-contained in-memory demonstration; no filesystem or network access."""
    import hashlib

    from jarvis.authorized_document_reader import BoundedDocumentAdapter

    docs = {f"doc{index}.txt": (f"line {index} alpha\n".encode("utf-8"), ["alpha"])
            for index in range(7)}
    files = []
    for path, (raw, terms) in sorted(docs.items()):
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\x00" + raw).hexdigest()
        files.append({"path": path, "blob_oid": blob, "terms": terms,
                      "sha256": digest(raw)})
    request = {"owner": "m04", "repository": "acme/jarvis", "commit": "c" * 40,
               "task_id": "a" * 64, "recipient": "owner", "files": files}
    binding = {"task_id": request["task_id"], "generation": 1, "attempt_count": 1,
               "request_sha256": digest(as_bytes(freeze(request))),
               "lease_id": "demo-lease"}
    adapter = BoundedDocumentAdapter(lambda path, blob: docs[path][0],
                                      lambda lease: True)
    observation = adapter.read(request, binding)
    print(format_report(concordance_report(request, binding, observation,
                                           rescan=adapter.read)))
    foreign = dict(binding, lease_id="other-lease")
    print(format_report(concordance_report(request, foreign, observation)))


if __name__ == "__main__":
    _demo()
