"""Pure numeric metadata validation for release manifest entries.

Compatible with ``verify_app`` in ``deploy/conversation/release_checks.py``:
manifest entries declare ``mode`` (permission bits as checked via
``stat.S_IMODE``) and ``bytes`` (checked against ``st_size``).  This module is
read-only and touches no filesystem, network or release state.  A match only
concerns declared/observed numeric metadata; it never qualifies a release.
"""
from __future__ import annotations

import stat

MAX_MODE = 0o7777
MAX_BYTES = (1 << 63) - 1
SCOPE_NOTICE = "numeric metadata only; does not qualify a release"


def _require_int(value, tag):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(tag)
    return value


def _check_mode(value, tag):
    value = _require_int(value, tag)
    if value < 0 or value > MAX_MODE:
        raise ValueError(tag)
    return value


def _check_bytes(value, tag):
    value = _require_int(value, tag)
    if value < 0 or value > MAX_BYTES:
        raise ValueError(tag)
    return value


def validate_declared_numeric(entry):
    """Validate declared numeric fields of one manifest file entry.

    Missing keys, ``None`` and booleans are refused.  Zero bytes is a valid
    declared length and is distinct from an absent declaration.
    """
    if not isinstance(entry, dict):
        raise ValueError("declared entry must be a mapping")
    if "mode" not in entry or "bytes" not in entry:
        raise ValueError("missing declared numeric metadata")
    if entry["mode"] is None or entry["bytes"] is None:
        raise ValueError("missing declared numeric metadata")
    return {
        "mode": _check_mode(entry["mode"], "invalid declared mode"),
        "bytes": _check_bytes(entry["bytes"], "invalid declared bytes"),
    }


def validate_observed_numeric(observed):
    """Validate observed numeric metadata.

    Accepts a mapping with ``mode``/``bytes`` or an ``os.stat_result``-like
    object.  For a stat result the file must be regular and mode is reduced
    with ``stat.S_IMODE`` exactly as ``verify_app`` does.
    """
    if observed is None:
        raise ValueError("missing observed metadata")
    if isinstance(observed, dict):
        if "mode" not in observed or "bytes" not in observed:
            raise ValueError("missing observed numeric metadata")
        if observed["mode"] is None or observed["bytes"] is None:
            raise ValueError("missing observed numeric metadata")
        mode, size = observed["mode"], observed["bytes"]
    else:
        try:
            raw_mode = observed.st_mode
            raw_size = observed.st_size
        except AttributeError as exc:
            raise ValueError("unsupported observed metadata") from exc
        if not stat.S_ISREG(raw_mode):
            raise ValueError("observed path is not a regular file")
        mode, size = stat.S_IMODE(raw_mode), raw_size
    return {
        "mode": _check_mode(mode, "invalid observed mode"),
        "bytes": _check_bytes(size, "invalid observed bytes"),
    }


def validate_entry_numeric(entry, observed):
    """Check one declared manifest entry against one observed stat/metadata.

    Returns a scoped match record.  Returns ``ValueError`` tagged messages on
    any invalid, missing or differing value; never reports release
    qualification.
    """
    declared = validate_declared_numeric(entry)
    seen = validate_observed_numeric(observed)
    if declared["mode"] != seen["mode"]:
        raise ValueError("observed mode mismatch")
    if declared["bytes"] != seen["bytes"]:
        raise ValueError("observed bytes mismatch")
    return {
        "status": "NUMERIC_METADATA_MATCH_SCOPE_ONLY",
        "scope": SCOPE_NOTICE,
        "declared": declared,
        "observed": seen,
    }


def validate_entries_numeric(entries, observed_by_name):
    """Validate a mapping of manifest entries against observed metadata.

    ``observed_by_name`` must cover exactly the same names; extra or missing
    names are refused.  Zero-byte entries are validated like any other size.
    """
    if not isinstance(entries, dict) or not isinstance(observed_by_name, dict):
        raise ValueError("entries and observations must be mappings")
    if set(entries) != set(observed_by_name):
        raise ValueError("observed file set mismatch")
    checked = {}
    for name in sorted(entries):
        if not isinstance(name, str) or not name:
            raise ValueError("invalid entry name")
        if name not in observed_by_name:
            raise ValueError("missing observed metadata")
        checked[name] = validate_entry_numeric(entries[name], observed_by_name[name])
    return {
        "status": "NUMERIC_METADATA_MATCH_SCOPE_ONLY",
        "scope": SCOPE_NOTICE,
        "entries": checked,
    }
