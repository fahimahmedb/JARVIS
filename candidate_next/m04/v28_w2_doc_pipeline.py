"""Wave 2 doc_pipeline table schema type validator (DEV candidate).

One envelope holds one admitted type registry plus one declared table schema.
The validator parses every column type against a strict canonical grammar,
checks admission, arity and bounds against the registry, verifies the pinned
registry digest and the project scope, and checks the declared catalog
snapshot evidence before a column may be passed on as validated.

Verdicts are deterministic dictionaries, never prose:
  GRANT   every check passes and fresh snapshot evidence confirms the exact
          canonical type for every column,
  UNKNOWN that snapshot evidence is absent or stale (the validator never
          queries a catalog, so absence of evidence is never a grant),
  REFUSE  anything else: malformed input, unknown or non-canonical type text,
          bad arity or bounds, type drift, duplicate column, stale or
          mismatched SHA pin, project scope mismatch, missing field, hostile
          registry entries, or any unforeseen internal defect.

Fail closed everywhere: a structural defect refuses the whole envelope, a
per-column defect refuses that column and drags the envelope verdict to
REFUSE.

No model generation, no network call, no filesystem effect: every input is a
declared in-memory object, the clock is an explicit ``now_epoch`` field, and
nothing is read or written. On purpose this is only the wave 2 schema type
guard: data profiling and row-level checks stay the caller's responsibility
(see LIMITS).

Scope: isolated DEV candidate component (candidate_next/m04), wave 2
doc_pipeline, refs PRODUCT:F10/F11/F12, consumer R07/M02, independent check
M06. No production, no native qualification, no external effect. Exit codes:
0 GRANT, 3 UNKNOWN, 2 REFUSE or undecodable input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys

REQUEST = "JARVIS-M04-V28-W2-DOCPIPELINE-REQUEST/1"
REGISTRY = "JARVIS-M04-V28-W2-DOCPIPELINE-REGISTRY/1"
OUTPUT = "JARVIS-M04-V28-W2-DOCPIPELINE-DECISION/1"
GRANT = "GRANT"
UNKNOWN = "UNKNOWN"
REFUSE = "REFUSE"
RANK = {GRANT: 0, UNKNOWN: 1, REFUSE: 2}

KNOWN_TYPES = {"char", "varchar", "text", "smallint", "integer", "bigint",
               "decimal", "numeric", "boolean", "date", "timestamp", "json"}
SCALED_TYPES = {"decimal", "numeric"}
MAX_COLUMNS = 64
MAX_REGISTRY_TYPES = 32
MAX_PROJECTS = 8
MAX_TYPE_LEN = 96
MAX_ENVELOPE = 262144
MAX_AGE = 604800
HEX64 = re.compile(r"[0-9a-f]{64}")
NAME_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
IDENT = re.compile(r"[a-z_][a-z0-9_]{0,62}")
TYPE_FULL = re.compile(r"([a-z][a-z0-9_]{0,31})(?:\((\d+(?:,\d+)?)\))?")
CANON_INT = re.compile(r"(?:0|[1-9][0-9]*)")

LIMITS = [
    "NO_NETWORK: no catalog is queried, nothing is fetched or invoked; every input is a declared in-memory object and now_epoch is supplied by the caller.",
    "EVIDENCE_IS_DECLARED: a column without fresh snapshot-backed type evidence yields UNKNOWN, never GRANT.",
    "FAIL_CLOSED: malformed input, a stale or mismatched SHA pin, a project scope mismatch or a missing field refuses the whole envelope.",
    "CANONICAL_ONLY: non-canonical type text (case, spacing, leading zeros, empty or trailing-comma params) is refused, never silently repaired.",
    "NO_SIDE_EFFECT: the validator reads nothing and writes nothing; outputs are deterministic dictionaries and canonical JSON.",
]


class Refusal(Exception):
    """Fail closed with a stable reason code; no verdict is silently weakened."""


def need(truth, code="VALIDATOR_INPUT"):
    if not truth:
        raise Refusal(code)
    return True


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def digest_str(value):
    return digest(value.encode("utf-8"))


def digest_value(value):
    return digest_str(canonical(value))


def safe_digest(value):
    try:
        return digest_value(value)
    except (TypeError, ValueError, RecursionError):
        return UNKNOWN


def manifest_digest(registry):
    """Digest of the registry payload, excluding the self-referencing manifest."""
    payload = {key: value for key, value in registry.items() if key != "manifest_sha256"}
    return digest_value(payload)


def integer(value, low, high, code):
    need(type(value) is int and type(value) is not bool and low <= value <= high, code)
    return value


def hex_id(value, code):
    need(type(value) is str and HEX64.fullmatch(value) is not None, code)
    return value


def distinct(values, code):
    need(len(set(values)) == len(values), code)
    return values


# ---------------------------------------------------------------------------
# Canonical type grammar (stdlib re only, no catalog lookup)
# ---------------------------------------------------------------------------


def parse_type(raw):
    """Strict canonical parse of a type declaration, or Refusal.

    Accepted forms are ``name`` and ``name(int)`` / ``name(int,int)`` with
    lower-case ASCII letters, digits and underscores, no spacing, no leading
    zeros and no trailing comma. Nothing is silently repaired.
    """
    need(type(raw) is str, "TYPE_NOT_TEXT")
    need(raw != "", "TYPE_EMPTY")
    need(len(raw) <= MAX_TYPE_LEN, "TYPE_TOO_LONG")
    need(raw == raw.strip(), "TYPE_UNTRIMMED")
    need(not any(ord(char) < 32 or ord(char) == 127 for char in raw), "TYPE_CONTROL_CHARACTER")
    match = TYPE_FULL.fullmatch(raw)
    need(match is not None, "TYPE_MALFORMED")
    name = match.group(1)
    params = []
    if match.group(2) is not None:
        for token in match.group(2).split(","):
            need(CANON_INT.fullmatch(token) is not None, "TYPE_PARAM_NON_CANONICAL")
            params.append(int(token))
    canonical_type = name if not params else "%s(%s)" % (name, ",".join(str(p) for p in params))
    return {
        "name": name,
        "params": params,
        "canonical_type": canonical_type,
        "type_sha256": digest_str(canonical_type),
    }


def check_bounds(name, params, max_len):
    """Registry-independent parameter bounds: 1..max_len length, 1..max_len
    precision with 0..precision scale for a scaled type."""
    if not params:
        return
    need(len(params) <= 2, "TYPE_PARAM_ARITY")
    if len(params) == 1:
        need(1 <= params[0] <= max_len, "TYPE_PARAM_OUT_OF_RANGE")
    else:
        need(1 <= params[0] <= max_len, "TYPE_PARAM_OUT_OF_RANGE")
        need(0 <= params[1] <= params[0], "TYPE_SCALE_GT_PRECISION")


# ---------------------------------------------------------------------------
# Registry and request parsing (strict shape, fail closed)
# ---------------------------------------------------------------------------


def parse_registry(registry):
    need(type(registry) is dict, "REGISTRY_SHAPE_INVALID")
    required = {"schema", "projects", "revision", "issued_at_epoch", "max_age_seconds",
                "allowed_types", "arity", "max_len", "manifest_sha256"}
    need(set(registry).issuperset(required), "REGISTRY_FIELDS_MISSING")
    need(set(registry) == required, "REGISTRY_FIELDS_UNEXPECTED")
    need(registry["schema"] == REGISTRY, "REGISTRY_SHAPE_INVALID")
    projects = registry["projects"]
    need(type(projects) is list and 1 <= len(projects) <= MAX_PROJECTS, "REGISTRY_SHAPE_INVALID")
    for project in projects:
        need(type(project) is str and NAME_ID.fullmatch(project) is not None,
             "REGISTRY_SHAPE_INVALID")
    distinct(projects, "REGISTRY_SHAPE_INVALID")
    integer(registry["revision"], 1, 10 ** 9, "REGISTRY_SHAPE_INVALID")
    integer(registry["issued_at_epoch"], 0, 10 ** 12, "REGISTRY_SHAPE_INVALID")
    integer(registry["max_age_seconds"], 1, MAX_AGE, "REGISTRY_SHAPE_INVALID")
    allowed = registry["allowed_types"]
    need(type(allowed) is list and 1 <= len(allowed) <= MAX_REGISTRY_TYPES,
         "REGISTRY_ALLOWLIST_EMPTY")
    # Elements are checked for type before any set membership or hashing:
    # an unhashable list/dict entry must refuse, never raise TypeError.
    need(all(type(name) is str for name in allowed), "REGISTRY_SHAPE_INVALID")
    need(all(name in KNOWN_TYPES for name in allowed), "REGISTRY_SHAPE_INVALID")
    distinct(allowed, "REGISTRY_SHAPE_INVALID")
    arity = registry["arity"]
    need(type(arity) is dict and set(arity) == set(allowed), "REGISTRY_ARITY_MISMATCH")
    for name in allowed:
        value = arity[name]
        need(type(value) is int and type(value) is not bool and value in (0, 1, 2),
             "REGISTRY_ARITY_MISMATCH")
        if name in SCALED_TYPES:
            need(value == 2, "REGISTRY_ARITY_MISMATCH")
    integer(registry["max_len"], 1, 65536, "REGISTRY_SHAPE_INVALID")
    hex_id(registry["manifest_sha256"], "REGISTRY_SHAPE_INVALID")
    need(manifest_digest(registry) == registry["manifest_sha256"], "REGISTRY_DIGEST_MISMATCH")
    return registry


def parse_evidence(evidence):
    """Return (state, observed|None, snapshot_sha256) with state OK/ABSENT/STALE."""
    if evidence is None:
        return ("ABSENT", None, UNKNOWN)
    need(type(evidence) is dict, "EVIDENCE_FIELDS_MISSING")
    required = {"snapshot_sha256", "observed_at_epoch", "observed_type"}
    need(set(evidence).issuperset(required), "EVIDENCE_FIELDS_MISSING")
    need(set(evidence) == required, "EVIDENCE_FIELDS_UNEXPECTED")
    snapshot = hex_id(evidence["snapshot_sha256"], "SNAPSHOT_EVIDENCE_INVALID")
    integer(evidence["observed_at_epoch"], 0, 10 ** 12, "SNAPSHOT_EVIDENCE_INVALID")
    observed = parse_type(evidence["observed_type"])
    return ("OK", observed, snapshot)


def evidence_fresh(state, evidence, registry, now):
    """An old or future-dated snapshot evidence is not usable evidence."""
    if state != "OK":
        return state
    age = now - evidence["observed_at_epoch"]
    if age < 0:
        return "STALE"
    return "OK" if age <= registry["max_age_seconds"] else "STALE"


def parse_request(request):
    need(type(request) is dict, "REQUEST_SHAPE_INVALID")
    required = {"schema", "project", "table", "pin", "now_epoch"}
    need(set(request).issuperset(required), "REQUEST_FIELDS_MISSING")
    need(set(request) == required, "REQUEST_FIELDS_UNEXPECTED")
    need(request["schema"] == REQUEST, "REQUEST_SHAPE_INVALID")
    need(type(request["project"]) is str
         and NAME_ID.fullmatch(request["project"]) is not None, "REQUEST_SHAPE_INVALID")
    integer(request["now_epoch"], 0, 10 ** 12, "REQUEST_SHAPE_INVALID")
    pin = request["pin"]
    need(type(pin) is dict, "PIN_FIELDS_MISSING")
    need(set(pin) == {"sha256", "revision", "observed_at_epoch"}, "PIN_FIELDS_INVALID")
    hex_id(pin["sha256"], "REQUEST_SHAPE_INVALID")
    integer(pin["revision"], 1, 10 ** 9, "REQUEST_SHAPE_INVALID")
    integer(pin["observed_at_epoch"], 0, 10 ** 12, "REQUEST_SHAPE_INVALID")
    table = request["table"]
    need(type(table) is dict, "TABLE_SHAPE_INVALID")
    need(set(table) == {"name", "columns"}, "TABLE_FIELDS_INVALID")
    need(type(table["name"]) is str and IDENT.fullmatch(table["name"]) is not None,
         "TABLE_NAME_INVALID")
    columns = table["columns"]
    need(type(columns) is list, "TABLE_COLUMNS_INVALID")
    need(len(columns) >= 1, "TABLE_COLUMNS_EMPTY")
    need(len(columns) <= MAX_COLUMNS, "TABLE_TOO_MANY_COLUMNS")
    seen = set()
    for column in columns:
        need(type(column) is dict, "COLUMN_SHAPE_INVALID")
        need(set(column).issuperset({"name", "type", "source_evidence"}),
             "COLUMN_FIELDS_MISSING")
        need(set(column) == {"name", "type", "source_evidence"}, "COLUMN_FIELDS_UNEXPECTED")
        need(type(column["name"]) is str, "COLUMN_SHAPE_INVALID")
        need(column["name"] not in seen, "COLUMN_NAME_DUPLICATE")
        seen.add(column["name"])
        need(type(column["type"]) is str, "TYPE_NOT_TEXT")
    return request


def parse_envelope(envelope):
    """Strict envelope parse used by callers that want an exception, not a verdict."""
    need(type(envelope) is dict and set(envelope) == {"request", "registry"},
         "INPUT_MALFORMED")
    return parse_request(envelope["request"]), parse_registry(envelope["registry"])


# ---------------------------------------------------------------------------
# Per-column verdict
# ---------------------------------------------------------------------------


def decide_column(column, registry, now):
    """Per-column verdict: REFUSE on any defect, UNKNOWN without usable evidence."""
    name = column["name"]
    try:
        need(type(name) is str, "COLUMN_SHAPE_INVALID")
        need(IDENT.fullmatch(name) is not None, "COLUMN_NAME_INVALID")
        declared = parse_type(column["type"])
        reasons = []
        if declared["name"] not in registry["allowed_types"]:
            reasons.append("TYPE_NOT_ADMITTED")
        elif len(declared["params"]) != registry["arity"][declared["name"]]:
            reasons.append("TYPE_PARAM_ARITY")
        else:
            check_bounds(declared["name"], declared["params"], registry["max_len"])
        state, observed, snapshot = parse_evidence(column["source_evidence"])
        state = evidence_fresh(state, column["source_evidence"], registry, now)
    except Refusal as refusal:
        return {
            "name": name if type(name) is str else UNKNOWN,
            "declared": None, "decision": REFUSE,
            "reasons": sorted(set([str(refusal)])),
            "evidence": {"state": UNKNOWN, "observed_type": UNKNOWN,
                         "snapshot_sha256": UNKNOWN},
        }
    evidence_view = {"state": state,
                     "observed_type": observed["canonical_type"] if observed else UNKNOWN,
                     "snapshot_sha256": snapshot}
    if reasons:
        decision = REFUSE
    elif state == "ABSENT":
        decision = UNKNOWN
        reasons = ["SNAPSHOT_EVIDENCE_ABSENT"]
    elif state == "STALE":
        decision = UNKNOWN
        reasons = ["SNAPSHOT_EVIDENCE_STALE"]
    elif observed["canonical_type"] != declared["canonical_type"]:
        decision = REFUSE
        reasons = ["TYPE_DRIFT"]
    else:
        decision = GRANT
    return {
        "name": name,
        "declared": {"canonical_type": declared["canonical_type"],
                     "type_sha256": declared["type_sha256"]},
        "decision": decision,
        "reasons": sorted(set(reasons)),
        "evidence": evidence_view,
    }


def worst(*decisions):
    verdict = GRANT
    for decision in decisions:
        if RANK[decision] > RANK[verdict]:
            verdict = decision
    return verdict


def unknown_provenance():
    return {"envelope_sha256": UNKNOWN, "request_sha256": UNKNOWN,
            "registry_sha256": UNKNOWN, "registry_manifest_sha256": UNKNOWN,
            "registry_revision": UNKNOWN,
            "pin": {"sha256": UNKNOWN, "revision": UNKNOWN,
                    "observed_at_epoch": UNKNOWN}}


def refused_doc(code, provenance=None, project=UNKNOWN, table=UNKNOWN):
    return {
        "schema": OUTPUT, "decision": REFUSE, "project": project, "table": table,
        "reasons": [code], "columns": [],
        "provenance": provenance if provenance is not None else unknown_provenance(),
        "limits": list(LIMITS),
    }


def assess(envelope):
    """Deterministic decision document for one envelope; never raises.

    The trailing ``except Exception`` is the fail-closed safety net: a
    host-built object that breaks something unforeseen yields an explicit
    REFUSE (VALIDATOR_INTERNAL), never an uncaught traceback.
    """
    provenance = unknown_provenance()
    project = UNKNOWN
    table = UNKNOWN
    try:
        need(type(envelope) is dict, "INPUT_MALFORMED")
        provenance["envelope_sha256"] = safe_digest(envelope)
        need(set(envelope) == {"request", "registry"}, "INPUT_MALFORMED")
        request, registry = envelope["request"], envelope["registry"]
        if type(request) is dict:
            provenance["request_sha256"] = safe_digest(request)
            project = request.get("project") if type(request.get("project")) is str \
                else UNKNOWN
            declared_table = request.get("table")
            if type(declared_table) is dict and type(declared_table.get("name")) is str:
                table = declared_table["name"]
        if type(registry) is dict:
            provenance["registry_sha256"] = safe_digest(registry)
        request = parse_request(request)
        registry = parse_registry(registry)
        project = request["project"]
        table = request["table"]["name"]
        provenance["registry_manifest_sha256"] = registry["manifest_sha256"]
        provenance["registry_revision"] = registry["revision"]
        provenance["pin"] = {"sha256": request["pin"]["sha256"],
                             "revision": request["pin"]["revision"],
                             "observed_at_epoch": request["pin"]["observed_at_epoch"]}
        envelope_reasons = []
        if project not in registry["projects"]:
            envelope_reasons.append("PROJECT_SCOPE_MISMATCH")
        pin = request["pin"]
        now = request["now_epoch"]
        if pin["revision"] != registry["revision"]:
            envelope_reasons.append("PIN_REVISION_MISMATCH")
        if pin["sha256"] != registry["manifest_sha256"]:
            envelope_reasons.append("PIN_DIGEST_MISMATCH")
        if pin["observed_at_epoch"] > now:
            envelope_reasons.append("PIN_FROM_FUTURE")
        elif now - pin["observed_at_epoch"] > registry["max_age_seconds"]:
            envelope_reasons.append("STALE_SHA_PIN")
        columns = request["table"]["columns"]
        if envelope_reasons:
            rows = [{"name": column["name"], "declared": None, "decision": REFUSE,
                     "reasons": sorted(set(envelope_reasons)),
                     "evidence": {"state": UNKNOWN, "observed_type": UNKNOWN,
                                  "snapshot_sha256": UNKNOWN}}
                    for column in columns]
            return {"schema": OUTPUT, "decision": REFUSE, "project": project,
                    "table": table, "reasons": sorted(set(envelope_reasons)),
                    "columns": rows, "provenance": provenance,
                    "limits": list(LIMITS)}
        rows = [decide_column(column, registry, now) for column in columns]
        decision = worst(*[row["decision"] for row in rows])
        reasons = sorted({reason for row in rows for reason in row["reasons"]})
        return {"schema": OUTPUT, "decision": decision, "project": project,
                "table": table, "reasons": reasons, "columns": rows,
                "provenance": provenance, "limits": list(LIMITS)}
    except Refusal as refusal:
        return refused_doc(str(refusal), provenance, project, table)
    except Exception:
        return refused_doc("VALIDATOR_INTERNAL", provenance, project, table)


def main(argv=None, *, source=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    raw = b""
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        need(type(raw) is bytes and 0 < len(raw) <= MAX_ENVELOPE, "INPUT_TOO_LARGE")
        envelope = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, TypeError, RecursionError, OSError, Refusal) as exc:
        code = str(exc) if isinstance(exc, Refusal) else "INPUT_UNDECODABLE"
        provenance = unknown_provenance()
        provenance["envelope_sha256"] = digest(raw) if isinstance(raw, bytes) and raw \
            else UNKNOWN
        document = refused_doc(code, provenance)
        print(canonical(document))
        return 2
    document = assess(envelope)
    print(canonical(document))
    return 0 if document["decision"] == GRANT else (
        3 if document["decision"] == UNKNOWN else 2)


if __name__ == "__main__":
    raise SystemExit(main())
