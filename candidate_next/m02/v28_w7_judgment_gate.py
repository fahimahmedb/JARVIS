"""Deterministic claim provenance graphs for the V28 wave 7 judgment gate.

The builder consumes only caller-supplied claims, evidence references and current
source pins.  It never retrieves source content and never decides whether a
claim is true.  ``ATTESTED`` means that every declared evidence reference is
bound to the current source SHA-256 at the envelope's project and Git base SHA.
``UNKNOWN`` means that a claim has no declared evidence; factual truth remains
``UNKNOWN`` even when provenance is complete.

Malformed shapes, missing fields, stale pins, unknown source pins and project
scope mismatches raise :class:`ProvenanceRefusal`.  Empty claim and evidence
lists are valid and produce explicit ``UNKNOWN`` results.  Every valid graph is
JSON-serializable, independent of input list ordering and carries digests for
its claims, evidence, source pins, edges and complete canonical graph body.

Scope: isolated M02 DEV candidate for F03/F29 and INT01/INT02.  Pure stdlib, no
I/O, network, wall clock, randomness, model call, authority grant or production
mutation.  A graph is evidence metadata, not a product qualification.
"""

from __future__ import annotations

import hashlib
import json
import re

INPUT_SCHEMA = "JARVIS-M02-V28-W7-CLAIM-PROVENANCE-REQUEST/1"
GRAPH_SCHEMA = "JARVIS-M02-V28-W7-CLAIM-PROVENANCE-GRAPH/1"

ATTESTED = "ATTESTED"
COMPLETE = "COMPLETE"
PARTIAL = "PARTIAL"
UNKNOWN = "UNKNOWN"
WITNESSED_BY = "WITNESSED_BY"

MAX_CLAIMS = 128
MAX_SOURCE_PINS = 256
MAX_EVIDENCE_PER_CLAIM = 64
MAX_TOTAL_EVIDENCE = 1024
MAX_CLAIM_ID_LENGTH = 96
MAX_CLAIM_TEXT_LENGTH = 8192
MAX_SOURCE_LENGTH = 512
MAX_LOCATOR_LENGTH = 256

_PROJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_CLAIM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
_BASE_SHA = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

_ENVELOPE_KEYS = frozenset({"schema", "project", "base_sha", "claims", "pins"})
_CLAIM_KEYS = frozenset({"id", "text", "evidence"})
_EVIDENCE_KEYS = frozenset({"source", "locator", "sha256"})
_PIN_KEYS = frozenset({"source", "project", "base_sha", "sha256"})

LIMITS = (
    "ATTESTED binds claims to caller-declared current pins; it does not establish factual truth.",
    "No source content is retrieved or read; only declared references and digests are graphed.",
    "UNKNOWN records absent claims or evidence and is never a negative factual verdict.",
)


class ProvenanceRefusal(ValueError):
    """Stable fail-closed admission error with a machine-readable code/path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise ProvenanceRefusal(code, path)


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


def _project(value: object, path: str) -> str:
    _need(type(value) is str and _PROJECT.fullmatch(value) is not None, "PROJECT_INVALID", path)
    return value


def _base_sha(value: object, path: str) -> str:
    _need(type(value) is str and _BASE_SHA.fullmatch(value) is not None, "BASE_SHA_INVALID", path)
    return value


def _sha256(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _SHA256.fullmatch(value) is not None, code, path)
    return value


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


def graph_digest(graph: object) -> str:
    """Recompute a graph digest, excluding only its top-level self-reference."""

    _need(type(graph) is dict, "GRAPH_SHAPE_INVALID", "graph")
    body = {key: value for key, value in graph.items() if key != "graph_sha256"}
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
        pin_base = _base_sha(pin["base_sha"], f"{item_path}.base_sha")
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


def _parse_evidence(
    raw_evidence: object,
    claim_id: str,
    project: str,
    base_sha: str,
    pins: dict,
    item_path: str,
) -> list[dict]:
    _need(type(raw_evidence) is list, "EVIDENCE_SHAPE_INVALID", item_path)
    _need(
        len(raw_evidence) <= MAX_EVIDENCE_PER_CLAIM,
        "TOO_MUCH_CLAIM_EVIDENCE",
        item_path,
    )

    normalized = []
    seen = set()
    for index, raw in enumerate(raw_evidence):
        evidence_path = f"{item_path}[{index}]"
        evidence = _exact_keys(raw, _EVIDENCE_KEYS, "EVIDENCE", evidence_path)
        source = _clean_text(
            evidence["source"],
            MAX_SOURCE_LENGTH,
            "EVIDENCE_SOURCE_INVALID",
            f"{evidence_path}.source",
        )
        locator = _clean_text(
            evidence["locator"],
            MAX_LOCATOR_LENGTH,
            "EVIDENCE_LOCATOR_INVALID",
            f"{evidence_path}.locator",
        )
        source_sha = _sha256(
            evidence["sha256"], "EVIDENCE_SHA256_INVALID", f"{evidence_path}.sha256"
        )
        identity = (source, locator)
        _need(identity not in seen, "DUPLICATE_EVIDENCE_LOCATOR", evidence_path)
        seen.add(identity)
        _need(source in pins, "SOURCE_PIN_MISSING", f"{evidence_path}.source")
        _need(
            source_sha == pins[source]["sha256"],
            "STALE_SOURCE_SHA_PIN",
            f"{evidence_path}.sha256",
        )

        evidence_body = {
            "schema": INPUT_SCHEMA,
            "kind": "evidence",
            "claim": claim_id,
            "project": project,
            "base_sha": base_sha,
            "source": source,
            "locator": locator,
            "sha256": source_sha,
        }
        normalized.append(
            {
                "source": source,
                "locator": locator,
                "sha256": source_sha,
                "evidence_sha256": provenance_digest(evidence_body),
            }
        )

    normalized.sort(key=lambda evidence: (evidence["source"], evidence["locator"]))
    return normalized


def _parse_claims(
    raw_claims: object, project: str, base_sha: str, pins: dict
) -> list[dict]:
    _need(type(raw_claims) is list, "CLAIMS_SHAPE_INVALID", "claims")
    _need(len(raw_claims) <= MAX_CLAIMS, "TOO_MANY_CLAIMS", "claims")

    normalized = []
    seen = set()
    total_evidence = 0
    for index, raw in enumerate(raw_claims):
        item_path = f"claims[{index}]"
        claim = _exact_keys(raw, _CLAIM_KEYS, "CLAIM", item_path)
        claim_id = _clean_text(
            claim["id"], MAX_CLAIM_ID_LENGTH, "CLAIM_ID_INVALID", f"{item_path}.id"
        )
        _need(_CLAIM_ID.fullmatch(claim_id) is not None, "CLAIM_ID_INVALID", f"{item_path}.id")
        _need(claim_id not in seen, "DUPLICATE_CLAIM_ID", f"{item_path}.id")
        seen.add(claim_id)
        text = _clean_text(
            claim["text"], MAX_CLAIM_TEXT_LENGTH, "CLAIM_TEXT_INVALID", f"{item_path}.text"
        )
        total_evidence += len(claim["evidence"]) if type(claim["evidence"]) is list else 0
        _need(total_evidence <= MAX_TOTAL_EVIDENCE, "TOO_MUCH_TOTAL_EVIDENCE", "claims")
        evidence = _parse_evidence(
            claim["evidence"],
            claim_id,
            project,
            base_sha,
            pins,
            f"{item_path}.evidence",
        )
        claim_body = {
            "schema": INPUT_SCHEMA,
            "kind": "claim",
            "project": project,
            "base_sha": base_sha,
            "id": claim_id,
            "text": text,
            "evidence": evidence,
        }
        normalized.append(
            {
                "id": claim_id,
                "text": text,
                "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "provenance_status": ATTESTED if evidence else UNKNOWN,
                "evidence": evidence,
                "claim_sha256": provenance_digest(claim_body),
            }
        )

    normalized.sort(key=lambda claim: claim["id"])
    return normalized


def _source_nodes(claims: list[dict], pins: dict) -> list[dict]:
    used_sources = sorted(
        {evidence["source"] for claim in claims for evidence in claim["evidence"]}
    )
    nodes = []
    for source in used_sources:
        pin_body = {"schema": INPUT_SCHEMA, "kind": "source_pin", **pins[source]}
        nodes.append(
            {
                "source": source,
                "sha256": pins[source]["sha256"],
                "source_pin_sha256": provenance_digest(pin_body),
            }
        )
    return nodes


def _edges(claims: list[dict]) -> list[dict]:
    edges = []
    for claim in claims:
        for evidence in claim["evidence"]:
            edge_body = {
                "schema": INPUT_SCHEMA,
                "relation": WITNESSED_BY,
                "claim": claim["id"],
                "source": evidence["source"],
                "locator": evidence["locator"],
                "evidence_sha256": evidence["evidence_sha256"],
            }
            edges.append({**edge_body, "edge_sha256": provenance_digest(edge_body)})
    edges.sort(key=lambda edge: (edge["claim"], edge["source"], edge["locator"]))
    return edges


def build_claim_provenance_graph(envelope: object) -> dict:
    """Build a canonical graph or raise :class:`ProvenanceRefusal`.

    Required envelope keys are ``schema``, ``project``, ``base_sha``, ``claims``
    and ``pins``.  Every pin must match the envelope project/base, including
    unused pins.  Every evidence item must name a declared source and exactly
    match its current SHA-256.  Thus no partial graph escapes a failed pin.

    Empty ``claims`` yields ``UNKNOWN/CLAIMS_EMPTY``.  An empty claim ``evidence``
    list yields an ``UNKNOWN`` claim and ``EVIDENCE_ABSENT``; mixed graphs are
    ``PARTIAL``.  Inputs are never mutated and valid outputs do not depend on
    the order of claims, pins or evidence references.
    """

    request = _exact_keys(envelope, _ENVELOPE_KEYS, "ENVELOPE", "envelope")
    _need(request["schema"] == INPUT_SCHEMA, "SCHEMA_MISMATCH", "envelope.schema")
    project = _project(request["project"], "envelope.project")
    base_sha = _base_sha(request["base_sha"], "envelope.base_sha")
    normalized_pins, pins_by_source = _parse_pins(request["pins"], project, base_sha)
    claims = _parse_claims(request["claims"], project, base_sha, pins_by_source)
    sources = _source_nodes(claims, pins_by_source)
    edges = _edges(claims)

    unknowns = [
        {"claim": claim["id"], "reason": "EVIDENCE_ABSENT", "status": UNKNOWN}
        for claim in claims
        if not claim["evidence"]
    ]
    if not claims:
        unknowns = [{"claim": UNKNOWN, "reason": "CLAIMS_EMPTY", "status": UNKNOWN}]

    attested_count = sum(claim["provenance_status"] == ATTESTED for claim in claims)
    if not claims or attested_count == 0:
        decision = UNKNOWN
    elif attested_count < len(claims):
        decision = PARTIAL
    else:
        decision = COMPLETE

    graph = {
        "schema": GRAPH_SCHEMA,
        "decision": decision,
        "truth_status": UNKNOWN,
        "project": project,
        "base_sha": base_sha,
        "claims": claims,
        "sources": sources,
        "edges": edges,
        "unknowns": unknowns,
        "digests": {
            "claim_set_sha256": provenance_digest(claims),
            "pin_registry_sha256": provenance_digest(normalized_pins),
            "edge_set_sha256": provenance_digest(edges),
        },
        "authority_granted": False,
        "external_effects": "NONE",
        "limits": list(LIMITS),
    }
    graph["graph_sha256"] = graph_digest(graph)
    return graph


def encode_graph(graph: object) -> str:
    """Encode an already built graph as deterministic strict JSON."""

    return canonical_json(graph)


# Short integration aliases; all use the same strict builder and canonical form.
build_provenance_graph = build_claim_provenance_graph
build_graph = build_claim_provenance_graph


__all__ = [
    "ATTESTED",
    "COMPLETE",
    "GRAPH_SCHEMA",
    "INPUT_SCHEMA",
    "LIMITS",
    "MAX_CLAIMS",
    "MAX_EVIDENCE_PER_CLAIM",
    "MAX_SOURCE_PINS",
    "MAX_TOTAL_EVIDENCE",
    "PARTIAL",
    "ProvenanceRefusal",
    "UNKNOWN",
    "WITNESSED_BY",
    "build_claim_provenance_graph",
    "build_graph",
    "build_provenance_graph",
    "canonical_json",
    "encode_graph",
    "graph_digest",
    "provenance_digest",
]
