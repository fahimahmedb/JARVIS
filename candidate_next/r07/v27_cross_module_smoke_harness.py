"""V27 R07 cross-module smoke harness for the M01..M04 candidate components.

Pure-stdlib, read-only, deterministic compatibility probe. It discovers the
public callable contracts of the referenced ``candidate_next`` modules, calls
each one through deterministic synthetic fixtures, validates the returned
schemas, feeds one module's real output into the next module's real input
(cross-module boundary probes), and emits a structured JSON compatibility
matrix reporting PASS / ABSENT_OPTIONAL / INCOMPATIBLE per module and edge.

Hard boundaries:

* No repo file is mutated. Candidate modules are loaded through
  ``importlib`` with bytecode caching disabled and without leaving entries in
  :data:`sys.modules`.
* No network, no model call, no production state, no secrets. All inputs are
  fixed synthetic fixtures defined in this file.
* Errors are never masked: a missing file, a missing/renamed callable, a
  drifted signature, an unhandled exception, or an unexpected return schema
  each produce an explicit issue code with detail; an optional module being
  absent is reported as ABSENT_OPTIONAL and can never yield a qualified or
  fully-PASS matrix.

This is a DEV candidate smoke harness only. It does not qualify any product
capability; ``product_qualified`` is structurally False.

Criterion: V27-R07-CROSS-MODULE-SMOKE-HARNESS. Refs: PRODUCT:F02, PRODUCT:F03,
PRODUCT:F30. Consumers: R07 (matrix), director receipts (stdout JSON).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import itertools
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

CRITERION_ID = "V27-R07-CROSS-MODULE-SMOKE-HARNESS"
MATRIX_SCHEMA = "jarvis.r07.v27-cross-module-smoke/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F03", "PRODUCT:F30")
SCOPE_NOTE = (
    "DEV synthetic cross-module smoke only: not product qualification, "
    "not native/production admission."
)

STATUS_PASS = "PASS"
STATUS_ABSENT_OPTIONAL = "ABSENT_OPTIONAL"
STATUS_INCOMPATIBLE = "INCOMPATIBLE"
ENTRY_STATUSES = (STATUS_PASS, STATUS_ABSENT_OPTIONAL, STATUS_INCOMPATIBLE)

OVERALL_PASS = "PASS"
OVERALL_PARTIAL_ABSENT = "PARTIAL_ABSENT_OPTIONAL"
OVERALL_INCOMPATIBLE = "INCOMPATIBLE"

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]

# --- fixed synthetic fixture constants (no clock, no I/O) --------------------

FIXTURE_SOURCE_VERSION = "27.0.0-smoke"
FIXTURE_PROJECT = "v27-smoke"
FIXTURE_REFERENCE_TIME = "2026-12-15T00:00:00Z"
FIXTURE_VALID_AT = "2027-01-01T00:00:00Z"
FIXTURE_OBSERVED_AT = "2026-12-01T00:00:00Z"
FIXTURE_TIMESTAMP = 1767139200  # one day before memory_recall_scope.DEFAULT_NOW
DEFAULT_INTENT_SCHEMA_VERSION = "jarvis.structured-intent.v1"
BRIEF_TOPIC = "inventory_state"
BRIEF_MISSION = "v27-smoke"

POSITIONAL = "POSITIONAL_OR_KEYWORD"
KEYWORD_ONLY = "KEYWORD_ONLY"


def _fixture_digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


MANIFEST_FIXTURE: Dict[str, Any] = {
    "source_version": FIXTURE_SOURCE_VERSION,
    "files": [
        {"path": "ext/alpha.bin", "sha256": _fixture_digest("artifact-alpha"),
         "size": len("artifact-alpha"), "containment": "external-ref"},
        {"path": "pkg/beta.bin", "sha256": _fixture_digest("artifact-beta"),
         "size": len("artifact-beta"), "containment": "package-contained"},
        {"path": "ext/gamma.bin", "sha256": _fixture_digest("artifact-gamma"),
         "size": len("artifact-gamma"), "containment": "external-ref"},
    ],
}

FRESHNESS_FIXTURE_REFS: Tuple[Tuple[str, str], ...] = (
    ("docs/alpha", "v1"),
    ("docs/beta", "v1"),
)

RECALL_FIXTURE_MEMORIES: List[Dict[str, Any]] = [
    {
        "memory_id": "mem-alpha-1",
        "project": FIXTURE_PROJECT,
        "source_id": "m3_source_alpha",
        "source_version": "0" * 40,
        "source_digest": "a" * 64,
        "permission": "granted",
        "status": "current",
        "timestamp": FIXTURE_TIMESTAMP,
        "text": "cross module smoke alpha record",
        "archived": False,
    },
    {
        "memory_id": "mem-beta-1",
        "project": FIXTURE_PROJECT,
        "source_id": "m3_source_beta",
        "source_version": "1" * 40,
        "source_digest": "b" * 64,
        "permission": "granted",
        "status": "current",
        "timestamp": FIXTURE_TIMESTAMP,
        "text": "cross module smoke beta record",
        "archived": False,
    },
]

RECALL_FIXTURE_QUERY: Dict[str, Any] = {
    "terms": ["alpha", "beta"],
    "project": FIXTURE_PROJECT,
}

_INTENT_ROW = {
    "intent_id": "i-alpha",
    "intent": "read",
    "source": "src-docs",
    "revision": "r1",
    "right": "right-alpha",
    "evidence_needs": ["quote"],
    "actual_effect": "none",
}

def _intent_fixtures(schema_version: str) -> Tuple[dict, dict]:
    proposal = {
        "schema_version": schema_version,
        "intents": [dict(_INTENT_ROW)],
        "receipt": {"kind": "synthetic"},
    }
    envelope = {
        "schema_version": schema_version,
        "allowed_intents": [
            {name: _INTENT_ROW[name]
             for name in ("intent_id", "intent", "source", "revision", "right")}
        ],
        "minimal_evidence_needs": {"i-alpha": ["quote"]},
        "sources": {"src-docs": ["r1"]},
        "current_rights": {
            "right-alpha": {
                "intent": "read", "source": "src-docs",
                "revision": "r1", "status": "active",
            }
        },
    }
    return proposal, envelope


_SOURCE_NAME_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def _brief_fixture(rows: List[Tuple[str, str]]) -> Tuple[dict, list]:
    """A grounded-brief request + evidence list over (source, receipt) rows."""
    request = {
        "schema": "JARVIS-M04-GROUNDED-MULTITOOL-BRIEF/1",
        "mission": BRIEF_MISSION,
        "topics": [{
            "topic": BRIEF_TOPIC,
            "question": "Are the synthetic artifacts pinned by source hash and version?",
            "decision_critical": True,
        }],
        "threshold": {"min_explicit_sources_per_topic": 1, "all_topics_required": True},
    }
    evidence = []
    for name, receipt in rows:
        evidence.append({
            "source": name,
            "tool": "F03",
            "receipt_sha256": receipt,
            "status": "ADMITTED",
            "claims": [{
                "topic": BRIEF_TOPIC,
                "statement": "The synthetic artifact set is pinned by source, hash and version.",
                "basis": "EXPLICIT",
                "value": "artifact-set",
                "status": "ADMITTED",
                "citation": {
                    "path": "docs/inventory.md",
                    "line": 1,
                    "quote": "pinned synthetic artifact",
                },
            }],
        })
    return request, evidence


# --- module loading (read-only, no bytecode, no sys.modules residue) --------

_LOAD_SEQ = itertools.count()


def load_module(path: Path):
    """Load one candidate module from ``path`` with zero filesystem residue.

    Bytecode caching is disabled during execution and any temporary
    ``sys.modules`` entry is removed before returning, so repeated loads and
    scratch copies never interfere with each other or the interpreter cache.
    """
    name = f"v27smoke__{path.stem}__{next(_LOAD_SEQ)}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    previous_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous_dont_write
        sys.modules.pop(name, None)
    return module


# --- spec structures ---------------------------------------------------------

class CallableSpec:
    """One required public callable and its expected parameter shape."""

    def __init__(self, name: str, params: Tuple[Tuple[str, str], ...]):
        self.name = name
        self.params = params


class ModuleSpec:
    def __init__(self, key: str, relative_path: str, required: bool,
                 callables: Tuple[CallableSpec, ...], probe: str):
        self.key = key
        self.relative_path = relative_path
        self.required = required
        self.callables = callables
        self.probe = probe


class EdgeSpec:
    def __init__(self, name: str, source_key: str, target_key: str,
                 probe: Callable[[Dict[str, Any], Dict[str, Any]],
                                Tuple[List[str], Dict[str, Any]]]):
        self.name = name
        self.source_key = source_key
        self.target_key = target_key
        self.probe = probe


KEY_M01_INVENTORY = "m01.release_inventory"
KEY_M02_FRESHNESS = "m02.source_freshness"
KEY_M02_INTENT = "m02.structured_intent_schema"
KEY_M03_RECALL = "m03.memory_recall_scope"
KEY_M04_BRIEF = "m04.grounded_multitool_brief"

MODULE_SPECS: Tuple[ModuleSpec, ...] = tuple(sorted((
    ModuleSpec(
        KEY_M01_INVENTORY, "candidate_next/m01/release_inventory.py", True,
        (
            CallableSpec("canonical", (("value", POSITIONAL),)),
            CallableSpec("digest", (("data", POSITIONAL),)),
            CallableSpec("normalize_path", (("raw", POSITIONAL),)),
            CallableSpec("build_inventory", (("manifest", POSITIONAL),)),
            CallableSpec("inventory_payload", (("inventory", POSITIONAL),)),
            CallableSpec("inventory_hash", (("inventory", POSITIONAL),)),
            CallableSpec("build_handoff", (
                ("inventory", POSITIONAL), ("role", KEYWORD_ONLY),
                ("consumers", KEYWORD_ONLY))),
        ),
        "probe_m01_release_inventory",
    ),
    ModuleSpec(
        KEY_M02_FRESHNESS, "candidate_next/m02/source_freshness.py", True,
        (
            CallableSpec("judge_source_freshness", (
                ("sources", POSITIONAL), ("current_versions", KEYWORD_ONLY),
                ("current_acl", KEYWORD_ONLY), ("reference_time", KEYWORD_ONLY))),
            CallableSpec("select_current_evidence", (
                ("sources", POSITIONAL), ("current_versions", KEYWORD_ONLY),
                ("current_acl", KEYWORD_ONLY), ("reference_time", KEYWORD_ONLY))),
            CallableSpec("SourceRef", (
                ("identity", POSITIONAL), ("version", POSITIONAL),
                ("valid_at", POSITIONAL), ("observed_at", POSITIONAL))),
        ),
        "probe_m02_source_freshness",
    ),
    ModuleSpec(
        KEY_M02_INTENT, "candidate_next/m02/structured_intent_schema.py", True,
        (
            CallableSpec("validate_structured_intent", (
                ("proposal", POSITIONAL), ("envelope", POSITIONAL))),
            CallableSpec("validate_intent_proposal", (
                ("proposal", POSITIONAL), ("envelope", POSITIONAL))),
        ),
        "probe_m02_structured_intent_schema",
    ),
    ModuleSpec(
        KEY_M03_RECALL, "candidate_next/m03/preflight1/memory_recall_scope.py",
        False,
        (
            CallableSpec("normalize_terms", (("text", POSITIONAL),)),
            CallableSpec("parse_query", (("query", POSITIONAL),)),
            CallableSpec("query_identity", (("query", POSITIONAL),)),
            CallableSpec("recall", (
                ("memories", POSITIONAL), ("query", POSITIONAL))),
        ),
        "probe_m03_memory_recall_scope",
    ),
    ModuleSpec(
        KEY_M04_BRIEF, "candidate_next/m04/grounded_multitool_brief.py", False,
        (
            CallableSpec("canonical", (("value", POSITIONAL),)),
            CallableSpec("digest", (("raw", POSITIONAL),)),
            CallableSpec("parse_request", (("request", POSITIONAL),)),
            CallableSpec("parse_evidence", (("evidence", POSITIONAL),)),
            CallableSpec("compile_brief", (
                ("request", POSITIONAL), ("evidence", POSITIONAL))),
        ),
        "probe_m04_grounded_multitool_brief",
    ),
), key=lambda spec: spec.key))

_MODULES_BY_KEY = {spec.key: spec for spec in MODULE_SPECS}

EDGE_SPECS: Tuple[EdgeSpec, ...] = tuple(sorted((
    EdgeSpec(f"{KEY_M01_INVENTORY}->{KEY_M02_FRESHNESS}",
             KEY_M01_INVENTORY, KEY_M02_FRESHNESS,
             "edge_m01_inventory_to_m02_freshness"),
    EdgeSpec(f"{KEY_M01_INVENTORY}->{KEY_M04_BRIEF}",
             KEY_M01_INVENTORY, KEY_M04_BRIEF,
             "edge_m01_inventory_to_m04_brief"),
    EdgeSpec(f"{KEY_M03_RECALL}->{KEY_M02_FRESHNESS}",
             KEY_M03_RECALL, KEY_M02_FRESHNESS,
             "edge_m03_recall_to_m02_freshness"),
), key=lambda edge: edge.name))


# --- small validation helpers ------------------------------------------------

def _issue(issues: List[str], code: str, detail: str) -> None:
    issues.append(f"{code}: {detail}")


def _missing_keys(value: Any, expected, where: str, issues: List[str]) -> None:
    if not isinstance(value, Mapping):
        _issue(issues, "RETURN_SCHEMA",
               f"{where} must be a mapping, got {type(value).__name__}")
        return
    for name in sorted(set(expected) - set(value)):
        _issue(issues, "RETURN_SCHEMA", f"{where} is missing required field {name!r}")


def _attr(obj: Any, name: str, where: str, issues: List[str]) -> Any:
    if not hasattr(obj, name):
        _issue(issues, "RETURN_SCHEMA",
               f"{where} is missing required attribute {name!r}")
        return None
    return getattr(obj, name)


def _expect(issues: List[str], condition: bool, where: str, detail: str) -> None:
    if not condition:
        _issue(issues, "RETURN_SCHEMA", f"{where}: {detail}")


def _signature_issues(fn: Any, params, where: str) -> List[str]:
    issues: List[str] = []
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        _issue(issues, "SIGNATURE_MISMATCH", f"{where} signature is not introspectable")
        return issues
    for name, kind in params:
        param = sig.parameters.get(name)
        if param is None:
            _issue(issues, "SIGNATURE_MISMATCH",
                   f"{where} is missing expected parameter {name!r}")
        elif str(param.kind) != kind:
            _issue(issues, "SIGNATURE_MISMATCH",
                   f"{where}.{name} has kind {param.kind}, expected {kind}")
    return issues


# --- per-module nominal probes ------------------------------------------------
# Each probe returns (issues, metrics, artifacts). Exceptions propagate to the
# runner, which records them as PROBE_ERROR with the exception identity.

def probe_m01_release_inventory(mod, artifacts_by_key):
    issues: List[str] = []
    inventory = mod.build_inventory(MANIFEST_FIXTURE)
    _missing_keys(inventory, {"schema", "source_version", "files",
                              "package_contained", "external_refs", "counts",
                              "total_bytes", "inventory_sha256"},
                  "m01.build_inventory()", issues)
    files = list(inventory.get("files", []))
    _expect(issues, len(files) == 3, "m01.build_inventory()",
            f"expected 3 fixture files, got {len(files)}")
    paths = [row.get("path") for row in files]
    _expect(issues, paths == sorted(paths), "m01.build_inventory()",
            "files are not stably ordered by path")
    for row in files:
        _missing_keys(row, {"path", "sha256", "size", "source_version",
                            "containment"}, "m01.build_inventory().files[]", issues)
        _expect(issues, re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256"))) is not None,
                "m01.build_inventory().files[]", "sha256 is not lowercase 64-hex")
        _expect(issues, row.get("source_version") == FIXTURE_SOURCE_VERSION,
                "m01.build_inventory().files[]",
                "source_version is not bound to the declared manifest version")
    counts = inventory.get("counts", {})
    _expect(issues, counts.get("total") == 3
            and counts.get("external_refs") == 2
            and counts.get("package_contained") == 1,
            "m01.build_inventory().counts", f"unexpected counts {counts!r}")
    _expect(issues, inventory.get("total_bytes")
            == sum(int(row.get("size", 0)) for row in files),
            "m01.build_inventory()", "total_bytes does not match the file sizes")
    _expect(issues, inventory.get("inventory_sha256") == mod.inventory_hash(inventory),
            "m01.build_inventory()", "inventory_sha256 does not match inventory_hash()")

    handoff = mod.build_handoff(inventory)
    _missing_keys(handoff, {"schema", "task_id", "role", "consumers",
                            "consumer_ack", "inventory_sha256", "go",
                            "product_qualified", "scope_state"},
                  "m01.build_handoff()", issues)
    _expect(issues, handoff.get("consumer_ack") == "PENDING",
            "m01.build_handoff()", "consumer_ack must stay PENDING")
    _expect(issues, handoff.get("go") is False
            and handoff.get("product_qualified") is False,
            "m01.build_handoff()", "handoff must not claim GO or qualification")
    _expect(issues, "R07" in list(handoff.get("consumers", [])),
            "m01.build_handoff()", "R07 must be an addressed consumer")
    _expect(issues, handoff.get("inventory_sha256") == inventory.get("inventory_sha256"),
            "m01.build_handoff()", "handoff is not bound to the inventory hash")
    metrics = {"fixture_files": 3, "external_refs": counts.get("external_refs"),
               "package_contained": counts.get("package_contained")}
    return issues, metrics, {"inventory": inventory}


def probe_m02_source_freshness(mod, artifacts_by_key):
    issues: List[str] = []
    refs = [mod.SourceRef(identity, version, FIXTURE_VALID_AT, FIXTURE_OBSERVED_AT)
            for identity, version in FRESHNESS_FIXTURE_REFS]
    versions = dict(FRESHNESS_FIXTURE_REFS)
    acl = {identity: True for identity in versions}
    judgment = mod.judge_source_freshness(
        refs, current_versions=versions, current_acl=acl,
        reference_time=FIXTURE_REFERENCE_TIME)
    reference_time = _attr(judgment, "reference_time",
                           "m02.judge_source_freshness()", issues)
    _expect(issues, reference_time == FIXTURE_REFERENCE_TIME,
            "m02.judge_source_freshness().reference_time",
            f"expected {FIXTURE_REFERENCE_TIME!r}, got {reference_time!r}")
    references = tuple(_attr(judgment, "references",
                             "m02.judge_source_freshness()", issues) or ())
    _expect(issues, len(references) == len(FRESHNESS_FIXTURE_REFS),
            "m02.judge_source_freshness()",
            f"expected {len(FRESHNESS_FIXTURE_REFS)} current refs, got {len(references)}")
    expected_status = getattr(mod, "CURRENT", "current")
    accepted = set()
    for ref in references:
        identity = _attr(ref, "identity", "m02 EvidenceRef", issues)
        accepted.add(identity)
        for name in ("version", "valid_at", "observed_at"):
            _attr(ref, name, "m02 EvidenceRef", issues)
        status = _attr(ref, "status", "m02 EvidenceRef", issues)
        _expect(issues, status == expected_status, "m02 EvidenceRef.status",
                f"expected {expected_status!r}, got {status!r}")
        _expect(issues, versions.get(identity) == getattr(ref, "version", None),
                "m02 EvidenceRef.version", "accepted version is not the registry version")
    _expect(issues, accepted == set(versions), "m02.judge_source_freshness()",
            f"accepted identities {sorted(x for x in accepted if x)} "
            f"do not match the fixture set")
    rejections = tuple(_attr(judgment, "rejections",
                             "m02.judge_source_freshness()", issues) or ())
    rejected = sum(int(getattr(row, "count", 0)) for row in rejections)
    _expect(issues, rejected == 0, "m02.judge_source_freshness()",
            f"the nominal fixture must reject nothing, rejected {rejected}")
    metrics = {"fixture_refs": len(refs), "accepted": len(references),
               "rejected": rejected}
    return issues, metrics, {}


def probe_m02_structured_intent_schema(mod, artifacts_by_key):
    issues: List[str] = []
    schema_version = getattr(mod, "SCHEMA_VERSION", DEFAULT_INTENT_SCHEMA_VERSION)
    _expect(issues, schema_version == DEFAULT_INTENT_SCHEMA_VERSION,
            "m02.SCHEMA_VERSION",
            f"expected {DEFAULT_INTENT_SCHEMA_VERSION!r}, got {schema_version!r}")
    proposal, envelope = _intent_fixtures(schema_version)
    result = mod.validate_structured_intent(proposal, envelope)
    conformance = _attr(result, "schema_conformance", "m02.validate result", issues)
    support = _attr(result, "semantic_support", "m02.validate result", issues)
    _expect(issues, conformance == "CONFORMANT", "schema_conformance",
            f"expected CONFORMANT, got {conformance!r}")
    _expect(issues, support == "SUPPORTED", "semantic_support",
            f"expected SUPPORTED, got {support!r}")
    _expect(issues, bool(_attr(result, "accepted", "m02.validate result", issues)),
            "accepted", "the conformant supported fixture must be accepted")
    _expect(issues, tuple(_attr(result, "errors", "m02.validate result", issues) or ()) == (),
            "errors", "the nominal fixture must produce no validation error")
    intent_count = _attr(result, "intent_count", "m02.validate result", issues)
    _expect(issues, intent_count == 1, "intent_count",
            f"expected 1, got {intent_count!r}")
    execution_status = _attr(result, "execution_status", "m02.validate result", issues)
    _expect(issues, execution_status == "NOT_EXECUTED", "execution_status",
            f"expected NOT_EXECUTED, got {execution_status!r}")
    _expect(issues, _attr(result, "execution_admitted", "m02.validate result", issues) is False,
            "execution_admitted", "must stay False")
    as_dict = getattr(result, "as_dict", None)
    if not callable(as_dict):
        _issue(issues, "RETURN_SCHEMA", "m02.validate result lacks a callable as_dict()")
    else:
        view = as_dict()
        _missing_keys(view, {"accepted", "schema_conformance", "semantic_support",
                             "conceptual_only", "execution_status",
                             "execution_admitted", "intent_count", "errors",
                             "original_receipt"}, "m02.as_dict()", issues)
        _expect(issues, view.get("original_receipt") == {"kind": "synthetic"},
                "m02.as_dict()", "the original receipt copy is not preserved")
    metrics = {"intent_count": intent_count, "execution_status": execution_status}
    return issues, metrics, {}


def probe_m03_memory_recall_scope(mod, artifacts_by_key):
    issues: List[str] = []
    result = mod.recall(RECALL_FIXTURE_MEMORIES, RECALL_FIXTURE_QUERY)
    _missing_keys(result, {"query_id", "view", "items", "excluded", "returned",
                           "unknown"}, "m03.recall()", issues)
    _expect(issues, result.get("view") == "current", "m03.recall().view",
            f"expected current view, got {result.get('view')!r}")
    items = list(result.get("items", []))
    _expect(issues, result.get("returned") == len(items), "m03.recall()",
            "returned does not match len(items)")
    _expect(issues, len(items) == len(RECALL_FIXTURE_MEMORIES), "m03.recall()",
            f"expected {len(RECALL_FIXTURE_MEMORIES)} items, got {len(items)}")
    _expect(issues, result.get("unknown") == 0, "m03.recall().unknown",
            "the well-formed fixture must yield no UNKNOWN metadata")
    known_reasons = tuple(getattr(mod, "REASONS", ()) or ())
    for item in items:
        _missing_keys(item, {"memory_id", "source_id", "source_version",
                             "source_digest", "timestamp", "current", "permission",
                             "reason", "relevance_score", "term_hits"},
                      "m03.recall().items[]", issues)
        if known_reasons:
            _expect(issues, item.get("reason") in known_reasons,
                    "m03.recall().items[].reason",
                    f"{item.get('reason')!r} is not a stable reason token")
    metrics = {"fixture_memories": len(RECALL_FIXTURE_MEMORIES), "returned": len(items),
               "excluded": len(list(result.get("excluded", []))),
               "unknown": result.get("unknown")}
    return issues, metrics, {"recall": result}


def _brief_issue_rows(mod, brief, rows, issues):
    output_schema = getattr(mod, "OUTPUT", None)
    if output_schema is None:
        _issue(issues, "RETURN_SCHEMA", "m04 module lacks the OUTPUT schema constant")
    _missing_keys(brief, {"schema", "mission", "sources", "claims", "coverage",
                          "gaps", "refusals", "sufficiency", "limits"},
                  "m04.compile_brief()", issues)
    _expect(issues, brief.get("schema") == output_schema, "m04.compile_brief().schema",
            f"expected {output_schema!r}, got {brief.get('schema')!r}")
    _expect(issues, brief.get("mission") == BRIEF_MISSION, "m04.compile_brief().mission",
            f"expected {BRIEF_MISSION!r}, got {brief.get('mission')!r}")
    claims = list(brief.get("claims", []))
    _expect(issues, len(claims) == len(rows), "m04.compile_brief().claims",
            f"expected {len(rows)} accepted claims, got {len(claims)}")
    for claim in claims:
        _missing_keys(claim, {"topic", "statement", "basis", "value", "citation"},
                      "m04.compile_brief().claims[]", issues)
        _missing_keys(claim.get("citation", {}),
                      {"source", "tool", "receipt_sha256", "path", "line", "quote_sha256"},
                      "m04.compile_brief().claims[].citation", issues)
    sufficiency = brief.get("sufficiency", {})
    _missing_keys(sufficiency, {"threshold", "critical_topics_covered", "met", "decision"},
                  "m04.compile_brief().sufficiency", issues)
    _expect(issues, sufficiency.get("decision") in
            ("BRIEF_USABLE", "QUESTIONS_REQUIRED_BEFORE_DECISION"),
            "m04.sufficiency.decision", f"unknown decision {sufficiency.get('decision')!r}")
    states = {row.get("topic"): row.get("state")
              for row in brief.get("coverage", []) if isinstance(row, Mapping)}
    _expect(issues, states.get(BRIEF_TOPIC) == "COVERED_EXPLICIT", "m04.coverage",
            f"topic {BRIEF_TOPIC!r} state is {states.get(BRIEF_TOPIC)!r}")
    _expect(issues, brief.get("gaps") == [] and brief.get("refusals") == [],
            "m04.compile_brief()", "the nominal fixture must emit no gap or refusal")


def probe_m04_grounded_multitool_brief(mod, artifacts_by_key):
    issues: List[str] = []
    rows = [("src-alpha", "c" * 64), ("src-beta", "d" * 64)]
    request, evidence = _brief_fixture(rows)
    brief = mod.compile_brief(request, evidence)
    _brief_issue_rows(mod, brief, rows, issues)
    receipts = {claim.get("citation", {}).get("receipt_sha256")
                for claim in brief.get("claims", []) if isinstance(claim, Mapping)}
    _expect(issues, receipts == {receipt for _, receipt in rows},
            "m04.compile_brief()", "claim receipts do not match the evidence receipts")
    metrics = {"fixture_sources": len(rows), "claims": len(list(brief.get("claims", [])))}
    return issues, metrics, {}


# --- cross-module edge probes -------------------------------------------------
# Each edge feeds one module's real fixture output into another module's real
# callable and validates the boundary schema/data compatibility.

def edge_m01_inventory_to_m02_freshness(modules, artifacts_by_key):
    issues: List[str] = []
    inventory = artifacts_by_key[KEY_M01_INVENTORY]["inventory"]
    external = list(inventory.get("external_refs", []))
    mod = modules[KEY_M02_FRESHNESS]
    refs = [mod.SourceRef(row["path"], row["source_version"],
                          FIXTURE_VALID_AT, FIXTURE_OBSERVED_AT) for row in external]
    versions = {row["path"]: row["source_version"] for row in external}
    acl = {identity: True for identity in versions}
    judgment = mod.judge_source_freshness(
        refs, current_versions=versions, current_acl=acl,
        reference_time=FIXTURE_REFERENCE_TIME)
    accepted = sorted(ref.identity for ref in judgment.references)
    _expect(issues, accepted == sorted(versions), "m01->m02 boundary",
            f"freshness accepted {accepted}, inventory external refs are "
            f"{sorted(versions)}")
    _expect(issues, all(ref.version == versions.get(ref.identity)
                        for ref in judgment.references),
            "m01->m02 boundary", "an accepted version drifted from the inventory pin")
    rejected = sum(row.count for row in judgment.rejections)
    _expect(issues, rejected == 0, "m01->m02 boundary",
            f"inventory-derived refs must all be current, rejected {rejected}")
    return issues, {"consumed_external_refs": len(external),
                    "accepted_evidence_refs": len(judgment.references)}


def edge_m03_recall_to_m02_freshness(modules, artifacts_by_key):
    issues: List[str] = []
    recall_result = artifacts_by_key[KEY_M03_RECALL]["recall"]
    items = list(recall_result.get("items", []))
    mod = modules[KEY_M02_FRESHNESS]
    refs = [mod.SourceRef(item["source_id"], item["source_version"],
                          FIXTURE_VALID_AT, FIXTURE_OBSERVED_AT) for item in items]
    versions = {item["source_id"]: item["source_version"] for item in items}
    acl = {identity: True for identity in versions}
    judgment = mod.judge_source_freshness(
        refs, current_versions=versions, current_acl=acl,
        reference_time=FIXTURE_REFERENCE_TIME)
    accepted = sorted(ref.identity for ref in judgment.references)
    _expect(issues, accepted == sorted(versions), "m03->m02 boundary",
            f"freshness accepted {accepted}, recalled sources are {sorted(versions)}")
    rejected = sum(row.count for row in judgment.rejections)
    _expect(issues, rejected == 0, "m03->m02 boundary",
            f"recalled provenance must stay current, rejected {rejected}")
    return issues, {"consumed_recall_items": len(items),
                    "accepted_evidence_refs": len(judgment.references)}


def edge_m01_inventory_to_m04_brief(modules, artifacts_by_key):
    issues: List[str] = []
    inventory = artifacts_by_key[KEY_M01_INVENTORY]["inventory"]
    files = list(inventory.get("files", []))
    rows = [(_SOURCE_NAME_SAFE.sub("_", row["path"]), row["sha256"]) for row in files]
    mod = modules[KEY_M04_BRIEF]
    request, evidence = _brief_fixture(rows)
    brief = mod.compile_brief(request, evidence)
    _brief_issue_rows(mod, brief, rows, issues)
    digests = {row["sha256"] for row in files}
    receipts = {claim.get("citation", {}).get("receipt_sha256")
                for claim in brief.get("claims", []) if isinstance(claim, Mapping)}
    _expect(issues, receipts == digests, "m01->m04 boundary",
            "brief citation receipts do not equal the inventory digests")
    coverage = [row for row in brief.get("coverage", [])
                if isinstance(row, Mapping) and row.get("topic") == BRIEF_TOPIC]
    _expect(issues, bool(coverage)
            and coverage[0].get("explicit_sources") == len(rows),
            "m01->m04 boundary", "coverage does not count one explicit source per "
            "inventory artifact")
    used = {source.get("source"): source.get("claims_used")
            for source in brief.get("sources", []) if isinstance(source, Mapping)}
    _expect(issues, all(value == 1 for value in used.values()) and len(used) == len(rows),
            "m01->m04 boundary", f"claims_used is not one per source: {used!r}")
    return issues, {"consumed_inventory_files": len(files),
                    "brief_claims": len(list(brief.get("claims", [])))}


_EDGE_PROBES = {spec.name: spec for spec in EDGE_SPECS}


# --- runner -------------------------------------------------------------------

def _module_entry(spec: ModuleSpec, root: Path, modules, artifacts_by_key) -> dict:
    path = root / spec.relative_path
    issues: List[str] = []
    metrics: Dict[str, Any] = {}
    if not path.is_file():
        _issue(issues, "MODULE_MISSING", f"{spec.relative_path} is absent")
        status = STATUS_INCOMPATIBLE if spec.required else STATUS_ABSENT_OPTIONAL
        return {"key": spec.key, "path": spec.relative_path,
                "required": spec.required, "status": status,
                "issues": issues, "metrics": metrics}

    try:
        mod = load_module(path)
    except BaseException as exc:  # noqa: BLE001 - recorded, never masked
        _issue(issues, "MODULE_UNREADABLE", f"{type(exc).__name__}: {exc}")
        return {"key": spec.key, "path": spec.relative_path,
                "required": spec.required, "status": STATUS_INCOMPATIBLE,
                "issues": issues, "metrics": metrics}
    modules[spec.key] = mod

    present = 0
    exported = getattr(mod, "__all__", None)
    for call in spec.callables:
        target = getattr(mod, call.name, None)
        if target is None:
            _issue(issues, "MISSING_CALLABLE",
                   f"{spec.key} lacks public callable {call.name!r}")
            continue
        present += 1
        if not callable(target):
            _issue(issues, "NOT_CALLABLE",
                   f"{spec.key}.{call.name} is not callable")
            continue
        if isinstance(exported, (list, tuple)) and call.name not in exported:
            _issue(issues, "NOT_EXPORTED",
                   f"{spec.key}.{call.name} is not listed in __all__")
        issues.extend(_signature_issues(
            target, call.params, f"{spec.key}.{call.name}"))

    metrics = {"callables_required": len(spec.callables),
               "callables_present": present, "probe_executed": False}
    if not issues:
        probe = globals()[spec.probe]
        try:
            probe_issues, probe_metrics, artifacts = probe(mod, artifacts_by_key)
        except BaseException as exc:  # noqa: BLE001 - recorded, never masked
            _issue(issues, "PROBE_ERROR", f"{type(exc).__name__}: {exc}")
        else:
            issues.extend(probe_issues)
            metrics.update(probe_metrics)
            metrics["probe_executed"] = True
            artifacts_by_key[spec.key] = artifacts

    if issues:
        status = STATUS_INCOMPATIBLE
    else:
        status = STATUS_PASS
    return {"key": spec.key, "path": spec.relative_path,
            "required": spec.required, "status": status,
            "issues": issues, "metrics": metrics}


def _edge_entry(spec: EdgeSpec, entries_by_key, modules, artifacts_by_key) -> dict:
    issues: List[str] = []
    endpoints = (entries_by_key[spec.source_key], entries_by_key[spec.target_key])
    if any(entry["status"] == STATUS_ABSENT_OPTIONAL for entry in endpoints):
        absent = [entry["key"] for entry in endpoints
                  if entry["status"] == STATUS_ABSENT_OPTIONAL]
        _issue(issues, "EDGE_ENDPOINT_ABSENT",
               "optional endpoint absent: " + ", ".join(absent))
        return {"name": spec.name, "from": spec.source_key, "to": spec.target_key,
                "status": STATUS_ABSENT_OPTIONAL, "issues": issues, "metrics": {}}
    if any(entry["status"] == STATUS_INCOMPATIBLE for entry in endpoints):
        broken = [entry["key"] for entry in endpoints
                  if entry["status"] == STATUS_INCOMPATIBLE]
        _issue(issues, "EDGE_ENDPOINT_INCOMPATIBLE",
               "endpoint is not compatible: " + ", ".join(broken))
        return {"name": spec.name, "from": spec.source_key, "to": spec.target_key,
                "status": STATUS_INCOMPATIBLE, "issues": issues, "metrics": {}}
    try:
        edge_issues, metrics = globals()[spec.probe](modules, artifacts_by_key)
    except KeyError as exc:  # a passed module lacks what the boundary needs
        _issue(issues, "EDGE_PROBE_ERROR", f"missing boundary data: {exc}")
        return {"name": spec.name, "from": spec.source_key, "to": spec.target_key,
                "status": STATUS_INCOMPATIBLE, "issues": issues, "metrics": {}}
    except BaseException as exc:  # noqa: BLE001 - recorded, never masked
        _issue(issues, "EDGE_PROBE_ERROR", f"{type(exc).__name__}: {exc}")
        return {"name": spec.name, "from": spec.source_key, "to": spec.target_key,
                "status": STATUS_INCOMPATIBLE, "issues": issues, "metrics": {}}
    issues.extend(edge_issues)
    status = STATUS_PASS if not issues else STATUS_INCOMPATIBLE
    return {"name": spec.name, "from": spec.source_key, "to": spec.target_key,
            "status": status, "issues": issues, "metrics": metrics}


def _counts(entries: List[dict]) -> Dict[str, int]:
    counts = {"total": len(entries), "pass": 0, "absent_optional": 0,
              "incompatible": 0}
    for entry in entries:
        if entry["status"] == STATUS_PASS:
            counts["pass"] += 1
        elif entry["status"] == STATUS_ABSENT_OPTIONAL:
            counts["absent_optional"] += 1
        else:
            counts["incompatible"] += 1
    return counts


def run_harness(repo_root: Optional[str] = None) -> dict:
    """Build the compatibility matrix for ``repo_root`` (read-only)."""
    root = Path(repo_root) if repo_root is not None else DEFAULT_REPO_ROOT
    modules: Dict[str, Any] = {}
    artifacts_by_key: Dict[str, Any] = {}
    module_entries = [_module_entry(spec, root, modules, artifacts_by_key)
                      for spec in MODULE_SPECS]
    entries_by_key = {entry["key"]: entry for entry in module_entries}
    edge_entries = [_edge_entry(spec, entries_by_key, modules, artifacts_by_key)
                    for spec in EDGE_SPECS]

    statuses = [entry["status"] for entry in module_entries + edge_entries]
    if STATUS_INCOMPATIBLE in statuses:
        overall = OVERALL_INCOMPATIBLE
    elif STATUS_ABSENT_OPTIONAL in statuses:
        overall = OVERALL_PARTIAL_ABSENT
    else:
        overall = OVERALL_PASS

    return {
        "schema": MATRIX_SCHEMA,
        "criterion_id": CRITERION_ID,
        "refs": list(SOURCE_REFS),
        "scope": SCOPE_NOTE,
        "overall": overall,
        "product_qualified": False,
        "qualification_claimed": False,
        "counts": {"modules": _counts(module_entries), "edges": _counts(edge_entries)},
        "modules": module_entries,
        "edges": edge_entries,
    }


def render_json(matrix: Mapping) -> str:
    """Canonical, deterministic JSON rendering of a matrix."""
    return json.dumps(matrix, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def main(argv=None) -> int:
    cli = argparse.ArgumentParser(description="V27 R07 cross-module smoke harness")
    cli.add_argument("--root", default=None,
                     help="repository root to probe (default: this repo's root)")
    args = cli.parse_args(argv)
    matrix = run_harness(args.root)
    print(render_json(matrix))
    return 0 if matrix["overall"] != OVERALL_INCOMPATIBLE else 1


__all__ = [
    "CRITERION_ID",
    "MATRIX_SCHEMA",
    "MODULE_SPECS",
    "EDGE_SPECS",
    "DEFAULT_REPO_ROOT",
    "STATUS_PASS",
    "STATUS_ABSENT_OPTIONAL",
    "STATUS_INCOMPATIBLE",
    "OVERALL_PASS",
    "OVERALL_PARTIAL_ABSENT",
    "OVERALL_INCOMPATIBLE",
    "load_module",
    "run_harness",
    "render_json",
    "main",
]
