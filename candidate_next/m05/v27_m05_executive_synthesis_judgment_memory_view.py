"""M05 executive synthesis integrated with judgment gate and scoped recall.

Pure stdlib DEV candidate.  It consumes:

  * judgment gate decisions produced by ``candidate_next/m02/v28_w7_judgment_gate``
    (graph outputs, raw gate envelopes or explicit gate verdicts), and
  * scoped memory recall results produced by
    ``candidate_next/m03/preflight1/memory_recall_scope`` (raw descriptors and
    query, or an already computed recall result).

It never retrieves sources, calls a model, writes storage, opens a socket or
grants authority.  Every admitted decision and memory keeps explicit
provenance (gate graph/refusal metadata, memory id, project scope, source id,
source version, source digest, timestamp, recall reason and query identity).

Acceptance rules (fail closed):

  * Accept, abstain and reject distinctions from the gate are preserved in
    separate sections and counters.  A v28 gate graph decision ``COMPLETE``
    maps to ``accept``; ``PARTIAL`` and ``UNKNOWN`` map to ``abstain``; a gate
    ``ProvenanceRefusal`` or an explicit ``reject`` verdict maps to ``reject``.
  * Rejected gate decisions are never promoted: they stay in the dedicated
    ``rejected`` section, are never emitted in the accepted/abstained sections,
    and any memory item explicitly linked to a rejected decision is excluded.
  * Unscoped memory recall results are excluded from the view: every admitted
    memory item must carry the requested project, the exact recall query
    identity and complete provenance metadata.  A recall result whose query
    identity differs from the requested query is entirely excluded as
    unscoped.  Exclusions stay explicit and counted; nothing is dropped
    silently.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from dataclasses import dataclass
from pathlib import Path
import re

SCHEMA = "V27-M05-EXECUTIVE-SYNTHESIS-JUDGMENT-MEMORY-VIEW/1"

ACCEPT = "accept"
ABSTAIN = "abstain"
REJECT = "reject"
VERDICTS = (ACCEPT, ABSTAIN, REJECT)
_VERDICT_ALIASES = {
    "accept": ACCEPT,
    "accepted": ACCEPT,
    "abstain": ABSTAIN,
    "abstained": ABSTAIN,
    "reject": REJECT,
    "rejected": REJECT,
}

INPUT_INVALID = "INPUT_INVALID"
GATE_INPUT_INVALID = "GATE_INPUT_INVALID"
DECISION_INVALID = "DECISION_INVALID"
QUERY_INVALID = "QUERY_INVALID"
RECALL_RESULT_INVALID = "RECALL_RESULT_INVALID"

MAX_DECISIONS = 64
MAX_TEXT = 300
MAX_DISPLAY = 200
MAX_MEMORIES = 256

_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_DECISION_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")

_UNSCOPED_RECALL_RESULT = "UNSCOPED_RECALL_RESULT"
_UNSCOPED_MEMORY_RECALL = "UNSCOPED_MEMORY_RECALL"
_MEMORY_PROVENANCE_INVALID = "MEMORY_PROVENANCE_INVALID"
_REJECTED_DECISION_MEMORY = "REJECTED_DECISION_MEMORY"

_EXPLICIT_KEYS = frozenset({"decision_id", "verdict", "text", "provenance"})
_EXPLICIT_OPTIONAL = frozenset({"reason"})

_REFERENCE_CACHE: dict[str, object] = {}


class Refusal(Exception):
    """Fail-closed refusal carrying a stable machine-readable reason."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _invalid(reason: str = INPUT_INVALID) -> Refusal:
    return Refusal(reason)


def _clean_text(value: object, limit: int, reason: str) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= limit
        or value != value.strip()
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        raise _invalid(reason)
    return value


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def text_digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _load_reference(relative: str, module_name: str):
    cached = _REFERENCE_CACHE.get(module_name)
    if cached is not None:
        return cached
    path = Path(__file__).resolve().parents[2] / relative
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise _invalid(INPUT_INVALID)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _REFERENCE_CACHE[module_name] = module
    return module


def _judgment_gate():
    return _load_reference(
        "candidate_next/m02/v28_w7_judgment_gate.py",
        "_v27m05_ref_v28_w7_judgment_gate",
    )


def _memory_scope():
    return _load_reference(
        "candidate_next/m03/preflight1/memory_recall_scope.py",
        "_v27m05_ref_memory_recall_scope",
    )


@dataclass(frozen=True)
class GateDecision:
    """One normalized gate decision with stable provenance."""

    decision_id: str
    verdict: str
    text: str
    provenance: dict
    provenance_sha256: str

    def to_dict(self) -> dict:
        return {
            "decision_id": self.decision_id,
            "verdict": self.verdict,
            "text": self.text,
            "provenance": self.provenance,
            "provenance_sha256": self.provenance_sha256,
        }


@dataclass(frozen=True)
class MemoryEntry:
    """One scoped, fully provenanced recalled memory item."""

    memory_id: str
    project: str
    source_id: str
    source_version: str
    source_digest: str
    timestamp: int
    observed_at: str
    text: str
    reason: str
    provenance: dict

    def to_dict(self) -> dict:
        return {
            "memory_id": self.memory_id,
            "project": self.project,
            "text": self.text,
            "provenance": self.provenance,
        }


@dataclass(frozen=True)
class ExecutiveSynthesisView:
    """Deterministic executive view over gate decisions and scoped memory."""

    project: str
    query_id: str
    accepted: tuple
    abstained: tuple
    rejected: tuple
    memories: tuple
    excluded_memories: tuple
    counters: dict
    text: str

    @property
    def decisions(self) -> tuple:
        """Non-rejected decisions only; rejected ones stay in ``rejected``."""

        return self.accepted + self.abstained

    def render(self) -> str:
        return self.text

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "project": self.project,
            "query_id": self.query_id,
            "counters": dict(self.counters),
            "accepted": [d.to_dict() for d in self.accepted],
            "abstained": [d.to_dict() for d in self.abstained],
            "rejected": [d.to_dict() for d in self.rejected],
            "memories": [m.to_dict() for m in self.memories],
            "excluded_memories": list(self.excluded_memories),
            "excluded_count": len(self.excluded_memories),
            "text": self.text,
            "authority_granted": False,
            "external_effects": "NONE",
        }


def _gate_verdict_for_graph_decision(value: object) -> str:
    if value == "COMPLETE":
        return ACCEPT
    if value in ("PARTIAL", "UNKNOWN"):
        return ABSTAIN
    raise _invalid(GATE_INPUT_INVALID)


def _from_graph(raw: dict) -> GateDecision:
    gate = _judgment_gate()
    try:
        computed = gate.graph_digest(raw)
    except gate.ProvenanceRefusal:
        raise _invalid(GATE_INPUT_INVALID)
    if computed != raw.get("graph_sha256"):
        raise _invalid(GATE_INPUT_INVALID)
    if raw.get("schema") != gate.GRAPH_SCHEMA:
        raise _invalid(GATE_INPUT_INVALID)
    if raw.get("authority_granted") is not False or raw.get("external_effects") != "NONE":
        raise _invalid(GATE_INPUT_INVALID)
    if raw.get("truth_status") != gate.UNKNOWN:
        raise _invalid(GATE_INPUT_INVALID)
    verdict = _gate_verdict_for_graph_decision(raw.get("decision"))
    graph_sha = raw["graph_sha256"]
    claims = raw.get("claims")
    if not isinstance(claims, list):
        raise _invalid(GATE_INPUT_INVALID)
    claim_provenance = []
    for claim in claims:
        if not isinstance(claim, dict):
            raise _invalid(GATE_INPUT_INVALID)
        evidence_refs = []
        for evidence in claim.get("evidence", []):
            if not isinstance(evidence, dict):
                raise _invalid(GATE_INPUT_INVALID)
            evidence_refs.append(
                {
                    "source": evidence.get("source"),
                    "locator": evidence.get("locator"),
                    "sha256": evidence.get("sha256"),
                    "evidence_sha256": evidence.get("evidence_sha256"),
                }
            )
        claim_provenance.append(
            {
                "id": claim.get("id"),
                "provenance_status": claim.get("provenance_status"),
                "claim_sha256": claim.get("claim_sha256"),
                "evidence": evidence_refs,
            }
        )
    provenance = {
        "kind": "v28_w7_judgment_gate_graph",
        "gate_decision": raw["decision"],
        "graph_sha256": graph_sha,
        "project": raw.get("project"),
        "base_sha": raw.get("base_sha"),
        "truth_status": raw.get("truth_status"),
        "claim_ids": [entry["id"] for entry in claim_provenance],
        "claims": claim_provenance,
        "edge_set_sha256": raw.get("digests", {}).get("edge_set_sha256")
        if isinstance(raw.get("digests"), dict)
        else None,
        "authority_granted": False,
        "external_effects": "NONE",
    }
    return GateDecision(
        decision_id="gate-" + graph_sha[:16],
        verdict=verdict,
        text=(
            f"gate {raw['decision']} · {len(claim_provenance)} claim(s) · "
            "truth UNKNOWN"
        ),
        provenance=provenance,
        provenance_sha256=text_digest(provenance),
    )


def _from_refusal(raw: dict, index: int, error: object) -> GateDecision:
    code = getattr(error, "code", "GATE_REFUSAL")
    path = getattr(error, "path", "envelope")
    code = _one_line(str(code))[:96] or "GATE_REFUSAL"
    path = _one_line(str(path))[:128] or "envelope"
    provenance = {
        "kind": "v28_w7_judgment_gate_refusal",
        "code": code,
        "path": path,
        "input_index": index,
        "gate_decision": "REJECTED",
        "project": raw.get("project") if isinstance(raw.get("project"), str) else None,
        "base_sha": raw.get("base_sha") if isinstance(raw.get("base_sha"), str) else None,
        "authority_granted": False,
        "external_effects": "NONE",
    }
    return GateDecision(
        decision_id=f"gate-refused-{index}-{code}",
        verdict=REJECT,
        text=f"gate refusé · {code} at {path}"[:MAX_TEXT],
        provenance=provenance,
        provenance_sha256=text_digest(provenance),
    )


def _normalize_verdict(value: object) -> str:
    if not isinstance(value, str):
        raise _invalid(DECISION_INVALID)
    mapped = _VERDICT_ALIASES.get(value.strip().lower())
    if mapped is None:
        raise _invalid(DECISION_INVALID)
    return mapped


def _from_explicit(raw: dict) -> GateDecision:
    allowed = _EXPLICIT_KEYS | _EXPLICIT_OPTIONAL
    if not _EXPLICIT_KEYS <= set(raw) or set(raw) - allowed:
        raise _invalid(DECISION_INVALID)
    decision_id = raw["decision_id"]
    if not isinstance(decision_id, str) or _DECISION_ID.fullmatch(decision_id) is None:
        raise _invalid(DECISION_INVALID)
    verdict = _normalize_verdict(raw["verdict"])
    text = _clean_text(raw["text"], MAX_TEXT, DECISION_INVALID)
    provenance = raw["provenance"]
    if not isinstance(provenance, dict):
        raise _invalid(DECISION_INVALID)
    try:
        provenance = json.loads(canonical_json(provenance))
    except (TypeError, ValueError):
        raise _invalid(DECISION_INVALID)
    if "reason" in raw and raw["reason"] is not None:
        reason = _clean_text(raw["reason"], 96, DECISION_INVALID)
        provenance = {**provenance, "reason": reason}
    return GateDecision(
        decision_id=decision_id,
        verdict=verdict,
        text=text,
        provenance=provenance,
        provenance_sha256=text_digest(provenance),
    )


def evaluate_gate_decision(raw: object, index: int = 0) -> GateDecision:
    """Normalize one gate graph, gate envelope or explicit gate decision."""

    if not isinstance(raw, dict):
        raise _invalid(GATE_INPUT_INVALID)
    gate = _judgment_gate()
    if "verdict" in raw:
        return _from_explicit(raw)
    schema = raw.get("schema")
    if schema == gate.GRAPH_SCHEMA:
        return _from_graph(raw)
    if schema == gate.INPUT_SCHEMA:
        try:
            graph = gate.build_claim_provenance_graph(raw)
        except gate.ProvenanceRefusal as error:
            return _from_refusal(raw, index, error)
        return _from_graph(graph)
    raise _invalid(GATE_INPUT_INVALID)


def _one_line(value: str) -> str:
    return "".join(
        ch if 32 <= ord(ch) < 127 or ord(ch) >= 160 else " " for ch in value
    ).strip()


def _display(value: str, limit: int = MAX_DISPLAY) -> str:
    clean = _one_line(value)
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1] + "…"


def _exclusion(reason: str, item: object) -> dict:
    record = {"reason": reason, "origin": "executive_view"}
    if isinstance(item, dict):
        memory_id = item.get("memory_id")
        project = item.get("project")
        if isinstance(memory_id, str):
            record["memory_id"] = memory_id[:128]
        if isinstance(project, str):
            record["project"] = project[:128]
    return record


def _admit_memory(item: object, expected_project: str, query_id: str, view: str,
                  rejected_ids: frozenset) -> tuple:
    if not isinstance(item, dict):
        return None, _exclusion(_MEMORY_PROVENANCE_INVALID, item)
    project = item.get("project")
    if not isinstance(project, str) or not project or project != expected_project:
        return None, _exclusion(_UNSCOPED_MEMORY_RECALL, item)
    decision_id = item.get("decision_id")
    if decision_id is not None:
        if not isinstance(decision_id, str) or not decision_id:
            return None, _exclusion(_MEMORY_PROVENANCE_INVALID, item)
        if decision_id in rejected_ids:
            return None, _exclusion(_REJECTED_DECISION_MEMORY, item)
    permission = item.get("permission")
    if permission != "granted":
        return None, _exclusion(_MEMORY_PROVENANCE_INVALID, item)
    memory_id = item.get("memory_id")
    source_id = item.get("source_id")
    source_version = item.get("source_version")
    source_digest = item.get("source_digest")
    timestamp = item.get("timestamp")
    observed_at = item.get("observed_at")
    text = item.get("text")
    reason = item.get("reason")
    if (
        not isinstance(memory_id, str)
        or not memory_id
        or len(memory_id) > 128
        or not isinstance(source_id, str)
        or not source_id
        or len(source_id) > 256
        or not isinstance(source_version, str)
        or _HEX40.fullmatch(source_version) is None
        or not isinstance(source_digest, str)
        or _HEX64.fullmatch(source_digest) is None
        or type(timestamp) is not int
        or timestamp < 0
        or not isinstance(observed_at, str)
        or not observed_at
        or not isinstance(text, str)
        or not isinstance(reason, str)
        or not reason
    ):
        return None, _exclusion(_MEMORY_PROVENANCE_INVALID, item)
    relevance = item.get("relevance_score")
    if (
        type(relevance) not in (int, float)
        or (isinstance(relevance, float) and not math.isfinite(relevance))
    ):
        return None, _exclusion(_MEMORY_PROVENANCE_INVALID, item)
    provenance = {
        "source": "memory_recall_scope",
        "query_id": query_id,
        "view": view,
        "memory_id": memory_id,
        "project": project,
        "source_id": source_id,
        "source_version": source_version,
        "source_digest": source_digest,
        "timestamp": timestamp,
        "observed_at": observed_at,
        "reason": reason,
        "permission": permission,
        "current": bool(item.get("current")),
        "current_answer_eligible": bool(item.get("current_answer_eligible")),
        "requested_archive_view": bool(item.get("requested_archive_view")),
        "term_hits": item.get("term_hits"),
        "relevance_score": relevance,
        "decision_id": decision_id,
    }
    entry = MemoryEntry(
        memory_id=memory_id,
        project=project,
        source_id=source_id,
        source_version=source_version,
        source_digest=source_digest,
        timestamp=timestamp,
        observed_at=observed_at,
        text=text,
        reason=reason,
        provenance=provenance,
    )
    return entry, None


def _recall(recall_or_memories: object, query: object) -> tuple:
    """Return (expected_project, query_id, view, items, excluded)."""

    scope = _memory_scope()
    if not isinstance(query, dict):
        raise _invalid(QUERY_INVALID)
    try:
        parsed = scope.parse_query(query)
        query_id = scope.query_identity(query)
        expected_project = parsed["project"]
    except scope.Unknown:
        raise _invalid(QUERY_INVALID)

    if isinstance(recall_or_memories, dict) and "items" in recall_or_memories:
        result = recall_or_memories
        if (
            not isinstance(result.get("query_id"), str)
            or not isinstance(result.get("items"), list)
            or not isinstance(result.get("excluded", []), list)
        ):
            raise _invalid(RECALL_RESULT_INVALID)
        result_view = result.get("view")
        if not isinstance(result_view, str):
            raise _invalid(RECALL_RESULT_INVALID)
        if result["query_id"] != query_id:
            excluded = [
                _exclusion(_UNSCOPED_RECALL_RESULT, item) for item in result["items"]
            ]
            for item in result.get("excluded", []):
                if isinstance(item, dict):
                    excluded.append(
                        {"reason": item.get("reason") or "RECALL_EXCLUDED",
                         "origin": "recall_scope"}
                    )
            return expected_project, query_id, result_view, [], excluded
    else:
        if not isinstance(recall_or_memories, (list, tuple)):
            raise _invalid(RECALL_RESULT_INVALID)
        try:
            result = scope.recall(recall_or_memories, query)
        except scope.Unknown:
            raise _invalid(QUERY_INVALID)
        # recall() returns normalized items without caller extensions; keep the
        # optional decision_id link solely in a private copy for rejection checks.
        links = {}
        for descriptor in recall_or_memories:
            if isinstance(descriptor, dict):
                memory_id = descriptor.get("memory_id")
                link = descriptor.get("decision_id")
                if isinstance(memory_id, str) and link is not None:
                    links.setdefault(memory_id, link)
        if links:
            adjusted = []
            for item in result["items"]:
                if (isinstance(item, dict) and item.get("memory_id") in links
                        and "decision_id" not in item):
                    copied = dict(item)
                    copied["decision_id"] = links[item["memory_id"]]
                    adjusted.append(copied)
                else:
                    adjusted.append(item)
            result = {**result, "items": adjusted}

    items = result["items"]
    if len(items) > MAX_MEMORIES:
        raise _invalid(RECALL_RESULT_INVALID)
    excluded = []
    for item in result.get("excluded", []):
        if isinstance(item, dict):
            excluded.append(
                {"reason": item.get("reason") or "RECALL_EXCLUDED",
                 "origin": "recall_scope"}
            )
    return expected_project, query_id, result["view"], list(items), excluded


def build_executive_synthesis(
    gate_decisions: object,
    recall_or_memories: object,
    query: object,
) -> ExecutiveSynthesisView:
    """Build the deterministic executive synthesis view.

    ``gate_decisions`` is a list of v28 gate graphs, raw gate envelopes or
    explicit decision dicts.  ``recall_or_memories`` is either a list of
    memory descriptors (recalled through ``memory_recall_scope.recall``) or a
    precomputed recall result validated against ``query``.
    """

    if not isinstance(gate_decisions, (list, tuple)):
        raise _invalid(INPUT_INVALID)
    if len(gate_decisions) > MAX_DECISIONS:
        raise _invalid(INPUT_INVALID)

    expected_project, query_id, recall_view, raw_items, excluded = _recall(
        recall_or_memories, query
    )

    decisions = [
        evaluate_gate_decision(raw, index)
        for index, raw in enumerate(gate_decisions)
    ]
    accepted = tuple(sorted(
        (d for d in decisions if d.verdict == ACCEPT),
        key=lambda d: d.decision_id,
    ))
    abstained = tuple(sorted(
        (d for d in decisions if d.verdict == ABSTAIN),
        key=lambda d: d.decision_id,
    ))
    rejected = tuple(sorted(
        (d for d in decisions if d.verdict == REJECT),
        key=lambda d: d.decision_id,
    ))
    rejected_ids = frozenset(d.decision_id for d in rejected)

    admitted = []
    for item in raw_items:
        entry, refusal = _admit_memory(
            item, expected_project, query_id, recall_view, rejected_ids
        )
        if refusal is not None:
            excluded.append(refusal)
        else:
            admitted.append(entry)
    admitted.sort(
        key=lambda m: (
            -float(m.provenance["relevance_score"]),
            -m.timestamp,
            m.memory_id,
        )
    )

    counters = {
        ACCEPT: len(accepted),
        ABSTAIN: len(abstained),
        REJECT: len(rejected),
    }

    lines = [
        f"Synthèse exécutive M05 · portée {expected_project}",
        "Décisions · "
        f"acceptées {counters[ACCEPT]} · abstentions {counters[ABSTAIN]} · "
        f"rejetées {counters[REJECT]}",
        "Acceptées:",
    ]
    if not accepted:
        lines.append("  aucune")
    for decision in accepted:
        lines.append(f"  {decision.decision_id} · {_display(decision.text)}")
    lines.append("Abstentions:")
    if not abstained:
        lines.append("  aucune")
    for decision in abstained:
        lines.append(f"  {decision.decision_id} · {_display(decision.text)}")
    lines.append("Rejetées (non promues):")
    if not rejected:
        lines.append("  aucune")
    for decision in rejected:
        lines.append(
            f"  {decision.decision_id} · rejetée · {_display(decision.text)}"
        )
    lines.append(f"Mémoires rappelées (portée {expected_project}):")
    if not admitted:
        lines.append("  aucune")
    for memory in admitted:
        lines.append(
            f"  {memory.memory_id} · {_display(memory.text)} · "
            f"source {memory.source_id} · version {memory.source_version} · "
            f"digest {memory.source_digest} · raison {memory.reason}"
        )
    lines.append(f"Mémoires exclues: {len(excluded)}")

    return ExecutiveSynthesisView(
        project=expected_project,
        query_id=query_id,
        accepted=accepted,
        abstained=abstained,
        rejected=rejected,
        memories=tuple(admitted),
        excluded_memories=tuple(excluded),
        counters=counters,
        text="\n".join(lines),
    )


# Short integration aliases; same strict builder and canonical form.
synthesize = build_executive_synthesis
build_view = build_executive_synthesis


__all__ = [
    "ABSTAIN",
    "ACCEPT",
    "DECISION_INVALID",
    "ExecutiveSynthesisView",
    "GATE_INPUT_INVALID",
    "GateDecision",
    "INPUT_INVALID",
    "MAX_DECISIONS",
    "MAX_MEMORIES",
    "MAX_TEXT",
    "MemoryEntry",
    "QUERY_INVALID",
    "RECALL_RESULT_INVALID",
    "REJECT",
    "Refusal",
    "SCHEMA",
    "VERDICTS",
    "build_executive_synthesis",
    "build_view",
    "canonical_json",
    "evaluate_gate_decision",
    "synthesize",
    "text_digest",
]
