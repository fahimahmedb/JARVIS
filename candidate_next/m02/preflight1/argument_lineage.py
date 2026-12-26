"""Evidence-preserving argument lineage over a supplied already-authorized reasoning result.

The caller supplies (1) an already-authorized reasoning result as a typed graph
of PREMISE, SUBCLAIM, INFERENCE and CONCLUSION nodes, and (2) the current
evidence registry for the cited sources.  This module never reasons, retrieves,
scores, reconstructs hidden reasoning or executes tools: it only checks the
structural integrity of the lineage, verifies each observed premise against the
source revision/digest it quotes, and deterministically propagates premise
status to dependent conclusions.

Observed fact vs inference is explicit and mutually exclusive: only PREMISE
nodes may be OBSERVED facts carrying a source binding (source, revision,
digest), and only SUBCLAIM/INFERENCE/CONCLUSION nodes may be INFERRED and
depend on a support set.  Admission refusals (InvalidLineage.reason):

  MALFORMED_ENVELOPE       bad result envelope (authorization, node set)
  MALFORMED_EVIDENCE       bad evidence registry record
  MALFORMED_NODE           bad node shape, kind, fact marker or field format
  DUPLICATE_IDENTITY       twice the same node id or source identity
  PREMISE_CANNOT_INFER     a premise tries to declare supports
  DERIVED_CANNOT_OBSERVE   a derived node tries to carry a source binding
  DISCONNECTED_SUPPORT     dangling or empty support set on a derived node
  CYCLE                    the support graph is not a DAG
  DIGEST_MISMATCH          a premise does not quote the digest attested for
                           the source revision it cites
  FALSE_COMPLETE_CONCLUSION a node claims a completeness its supports deny

Premise status uses one deterministic severity order, strongest first, both to
combine per-premise findings and to propagate them to dependent nodes:

  REVOKED > CONFLICTING > MISSING > STALE > UNKNOWN > SUPPORTED

  REVOKED     source rights changed to REVOKED in the registry
  CONFLICTING one claim key is asserted from distinct evidence bindings
  MISSING     the cited source is absent from the current registry
  STALE       the cited revision is no longer the attested current revision
  UNKNOWN     revision attested without a verifiable digest, or indeterminate
  SUPPORTED   binding matches the current revision and its attested digest

A dependent node inherits the strongest status of its supports, labeled
<STATUS>_SUPPORT (SUPPORTED stays SUPPORTED).  The admitted evaluation keeps
every unrelated supported claim, masks all details of revoked sources
(identifier, revision, digest, value) in its output, and grants no authority:
the supplied authorization marker is echoed, never verified here.

Scope: local DEV candidate component for M02 (consumers M02/M03/R07; M06
independent).  Distinct from B78 contradiction finding, B56 summary wording,
B102 sensitivity, B85 compaction and B108 strategy choice.  Not a model or
runtime qualification.  Pure standard library, no I/O, no network, no LLM.
"""
from __future__ import annotations

import re

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_MAX_NODES = 64
_MAX_SUPPORTS = 8
_MAX_SOURCES = 32

PREMISE = "PREMISE"
SUBCLAIM = "SUBCLAIM"
INFERENCE = "INFERENCE"
CONCLUSION = "CONCLUSION"
_DERIVED_KINDS = frozenset({SUBCLAIM, INFERENCE, CONCLUSION})
_KINDS = frozenset({PREMISE}) | _DERIVED_KINDS

OBSERVED = "OBSERVED"
INFERRED = "INFERRED"

SUPPORTED = "SUPPORTED"
MISSING = "MISSING"
CONFLICTING = "CONFLICTING"
STALE = "STALE"
REVOKED = "REVOKED"
UNKNOWN = "UNKNOWN"

# Single deterministic severity order, strongest first.
_SEVERITY = (REVOKED, CONFLICTING, MISSING, STALE, UNKNOWN, SUPPORTED)
_RANK = {status: rank for rank, status in enumerate(_SEVERITY)}
_SUPPORT_LABEL = {REVOKED: "REVOKED_SUPPORT", CONFLICTING: "CONFLICTING_SUPPORT",
                  MISSING: "MISSING_SUPPORT", STALE: "STALE_SUPPORT",
                  UNKNOWN: "UNKNOWN_SUPPORT", SUPPORTED: SUPPORTED}

_RIGHTS = frozenset({"ACTIVE", "REVOKED"})
_RESULT_KEYS = frozenset({"authorization", "nodes"})
_EVIDENCE_KEYS = frozenset({"sources"})
_SOURCE_REQUIRED = frozenset({"source", "rights"})
_SOURCE_OPTIONAL = frozenset({"current_revision", "revisions"})
_PREMISE_REQUIRED = frozenset({"id", "kind", "fact", "claim", "source", "revision", "digest"})
_PREMISE_OPTIONAL = frozenset({"value", "supports"})
_DERIVED_REQUIRED = frozenset({"id", "kind", "fact", "supports"})
_DERIVED_OPTIONAL = frozenset({"asserts_complete", "source", "revision", "digest"})


class InvalidLineage(ValueError):
    """Refused lineage admission; .reason names the first deterministic failure."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _identifier(value):
    return type(value) is str and _REF.fullmatch(value) is not None


def _sha256(value):
    return type(value) is str and _SHA256.fullmatch(value) is not None


def _scalar(value):
    if value is None or type(value) in (str, int, bool):
        return True
    if type(value) is float:
        return value == value and value not in (float("inf"), float("-inf"))
    return False


def _parse_result(result):
    if type(result) is not dict or set(result) != _RESULT_KEYS:
        raise InvalidLineage("MALFORMED_ENVELOPE", "result keys must be exactly authorization and nodes")
    authorization = result["authorization"]
    if not _identifier(authorization):
        raise InvalidLineage("MALFORMED_ENVELOPE", "authorization must be an identifier")
    nodes = result["nodes"]
    if type(nodes) is not list or not (1 <= len(nodes) <= _MAX_NODES):
        raise InvalidLineage("MALFORMED_ENVELOPE", f"nodes must be a list of 1..{_MAX_NODES} entries")
    return authorization, nodes


def _parse_evidence(evidence):
    if type(evidence) is not dict or set(evidence) != _EVIDENCE_KEYS:
        raise InvalidLineage("MALFORMED_EVIDENCE", "evidence keys must be exactly sources")
    records = evidence["sources"]
    if type(records) is not list or len(records) > _MAX_SOURCES:
        raise InvalidLineage("MALFORMED_EVIDENCE", f"sources must be a list of at most {_MAX_SOURCES} records")
    registry = {}
    for record in records:
        if type(record) is not dict or not (_SOURCE_REQUIRED <= set(record) and set(record) <= _SOURCE_REQUIRED | _SOURCE_OPTIONAL):
            raise InvalidLineage("MALFORMED_EVIDENCE", "source record keys must be source, rights, current_revision?, revisions?")
        sid = record["source"]
        if not _identifier(sid):
            raise InvalidLineage("MALFORMED_EVIDENCE", "source must be an identifier")
        if sid in registry:
            raise InvalidLineage("DUPLICATE_IDENTITY", f"duplicate evidence source {sid}")
        if record["rights"] not in _RIGHTS:
            raise InvalidLineage("MALFORMED_EVIDENCE", "rights must be ACTIVE or REVOKED")
        current = record.get("current_revision")
        if current is not None and not _identifier(current):
            raise InvalidLineage("MALFORMED_EVIDENCE", "current_revision must be an identifier or absent")
        revisions = record.get("revisions", {})
        if type(revisions) is not dict:
            raise InvalidLineage("MALFORMED_EVIDENCE", "revisions must be an object")
        attested = {}
        for revision, digest in revisions.items():
            if not _identifier(revision) or (digest is not None and not _sha256(digest)):
                raise InvalidLineage("MALFORMED_EVIDENCE", f"malformed attested revision for {sid}")
            attested[revision] = digest
        registry[sid] = {"rights": record["rights"], "current_revision": current, "revisions": attested}
    return registry


def _parse_premise(raw):
    nid = raw["id"]
    if not (_PREMISE_REQUIRED <= set(raw) and set(raw) <= _PREMISE_REQUIRED | _PREMISE_OPTIONAL):
        raise InvalidLineage("MALFORMED_NODE", f"premise {nid} keys must be id, kind, fact, claim, source, revision, digest, value?")
    if raw["fact"] != OBSERVED:
        raise InvalidLineage("MALFORMED_NODE", f"premise {nid} must be an OBSERVED fact")
    if "supports" in raw:
        raise InvalidLineage("PREMISE_CANNOT_INFER", f"premise {nid} must not declare supports")
    for key in ("claim", "source", "revision"):
        if not _identifier(raw[key]):
            raise InvalidLineage("MALFORMED_NODE", f"premise {nid} {key} must be an identifier")
    if not _sha256(raw["digest"]):
        raise InvalidLineage("MALFORMED_NODE", f"premise {nid} digest must be lowercase sha256 hex")
    value = raw.get("value")
    if not _scalar(value):
        raise InvalidLineage("MALFORMED_NODE", f"premise {nid} value must be a finite scalar or absent")
    return {"id": nid, "kind": PREMISE, "fact": OBSERVED, "claim": raw["claim"],
            "source": raw["source"], "revision": raw["revision"], "digest": raw["digest"],
            "value": value}


def _parse_derived(raw):
    nid, kind = raw["id"], raw["kind"]
    if not (_DERIVED_REQUIRED <= set(raw) and set(raw) <= _DERIVED_REQUIRED | _DERIVED_OPTIONAL):
        raise InvalidLineage("MALFORMED_NODE", f"{kind} {nid} keys must be id, kind, fact, supports, asserts_complete?")
    if raw["fact"] != INFERRED:
        raise InvalidLineage("MALFORMED_NODE", f"{kind} {nid} must be an INFERRED fact")
    if any(key in raw for key in ("source", "revision", "digest")):
        raise InvalidLineage("DERIVED_CANNOT_OBSERVE", f"{kind} {nid} must not carry a source binding")
    supports = raw["supports"]
    if (type(supports) is not list or len(supports) > _MAX_SUPPORTS
            or not all(_identifier(s) for s in supports)):
        raise InvalidLineage("MALFORMED_NODE", f"{kind} {nid} supports must be at most {_MAX_SUPPORTS} identifiers")
    if len(set(supports)) != len(supports):
        raise InvalidLineage("MALFORMED_NODE", f"{kind} {nid} repeats a support")
    if not supports:
        raise InvalidLineage("DISCONNECTED_SUPPORT", f"{kind} {nid} declares no support")
    asserts_complete = raw.get("asserts_complete", False)
    if type(asserts_complete) is not bool:
        raise InvalidLineage("MALFORMED_NODE", f"{kind} {nid} asserts_complete must be a boolean")
    return {"id": nid, "kind": kind, "fact": INFERRED, "supports": tuple(supports),
            "asserts_complete": asserts_complete}


def _parse_nodes(nodes):
    parsed = {}
    for raw in nodes:
        if type(raw) is not dict or raw.get("kind") not in _KINDS or not _identifier(raw.get("id")):
            raise InvalidLineage("MALFORMED_NODE", "each node needs a valid id and a PREMISE/SUBCLAIM/INFERENCE/CONCLUSION kind")
        if raw["id"] in parsed:
            raise InvalidLineage("DUPLICATE_IDENTITY", f"duplicate node id {raw['id']}")
        parsed[raw["id"]] = _parse_premise(raw) if raw["kind"] == PREMISE else _parse_derived(raw)
    return parsed


def _check_support_edges(parsed):
    for nid in sorted(parsed):
        node = parsed[nid]
        if node["kind"] == PREMISE:
            continue
        for support in node["supports"]:
            if support not in parsed:
                raise InvalidLineage("DISCONNECTED_SUPPORT", f"{nid} references unknown support {support}")


def _check_cycles(parsed):
    complete = set()

    def visit(nid, stacked, trail):
        if nid in complete:
            return
        node = parsed[nid]
        if node["kind"] == PREMISE:
            complete.add(nid)
            return
        if nid in stacked:
            raise InvalidLineage("CYCLE", " -> ".join(trail[trail.index(nid):] + [nid]))
        stacked.add(nid)
        trail.append(nid)
        for support in sorted(node["supports"]):
            visit(support, stacked, trail)
        stacked.remove(nid)
        trail.pop()
        complete.add(nid)

    for nid in sorted(parsed):
        visit(nid, set(), [])


def _premise_base_statuses(parsed, registry):
    base = {}
    for nid in sorted(parsed):
        node = parsed[nid]
        if node["kind"] != PREMISE:
            continue
        record = registry.get(node["source"])
        if record is None:
            base[nid] = MISSING
            continue
        if record["rights"] == REVOKED:
            base[nid] = REVOKED
            continue
        attested = record["revisions"].get(node["revision"], "ABSENT")
        if attested == "ABSENT":
            if record["current_revision"] is not None and node["revision"] != record["current_revision"]:
                base[nid] = STALE
            else:
                base[nid] = UNKNOWN
            continue
        if attested is None:
            base[nid] = UNKNOWN
            continue
        if attested != node["digest"]:
            raise InvalidLineage("DIGEST_MISMATCH",
                                f"{nid} does not quote the digest attested for {node['source']}@{node['revision']}")
        base[nid] = SUPPORTED if node["revision"] == record["current_revision"] else STALE
    groups = {}
    for nid in sorted(parsed):
        node = parsed[nid]
        if node["kind"] == PREMISE:
            groups.setdefault(node["claim"], []).append(nid)
    for members in (groups[claim] for claim in sorted(groups)):
        bindings = {(parsed[m]["source"], parsed[m]["revision"], parsed[m]["digest"], parsed[m]["value"])
                    for m in members}
        if len(bindings) > 1:
            for m in members:
                if base[m] != REVOKED:
                    base[m] = CONFLICTING
    return base


def _propagate(parsed, premise_base):
    base = dict(premise_base)
    done = set()

    def visit(nid):
        if nid in done:
            return base[nid]
        node = parsed[nid]
        if node["kind"] != PREMISE:
            worst = SUPPORTED
            for support in sorted(node["supports"]):
                status = visit(support)
                if _RANK[status] < _RANK[worst]:
                    worst = status
            base[nid] = worst
            done.add(nid)
        return base[nid]

    for nid in sorted(parsed):
        visit(nid)
    label = {nid: base[nid] if parsed[nid]["kind"] == PREMISE else _SUPPORT_LABEL[base[nid]]
             for nid in parsed}
    return base, label


def _premise_output(node, status, masked):
    if masked:
        return {"id": node["id"], "kind": PREMISE, "fact": OBSERVED, "claim": node["claim"],
                "status": status, "masked": True,
                "source": None, "revision": None, "digest": None, "value": None}
    return {"id": node["id"], "kind": PREMISE, "fact": OBSERVED, "claim": node["claim"],
            "status": status, "masked": False,
            "source": node["source"], "revision": node["revision"], "digest": node["digest"],
            "value": node["value"]}


def evaluate(result, evidence):
    """Check one supplied already-authorized reasoning result against evidence.

    Returns the admitted lineage evaluation, or raises InvalidLineage with the
    first deterministic refusal reason.  Pure function: no I/O, no model, no
    tool execution, no authority granted.
    """
    authorization, raw_nodes = _parse_result(result)
    registry = _parse_evidence(evidence)
    parsed = _parse_nodes(raw_nodes)
    _check_support_edges(parsed)
    _check_cycles(parsed)
    base = _premise_base_statuses(parsed, registry)
    base, label = _propagate(parsed, base)
    for nid in sorted(parsed):
        node = parsed[nid]
        if node["kind"] in _DERIVED_KINDS and node["asserts_complete"] and base[nid] != SUPPORTED:
            raise InvalidLineage("FALSE_COMPLETE_CONCLUSION",
                                 f"{nid} claims completeness but is {label[nid]}")
    nodes = []
    for nid in sorted(parsed):
        node = parsed[nid]
        if node["kind"] == PREMISE:
            nodes.append(_premise_output(node, base[nid], base[nid] == REVOKED))
        else:
            nodes.append({"id": nid, "kind": node["kind"], "fact": INFERRED,
                          "status": label[nid], "established": base[nid] == SUPPORTED,
                          "asserts_complete": node["asserts_complete"],
                          "supports": sorted(node["supports"])})
    conclusions = sorted(nid for nid in parsed if parsed[nid]["kind"] == CONCLUSION)
    return {
        "status": "LINEAGE_ADMITTED",
        "authorization": authorization,
        "nodes": nodes,
        "supported_conclusions": [nid for nid in conclusions if base[nid] == SUPPORTED],
        "non_supported_conclusions": [nid for nid in conclusions if base[nid] != SUPPORTED],
        "authority_granted": False,
    }
