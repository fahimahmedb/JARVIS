"""M01 release gate coupling M02 abstention evidence with M04 provenance."""
import hashlib
import json
from collections.abc import Mapping

_BLOCKED = {"ABSTAIN", "ABSTAINED", "ABSTENTION", "INCOMPLETE", "BLOCKED",
            "FAIL", "FAILED", "PENDING", "MISSING", "REJECT", "REJECTED"}
_ALLOWED = {"GROUNDED", "COMPLETE", "PASS", "PASSED", "ALLOW", "OK", "READY"}


def _first(mapping, *keys):
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _add(reasons, code):
    if code not in reasons:
        reasons.append(code)


def _canonical_digest(inventory):
    payload = {k: inventory.get(k) for k in ("schema", "source_version", "files") if k in inventory}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _inventory_hash(inventory):
    declared = inventory.get("inventory_sha256")
    return declared if isinstance(declared, str) and declared.strip() else _canonical_digest(inventory)


def _norm_path(value):
    if not isinstance(value, str):
        return None
    value = value.replace("\\", "/").strip()
    parts = [p for p in value.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    return "/".join(parts)


def _check_abstention(abstention, reasons):
    if not isinstance(abstention, Mapping):
        _add(reasons, "INVALID_ABSTENTION_EVIDENCE")
        return
    observed = False
    abstained = abstention.get("abstained")
    if abstained is True:
        observed = True
        _add(reasons, "M02_ABSTAINED_GROUNDING_INCOMPLETE")
    elif abstained is False:
        observed = True
    status = _first(abstention, "status", "decision", "outcome", "grounding_status")
    if isinstance(status, str):
        normalized = status.strip().upper()
        if normalized in _BLOCKED:
            observed = True
            _add(reasons, "GROUNDING_INCOMPLETE")
        elif normalized in _ALLOWED:
            observed = True
    complete = abstention.get("grounding_complete")
    if complete is False:
        observed = True
        _add(reasons, "GROUNDING_INCOMPLETE")
    if complete is True:
        observed = True
    needs_reason = abstained is True or (isinstance(status, str) and
                                           status.strip().upper() in
                                           {"ABSTAIN", "ABSTAINED", "ABSTENTION"})
    reason = _first(abstention, "reason", "abstention_reason", "machine_reason")
    if needs_reason and not (isinstance(reason, str) and reason.strip()):
        _add(reasons, "M02_ABSTENTION_MISSING_REASON")
    if not observed:
        _add(reasons, "INVALID_ABSTENTION_EVIDENCE")


def _check_provenance(provenance, inventory, reasons):
    if not isinstance(provenance, Mapping):
        _add(reasons, "INVALID_PROVENANCE_EVIDENCE")
        return
    expected_hash = _inventory_hash(inventory)
    hashes = [_first(provenance, key) for key in
              ("manifest_sha256", "inventory_sha256", "candidate_manifest_sha256")]
    hashes = [h for h in hashes if h is not None]
    if not hashes:
        _add(reasons, "PROVENANCE_HASH_MISSING")
    elif any(not isinstance(h, str) or h.strip().lower() != expected_hash.strip().lower()
             for h in hashes):
        _add(reasons, "PROVENANCE_HASH_MISMATCH")
    if provenance.get("complete") is False:
        _add(reasons, "PROVENANCE_COVERAGE_INCOMPLETE")
    inv_files = inventory.get("files")
    if not isinstance(inv_files, (list, tuple)):
        _add(reasons, "INVALID_PROVENANCE_EVIDENCE")
        return
    inventory_by_path = {}
    for record in inv_files:
        if not isinstance(record, Mapping):
            _add(reasons, "INVALID_PROVENANCE_EVIDENCE")
            continue
        path = _norm_path(record.get("path"))
        if path is None:
            _add(reasons, "INVALID_PROVENANCE_EVIDENCE")
            continue
        inventory_by_path[path] = record
    entries = _first(provenance, "entries", "files", "sources")
    if entries is None:
        entries = []
    if not isinstance(entries, (list, tuple)):
        _add(reasons, "INVALID_PROVENANCE_EVIDENCE")
        return
    seen = set()
    source_version = inventory.get("source_version")
    for entry in entries:
        if not isinstance(entry, Mapping):
            _add(reasons, "PROVENANCE_ENTRY_INVALID")
            continue
        path = _norm_path(_first(entry, "path", "file"))
        if path is None or path not in inventory_by_path:
            _add(reasons, "PROVENANCE_ENTRY_INVALID")
            continue
        seen.add(path)
        record = inventory_by_path[path]
        if entry.get("sha256") != record.get("sha256"):
            _add(reasons, "PROVENANCE_DIGEST_MISMATCH")
        source_ref = entry.get("source_ref")
        if not (isinstance(source_ref, str) and source_ref.strip()):
            _add(reasons, "PROVENANCE_SOURCE_REF_MISSING")
        else:
            expected_refs = {record.get("source_version"), source_version}
            if source_ref not in expected_refs:
                _add(reasons, "PROVENANCE_SOURCE_MISMATCH")
    if set(inventory_by_path) - seen:
        _add(reasons, "PROVENANCE_COVERAGE_INCOMPLETE")


def gate_release(candidate_id, inventory, abstention, provenance):
    """Return one connected, fail-closed release readiness decision."""
    reasons = []
    if not isinstance(inventory, Mapping):
        return {"ready": False, "decision": "BLOCK", "candidate_id": candidate_id,
                "reasons": ["INVALID_INVENTORY_EVIDENCE"]}
    candidates = [candidate_id, _first(inventory, "candidate_id", "candidate"),
                  _first(abstention, "candidate_id", "candidate") if isinstance(abstention, Mapping) else None,
                  _first(provenance, "candidate_id", "candidate") if isinstance(provenance, Mapping) else None]
    if any(not isinstance(c, str) or not c.strip() for c in candidates):
        _add(reasons, "CANDIDATE_ID_MISSING")
    elif len(set(candidates)) != 1:
        _add(reasons, "CANDIDATE_MISMATCH")
    _check_abstention(abstention, reasons)
    _check_provenance(provenance, inventory, reasons)
    ready = not reasons
    return {"ready": ready, "decision": "ALLOW" if ready else "BLOCK",
            "candidate_id": candidate_id, "inventory_sha256": _inventory_hash(inventory),
            "reasons": reasons}
