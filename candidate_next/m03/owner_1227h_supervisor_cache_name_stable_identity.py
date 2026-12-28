"""Cache-naming report over the versioned mission contract ``cache_name``.

DEV_CANDIDATE_ONLY -- local input readiness, not product qualification.

REUSED from the versioned source (never rebuilt, never redefined):
* ``jarvis.supervisor.cache_name`` -- the authoritative mission cache identity
  ``[name, source_sha] -> sha256(...)+".fixture"``;
* ``jarvis.supervisor.task_id`` -- the authoritative task identity
  ``[project, op, cache_name, source_sha] -> sha256(...)``;
* ``jarvis.core.canonical`` / ``digest`` / ``SAFE_NAME`` / ``OPS`` / ``CAPS``
  and ``jarvis.memory.HEX64``.

This candidate adds only a *report* over synthetic specs -- a deterministic
mapping of specs to their mission cache names plus three explicit classes:

* ``missing_identity`` -- an identity that is absent or unusable (missing /
  non-text / non-allowlisted ``name``, missing / non-hex ``source_sha``, or a
  non-mapping spec). No cache name is ever derived for such a spec.
* ``ambiguous_names`` -- two specs that resolve to the *same* cache name while
  differing on an identifying field (``name``, ``source_sha``, ``op``,
  ``expected``, ``capability``): incompatible specs sharing one cache entry,
  reported with the exact conflicting fields.
* ``duplicate_identities`` -- the same identity admitted twice with only
  non-identifying differences (``label`` / ``priority``), which SFD excludes
  from functional identity: explicit, deduplicated, not ambiguous.

The report performs no filesystem, network or production effect: it never
stages, links, opens or creates any cache or cache file.
"""

from __future__ import annotations

import itertools
import json
import sys
from collections.abc import Mapping
from pathlib import Path

# Standalone execution: make the versioned package importable from any cwd.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from jarvis.core import CAPS, OPS, SAFE_NAME, Refusal, canonical
from jarvis.memory import HEX64
from jarvis.supervisor import cache_name, task_id

IDENTITY_FIELDS = ("name", "source_sha")
COMPARE_FIELDS = ("name", "source_sha", "op", "expected", "capability")
CONTRACT_CACHE_NAME = "jarvis.supervisor.cache_name"
CONTRACT_TASK_ID = "jarvis.supervisor.task_id"


def identity_reasons(spec):
    """Return every reason this spec has no usable cache identity (else ``[]``)."""
    if not isinstance(spec, Mapping):
        return ["SPEC_NOT_A_MAPPING"]
    reasons = []
    if "name" not in spec:
        reasons.append("MISSING_NAME_FIELD")
    elif not isinstance(spec["name"], str):
        reasons.append("NAME_NOT_TEXT")
    elif spec["name"] in {".", ".."} or not SAFE_NAME.fullmatch(spec["name"]):
        reasons.append("NAME_NOT_ALLOWLISTED")
    if "source_sha" not in spec:
        reasons.append("MISSING_SOURCE_SHA_FIELD")
    elif not isinstance(spec["source_sha"], str):
        reasons.append("SOURCE_SHA_NOT_TEXT")
    elif HEX64.fullmatch(spec["source_sha"]) is None:
        reasons.append("SOURCE_SHA_NOT_SHA256")
    return reasons


def identity_key(spec):
    """The canonical identity consumed by the contract ``cache_name``."""
    return canonical([spec["name"], spec["source_sha"]])


def task_identity(project, spec):
    """Reused ``supervisor.task_id`` when the op is present, else ``None``."""
    if not isinstance(spec, Mapping) or not isinstance(spec.get("op"), str):
        return None
    return task_id(project, spec)


def _dump(value):
    """Deterministic JSON text for ordering; never raises on odd inputs."""
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), default=repr)
    except (TypeError, ValueError):
        return repr(value)


def _field(spec, field):
    return spec.get(field) if isinstance(spec, Mapping) else None


def _notes(spec):
    notes = []
    if not isinstance(spec, Mapping):
        return ["SPEC_NOT_A_MAPPING"]
    if "op" not in spec:
        notes.append("TASK_ID_UNAVAILABLE")
    elif not isinstance(spec["op"], str) or spec["op"] not in OPS:
        notes.append("OP_NOT_ADMITTED")
    if "capability" in spec and (
            not isinstance(spec["capability"], str) or spec["capability"] not in CAPS):
        notes.append("CAPABILITY_NOT_ADMITTED")
    return notes


def naming_report(specs, *, project="synthetic-mission"):
    """Build the deterministic cache-naming report for synthetic specs.

    Pure function: no filesystem, no network, no cache creation, no mutation
    of ``specs``. Raises ``Refusal`` only for an invalid outer list/project.
    """
    if not isinstance(specs, (list, tuple)):
        raise Refusal("INVALID_SPEC_LIST")
    if not isinstance(project, str):
        raise Refusal("INVALID_PROJECT")

    entries = []
    missing = []
    for spec in specs:
        reasons = identity_reasons(spec)
        if reasons:
            missing.append({"reasons": reasons, "spec": spec})
            continue
        entries.append({
            "cache_name": cache_name(spec),
            "identity_key": identity_key(spec),
            "task_id": task_identity(project, spec),
            "notes": _notes(spec),
            "spec": dict(spec) if isinstance(spec, Mapping) else spec,
        })

    entries.sort(key=lambda e: (e["cache_name"], _dump(e["spec"])))
    missing.sort(key=lambda m: (tuple(m["reasons"]), _dump(m["spec"])))

    by_name = {}
    for entry in entries:
        by_name.setdefault(entry["cache_name"], []).append(entry)

    mapping = {}
    ambiguous = []
    duplicates = []
    for name in sorted(by_name):
        group = by_name[name]
        keys = sorted({e["identity_key"] for e in group})
        for key in keys:
            mapping[key] = name
        if len(group) == 1:
            continue
        conflicts = sorted({
            field
            for field in COMPARE_FIELDS
            for left, right in itertools.combinations(group, 2)
            if _field(left["spec"], field) != _field(right["spec"], field)
        })
        record = {"cache_name": name, "identity_keys": keys,
                  "conflicting_fields": conflicts}
        (ambiguous if conflicts else duplicates).append(record)

    return {
        "contract": {
            "cache_name": CONTRACT_CACHE_NAME,
            "task_id": CONTRACT_TASK_ID,
            "identity_inputs": list(IDENTITY_FIELDS),
            "compared_fields": list(COMPARE_FIELDS),
        },
        "project": project,
        "summary": {
            "admitted": len(entries),
            "missing_identity": len(missing),
            "ambiguous_names": len(ambiguous),
            "duplicate_identities": len(duplicates),
            "mapped_identities": len(mapping),
        },
        "entries": entries,
        "mapping": {key: mapping[key] for key in sorted(mapping)},
        "ambiguous_names": ambiguous,
        "duplicate_identities": duplicates,
        "missing_identity": missing,
        "cache_created": False,
    }


def render(report):
    """Compact human-readable rendering of a report (pure, deterministic)."""
    lines = [
        "cache-name report (contract %s)" % report["contract"]["cache_name"],
        "admitted=%d missing_identity=%d ambiguous_names=%d duplicate_identities=%d"
        % (report["summary"]["admitted"], report["summary"]["missing_identity"],
           report["summary"]["ambiguous_names"],
           report["summary"]["duplicate_identities"]),
    ]
    for entry in report["entries"]:
        lines.append("  %s -> %s (task_id=%s)" % (
            entry["identity_key"], entry["cache_name"], entry["task_id"]))
    for record in report["ambiguous_names"]:
        lines.append("  AMBIGUOUS %s conflicting=%s" % (
            record["cache_name"], ",".join(record["conflicting_fields"])))
    for record in report["duplicate_identities"]:
        lines.append("  DUPLICATE %s x%d" % (
            record["cache_name"], len(record["identity_keys"])))
    for item in report["missing_identity"]:
        lines.append("  MISSING %s (%s)" % (
            _dump(item["spec"]), ",".join(item["reasons"])))
    lines.append("cache_created=%s" % report["cache_created"])
    return "\n".join(lines)


DEMO_SPECS = [
    {"op": "line_count", "name": "alpha.txt", "expected": 2,
     "source_sha": "a" * 64, "label": "alpha", "priority": 10,
     "capability": "local"},
    {"op": "line_count", "name": "beta.txt", "expected": 1,
     "source_sha": "b" * 64, "label": "beta", "priority": 20,
     "capability": "local"},
    # Same cache name, different op: incompatible specs, must be AMBIGUOUS.
    {"op": "sha256", "name": "alpha.txt", "source_sha": "a" * 64,
     "label": "alpha as hash", "priority": 5, "capability": "local"},
    # Same identity, only non-identifying differences: DUPLICATE, not ambiguous.
    {"op": "line_count", "name": "alpha.txt", "expected": 2,
     "source_sha": "a" * 64, "label": "alpha reworded", "priority": 99,
     "capability": "local"},
    # Absent identity: must stay explicit, no name derived.
    {"op": "line_count", "expected": 1, "label": "no identity",
     "priority": 1, "capability": "local"},
]


def main():
    report = naming_report(DEMO_SPECS, project="m03-cache-name-demo")
    print(canonical(report))
    return report


if __name__ == "__main__":
    main()
