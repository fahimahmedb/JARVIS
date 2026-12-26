"""B89-M01 checkpoint reader compatibility — strictly read-only DEV candidate.

Decides, from a supplied synthetic checkpoint manifest only, whether this
reader knows the checkpoint to be read-only compatible: exact schema version
and snapshot identity, honest UNKNOWN for unseen versions or unverified
evidence, and fail-closed verdicts for stale or mismatched checkpoints.

Guarantees (test-pinned):
- Every input is supplied by the caller (manifest bytes, snapshot bytes,
  evidence blobs, or the explicit caller-supplied file paths). The reader
  never consults live state, never opens manifest-declared locations, never
  fetches anything, and never launches a process.
- No write, no mutation, no restoration. Effectful restoration is refused
  unconditionally and without an enabling parameter: planning and execution
  belong to a distinct authority (the B29 rollback planner behind an
  explicit OWNER admission), never to this reader. This module is therefore
  distinct from B29-M01-ROLLBACK-CANDIDATE, which it never replays.
- Manifest content is untrusted data. It is parsed with strict JSON
  (unique keys, no non-finite constants) and an exact-key schema with
  well-formedness checks; any structural violation is a Refusal, never a
  guessed compatibility.

Scope: DEV_CANDIDATE_ONLY on synthetic fixtures. No runtime, no production,
no native qualification, no network, no secrets, zero additional cost.
Compatibility with the real B29 archive format is UNKNOWN here: its library
is not present in this workspace and do_not_replay_local is honored; the
synthetic manifest schema below is an independent fixture schema.

Self-contained stdlib-only module so the candidate artifact stays runnable
in the independent recipe repo. Refusal/digest/strict-JSON semantics mirror
jarvis/core.py and jarvis/model.py (provenance: JARVIS base f133dc77).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "Refusal",
    "Compatibility",
    "SCHEMA_VERSION",
    "KNOWN_SCHEMA",
    "EVIDENCE_ARTIFACTS",
    "MAX_MANIFEST_BYTES",
    "STATUS_KNOWN_READONLY_COMPATIBLE",
    "STATUS_UNKNOWN_SCHEMA_COMPATIBILITY",
    "STATUS_STALE_CHECKPOINT",
    "STATUS_INCOMPLETE_RECEIPT",
    "STATUS_SNAPSHOT_IDENTITY_MISMATCH",
    "STATUS_EVIDENCE_IDENTITY_MISMATCH",
    "STATUS_CLASS",
    "RESTORATION_REFUSED",
    "digest",
    "inspect_checkpoint",
    "inspect_checkpoint_files",
    "request_restoration",
]

# Bounded parse, mirroring the fixture byte cap of jarvis/core.py MAX_BYTES.
MAX_MANIFEST_BYTES = 1024 * 1024

# The only schema version this reader knows how to interpret. The value is
# the known compatibility mode: v1 manifests are known to be inspectable
# strictly read-only. A version absent from this map is UNKNOWN: the reader
# never guesses compatibility from a merely parseable document.
SCHEMA_VERSION = 1
KNOWN_SCHEMA = {1: "READONLY"}

# Evidence artifacts every valid v1 manifest must declare exactly.
EVIDENCE_ARTIFACTS = ("receipt", "log")

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

STATUS_KNOWN_READONLY_COMPATIBLE = "KNOWN_READONLY_COMPATIBLE"
STATUS_UNKNOWN_SCHEMA_COMPATIBILITY = "UNKNOWN_SCHEMA_COMPATIBILITY"
STATUS_STALE_CHECKPOINT = "STALE_CHECKPOINT"
STATUS_INCOMPLETE_RECEIPT = "INCOMPLETE_RECEIPT"
STATUS_SNAPSHOT_IDENTITY_MISMATCH = "SNAPSHOT_IDENTITY_MISMATCH"
STATUS_EVIDENCE_IDENTITY_MISMATCH = "EVIDENCE_IDENTITY_MISMATCH"

# Verdict classes stay explicit: only a fully verified known version is a
# read-only PASS. Unverified content is UNKNOWN, never a soft PASS, and
# proven integrity or lineage failures are BLOCK, never UNKNOWN.
STATUS_CLASS = {
    STATUS_KNOWN_READONLY_COMPATIBLE: "PASS_READONLY",
    STATUS_UNKNOWN_SCHEMA_COMPATIBILITY: "UNKNOWN",
    STATUS_STALE_CHECKPOINT: "BLOCK",
    STATUS_INCOMPLETE_RECEIPT: "UNKNOWN",
    STATUS_SNAPSHOT_IDENTITY_MISMATCH: "BLOCK",
    STATUS_EVIDENCE_IDENTITY_MISMATCH: "BLOCK",
}

RESTORATION_REFUSED = "RESTORATION_REFUSED"


class Refusal(RuntimeError):
    """Deterministic fail-closed rejection; the reader never guesses."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _need(condition, reason):
    if not condition:
        raise Refusal(reason)


def _unique_pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise Refusal("DUPLICATE_JSON_KEY")
        out[key] = value
    return out


def _refuse_constant(name):
    raise Refusal("NONFINITE_JSON")


def _strict_json(data):
    try:
        return json.loads(data, object_pairs_hook=_unique_pairs,
                          parse_constant=_refuse_constant)
    except Refusal:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise Refusal("INVALID_JSON") from exc


@dataclass(frozen=True)
class Compatibility:
    """Immutable reader-side compatibility verdict for one supplied manifest."""

    status: str
    checkpoint_id: str | None
    schema_version: int | None
    verified: frozenset = field(default_factory=frozenset)
    missing: frozenset = field(default_factory=frozenset)
    mismatched: frozenset = field(default_factory=frozenset)
    reason: str = ""
    superseded_by: str | None = None

    def as_dict(self):
        return {
            "status": self.status,
            "verdict_class": STATUS_CLASS[self.status],
            "checkpoint_id": self.checkpoint_id,
            "schema_version": self.schema_version,
            "verified": sorted(self.verified),
            "missing": sorted(self.missing),
            "mismatched": sorted(self.mismatched),
            "reason": self.reason,
            "superseded_by": self.superseded_by,
        }


def _strict_count(value):
    # type() rejects bool, which is an int subclass: a declared byte count
    # of True/False is a schema violation, not a size.
    return type(value) is int and value >= 0


def _validate_known_manifest(doc):
    """Exact-key, strict-type validation of the known v1 schema."""
    _need(type(doc) is dict, "INVALID_MANIFEST")
    _need(set(doc) == {"schema_version", "checkpoint_id", "snapshot",
                       "lineage", "evidence"}, "INVALID_MANIFEST")
    _need(type(doc["checkpoint_id"]) is str and SAFE_ID.fullmatch(doc["checkpoint_id"]),
          "INVALID_MANIFEST")

    snapshot = doc["snapshot"]
    _need(type(snapshot) is dict and set(snapshot) == {"sha256", "bytes"},
          "INVALID_MANIFEST")
    _need(type(snapshot["sha256"]) is str and HEX64.fullmatch(snapshot["sha256"]),
          "INVALID_MANIFEST")
    _need(_strict_count(snapshot["bytes"]), "INVALID_MANIFEST")

    lineage = doc["lineage"]
    _need(type(lineage) is dict and set(lineage) == {"sequence", "superseded_by"},
          "INVALID_MANIFEST")
    _need(_strict_count(lineage["sequence"]), "INVALID_MANIFEST")
    superseded_by = lineage["superseded_by"]
    _need(superseded_by is None or (type(superseded_by) is str
                                    and SAFE_ID.fullmatch(superseded_by)),
          "INVALID_MANIFEST")

    evidence = doc["evidence"]
    _need(type(evidence) is dict and set(evidence) == set(EVIDENCE_ARTIFACTS),
          "INVALID_MANIFEST")
    for name in EVIDENCE_ARTIFACTS:
        artifact = evidence[name]
        _need(type(artifact) is dict and set(artifact) == {"sha256", "bytes"},
              "INVALID_MANIFEST")
        _need(type(artifact["sha256"]) is str and HEX64.fullmatch(artifact["sha256"]),
              "INVALID_MANIFEST")
        _need(_strict_count(artifact["bytes"]), "INVALID_MANIFEST")
    return doc


def inspect_checkpoint(manifest_bytes, snapshot_bytes=None, evidence_blobs=None):
    """Pure bytes-only compatibility inspection. Performs no I/O at all.

    snapshot_bytes and evidence_blobs are caller-supplied content matching
    the manifest declarations. Content that is declared but not supplied is
    reported missing (INCOMPLETE_RECEIPT), never assumed; supplied content
    whose digest or size diverges from the declaration is a BLOCK mismatch.
    """
    _need(type(manifest_bytes) is bytes, "INVALID_MANIFEST")
    _need(len(manifest_bytes) <= MAX_MANIFEST_BYTES, "MANIFEST_TOO_LARGE")
    doc = _strict_json(manifest_bytes)
    _need(type(doc) is dict, "INVALID_MANIFEST")
    _need("schema_version" in doc, "INVALID_MANIFEST")
    version = doc["schema_version"]
    _need(type(version) is int and not isinstance(version, bool), "INVALID_MANIFEST")

    # Version gate first: an unseen version has unknown semantics, so no
    # other field may be interpreted or trusted beyond echoing the version.
    if version not in KNOWN_SCHEMA:
        return Compatibility(
            status=STATUS_UNKNOWN_SCHEMA_COMPATIBILITY,
            checkpoint_id=None,
            schema_version=version,
            reason="SCHEMA_VERSION_NOT_KNOWN_READONLY",
        )

    manifest = _validate_known_manifest(doc)

    # Staleness is decided from the supplied manifest only. A superseded
    # checkpoint is refused as current regardless of its content.
    superseded_by = manifest["lineage"]["superseded_by"]
    if superseded_by is not None:
        return Compatibility(
            status=STATUS_STALE_CHECKPOINT,
            checkpoint_id=manifest["checkpoint_id"],
            schema_version=version,
            reason="SUPERSEDED_BY_CURRENT_CHECKPOINT",
            superseded_by=superseded_by,
        )

    verified, missing, mismatched = [], [], []

    if snapshot_bytes is None:
        missing.append("snapshot")
    else:
        _need(type(snapshot_bytes) is bytes, "INVALID_SNAPSHOT")
        declared = manifest["snapshot"]
        if (digest(snapshot_bytes) != declared["sha256"]
                or len(snapshot_bytes) != declared["bytes"]):
            mismatched.append("snapshot")
        else:
            verified.append("snapshot")

    if evidence_blobs is None:
        blobs = {}
    else:
        _need(type(evidence_blobs) is dict, "INVALID_EVIDENCE_BLOBS")
        _need(all(type(name) is str for name in evidence_blobs),
              "INVALID_EVIDENCE_BLOBS")
        _need(set(evidence_blobs) <= set(EVIDENCE_ARTIFACTS), "UNDECLARED_EVIDENCE")
        blobs = evidence_blobs

    for name in EVIDENCE_ARTIFACTS:
        blob = blobs.get(name)
        if blob is None:
            missing.append(name)
            continue
        _need(type(blob) is bytes, "INVALID_EVIDENCE_BLOB")
        declared = manifest["evidence"][name]
        if digest(blob) != declared["sha256"] or len(blob) != declared["bytes"]:
            mismatched.append(name)
        else:
            verified.append(name)

    if mismatched:
        # A proven integrity failure is stronger than an absence: report the
        # mismatch, keep whatever else was verified for auditability. Snapshot
        # identity is the primary artifact and takes precedence when both a
        # snapshot and an evidence artifact diverge.
        status = (STATUS_SNAPSHOT_IDENTITY_MISMATCH if "snapshot" in mismatched
                  else STATUS_EVIDENCE_IDENTITY_MISMATCH)
        reason = "DECLARED_IDENTITY_DIVERGES_FROM_SUPPLIED_CONTENT"
    elif missing:
        status, reason = STATUS_INCOMPLETE_RECEIPT, "DECLARED_CONTENT_NOT_SUPPLIED"
    else:
        status, reason = STATUS_KNOWN_READONLY_COMPATIBLE, "EXACT_SCHEMA_SNAPSHOT_AND_EVIDENCE_VERIFIED"

    return Compatibility(
        status=status,
        checkpoint_id=manifest["checkpoint_id"],
        schema_version=version,
        verified=frozenset(verified),
        missing=frozenset(missing),
        mismatched=frozenset(mismatched),
        reason=reason,
    )


def inspect_checkpoint_files(manifest_path, snapshot_path=None, evidence_paths=None):
    """Read-only file convenience over the bytes-only core.

    Only caller-supplied paths are opened, in read-binary mode. Manifest-
    declared locations are never opened: the manifest is data, not a route
    to the filesystem.
    """
    _need(isinstance(manifest_path, (str, Path)), "INVALID_MANIFEST_PATH")
    if evidence_paths is not None:
        _need(type(evidence_paths) is dict, "INVALID_EVIDENCE_PATHS")
        _need(all(type(name) is str and isinstance(path, (str, Path))
                  for name, path in evidence_paths.items()), "INVALID_EVIDENCE_PATHS")
    manifest_bytes = Path(manifest_path).read_bytes()
    snapshot_bytes = None
    if snapshot_path is not None:
        _need(isinstance(snapshot_path, (str, Path)), "INVALID_SNAPSHOT_PATH")
        snapshot_bytes = Path(snapshot_path).read_bytes()
    evidence_blobs = None
    if evidence_paths is not None:
        evidence_blobs = {name: Path(path).read_bytes()
                          for name, path in evidence_paths.items()}
    return inspect_checkpoint(manifest_bytes, snapshot_bytes, evidence_blobs)


def request_restoration(compatibility):
    """Unconditional refusal: this reader never plans or performs restoration.

    The argument is accepted for call-site ergonomics and ignored entirely:
    no verdict — including KNOWN_READONLY_COMPATIBLE — carries restoration
    authority, and there is no parameter or flag that changes this record.
    Effectful restoration requires a distinct authority: an admitted B29
    rollback plan plus an explicit OWNER admission.
    """
    return {
        "status": RESTORATION_REFUSED,
        "reason": "SEPARATE_AUTHORITY_REQUIRED",
        "requested_by": "B89-M01-CHECKPOINT-COMPATIBILITY",
        "distinct_from": "B29-M01-ROLLBACK-CANDIDATE",
        "note": "Read-only compatibility verdicts grant no restoration or "
                "launch authority; a separate admitted plan is required.",
    }
