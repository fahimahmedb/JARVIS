"""M05 V27 bridge -- executive synthesis gated by judgment and budget frontier.

The bridge wires the three DEV candidates named by the criterion together:

* a compact **judgment gate verdict envelope** derived from the M02
  ``v28_w7_judgment_gate`` output: ``decision`` is copied verbatim from the
  provenance graph vocabulary (``COMPLETE`` / ``PARTIAL`` / ``UNKNOWN``),
  ``graph_sha256`` is the graph digest and ``verdict`` is the gate's render
  decision (``APPROVE`` / ``ABSTAIN`` / ``REJECT``);
* the **context budget frontier report** produced by the M01
  ``v27_context_budget_frontier`` evaluator (schema
  ``jarvis.m01.context_budget_frontier/1``: ceilings, ranked ``frontier``,
  ``frontier_sha256``);
* the **executive synthesis view** of M05 ``v27_executive_synthesis_view``,
  which does the actual snapshot rendering.

Ordering (nominal acceptance 1): ``render_synthesis`` admits the gate verdict,
then admits the budget frontier limits, and only then projects the view.  A
view is never produced unless both inputs passed admission first.

Deterministic provenance (nominal acceptance 2): the result carries a
``provenance`` block with canonical-SHA-256 digests of the gate envelope, of
the complete frontier report, of the M01 ``frontier_sha256`` and a closing
``bridge_sha256`` over the whole block.  Equal inputs give byte-identical
output regardless of mapping key order; inputs are never mutated.

Negative acceptance 3 -- never render on ``ABSTAIN``/``REJECT``: those verdicts
raise ``GATE_VERDICT_ABSTAIN`` / ``GATE_VERDICT_REJECT``; any verdict outside
the admitted vocabulary is refused with ``GATE_VERDICT_NOT_ADMITTED`` (fail
closed).  An ``UNKNOWN`` provenance decision cannot attest an approved verdict
and is refused with ``GATE_PROVENANCE_UNATTESTED``.

Negative acceptance 4 -- fail closed on an unavailable frontier: absent,
non-mapping, wrong schema, no admissible point, empty ranked frontier, broken
digest, unreadable or unexpected ceilings all raise
``FRONTIER_UNAVAILABLE``; nothing is rendered.

Refusal precedence, first match reported: ``INPUT_INVALID`` (gate envelope
shape), then the gate verdict codes, then ``FRONTIER_UNAVAILABLE``, then
``SYNTHESIS_REFUSED`` (the view's own snapshot refusal, with the view reason
as detail).

Scope: isolated M05 DEV candidate for PRODUCT:F09/F10.  Pure standard library,
no I/O, network, wall clock, randomness, model call, authority grant or
production mutation.  A rendered synthesis is evidence metadata, not a product
qualification.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

try:
    import v27_executive_synthesis_view as _view
except ModuleNotFoundError:  # direct file import: locate the sibling module
    _sibling_dir = str(Path(__file__).resolve().parent)
    if _sibling_dir not in sys.path:
        sys.path.insert(0, _sibling_dir)
    import v27_executive_synthesis_view as _view

SCHEMA = "V27-M05-SYNTHESIS-JUDGMENT-BUDGET-BRIDGE/1"
VIEW_SCHEMA = "V27-M05-EXECUTIVE-SYNTHESIS-VIEW/1"
# Verbatim from M01 v27_context_budget_frontier.SCHEMA.
FRONTIER_SCHEMA = "jarvis.m01.context_budget_frontier/1"
FRONTIER_STATUS_ADMISSIBLE = "ADMISSIBLE"

# Verbatim from M02 v28_w7_judgment_gate graph ``decision`` vocabulary.
GATE_DECISION_COMPLETE = "COMPLETE"
GATE_DECISION_PARTIAL = "PARTIAL"
GATE_DECISION_UNKNOWN = "UNKNOWN"
GATE_DECISIONS = (GATE_DECISION_COMPLETE, GATE_DECISION_PARTIAL, GATE_DECISION_UNKNOWN)

VERDICT_APPROVE = "APPROVE"
VERDICT_ABSTAIN = "ABSTAIN"
VERDICT_REJECT = "REJECT"
ADMITTED_VERDICTS = (VERDICT_APPROVE, VERDICT_ABSTAIN, VERDICT_REJECT)
RENDERABLE_VERDICTS = frozenset({VERDICT_APPROVE})

INPUT_INVALID = "INPUT_INVALID"
GATE_VERDICT_ABSTAIN = "GATE_VERDICT_ABSTAIN"
GATE_VERDICT_REJECT = "GATE_VERDICT_REJECT"
GATE_VERDICT_NOT_ADMITTED = "GATE_VERDICT_NOT_ADMITTED"
GATE_PROVENANCE_UNATTESTED = "GATE_PROVENANCE_UNATTESTED"
FRONTIER_UNAVAILABLE = "FRONTIER_UNAVAILABLE"
SYNTHESIS_REFUSED = "SYNTHESIS_REFUSED"
REASONS = (
    INPUT_INVALID,
    GATE_VERDICT_ABSTAIN,
    GATE_VERDICT_REJECT,
    GATE_VERDICT_NOT_ADMITTED,
    GATE_PROVENANCE_UNATTESTED,
    FRONTIER_UNAVAILABLE,
    SYNTHESIS_REFUSED,
)

GATE_KEYS = frozenset({"verdict", "decision", "graph_sha256"})
CEILING_KEYS = frozenset(
    {"ram_ceiling_mib", "min_memory_headroom_mib", "max_latency_ms"}
)
SELECTED_POINT_KEYS = (
    "config_id",
    "rank",
    "quality_score",
    "peak_ram_mib",
    "latency_ms",
    "memory_headroom_mib",
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
_CONFIG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")


class BridgeRefusal(Exception):
    """Fail-closed admission error with a machine-readable reason and detail."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(reason if not detail else f"{reason}: {detail}")


def canonical_json(value: object) -> str:
    """Canonical JSON: sorted keys, compact separators, no NaN."""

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


def _finite_number(value: object, *, positive: bool = False) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    if positive:
        return number if number > 0 else None
    return number if number >= 0 else None


def _admit_gate(gate: object) -> dict:
    """Validate the verdict envelope; return its normalized provenance part."""

    def refuse(reason: str, detail: str) -> BridgeRefusal:
        return BridgeRefusal(reason, detail)

    if not isinstance(gate, Mapping):
        raise refuse(INPUT_INVALID, "gate verdict must be a mapping")
    missing = sorted(GATE_KEYS - set(gate))
    if missing:
        raise refuse(INPUT_INVALID, f"gate verdict missing keys {missing}")
    unexpected = [key for key in gate if key not in GATE_KEYS]
    if unexpected:
        raise refuse(
            INPUT_INVALID, f"gate verdict unexpected keys {[repr(k) for k in unexpected]}"
        )

    verdict = gate["verdict"]
    if not isinstance(verdict, str):
        raise refuse(INPUT_INVALID, "gate verdict.verdict must be a string")
    if verdict not in ADMITTED_VERDICTS:
        raise refuse(GATE_VERDICT_NOT_ADMITTED, f"verdict {verdict!r} not admitted")
    if verdict == VERDICT_ABSTAIN:
        raise refuse(GATE_VERDICT_ABSTAIN, "judgment gate abstained; no synthesis")
    if verdict == VERDICT_REJECT:
        raise refuse(GATE_VERDICT_REJECT, "judgment gate rejected; no synthesis")

    decision = gate["decision"]
    if not isinstance(decision, str) or decision not in GATE_DECISIONS:
        raise refuse(INPUT_INVALID, "gate verdict.decision not in graph vocabulary")
    if decision == GATE_DECISION_UNKNOWN:
        raise refuse(
            GATE_PROVENANCE_UNATTESTED,
            "APPROVE cannot attest an UNKNOWN provenance decision",
        )

    graph_sha256 = gate["graph_sha256"]
    if not isinstance(graph_sha256, str) or _SHA256.fullmatch(graph_sha256) is None:
        raise refuse(INPUT_INVALID, "gate verdict.graph_sha256 must be 64 lowercase hex")

    try:
        verdict_sha256 = provenance_digest(dict(gate))
    except (TypeError, ValueError) as error:
        raise refuse(INPUT_INVALID, f"gate verdict not canonicalizable: {error}") from error

    return {
        "verdict": verdict,
        "decision": decision,
        "graph_sha256": graph_sha256,
        "verdict_sha256": verdict_sha256,
    }


def _admit_frontier(frontier: object) -> dict:
    """Validate the frontier report; return its normalized limits part.

    Every failure raises ``FRONTIER_UNAVAILABLE``: an unusable frontier is
    never treated as "no limit" and never lets rendering proceed.
    """

    def unavailable(detail: str) -> BridgeRefusal:
        return BridgeRefusal(FRONTIER_UNAVAILABLE, detail)

    if frontier is None:
        raise unavailable("context budget frontier report is absent")
    if not isinstance(frontier, Mapping):
        raise unavailable(
            f"context budget frontier must be a mapping, got {type(frontier).__name__}"
        )
    if frontier.get("schema") != FRONTIER_SCHEMA:
        raise unavailable("frontier schema mismatch")
    status = frontier.get("status")
    if status != FRONTIER_STATUS_ADMISSIBLE:
        raise unavailable(f"frontier status {status!r} is not admissible")

    report_sha256 = frontier.get("frontier_sha256")
    if not isinstance(report_sha256, str) or _SHA256.fullmatch(report_sha256) is None:
        raise unavailable("frontier_sha256 must be 64 lowercase hex")

    points = frontier.get("frontier")
    if not isinstance(points, list) or not points:
        raise unavailable("ranked frontier is empty or unreadable")
    first = points[0]
    if not isinstance(first, Mapping):
        raise unavailable("ranked frontier head is not a mapping")
    rank = first.get("rank")
    if isinstance(rank, bool) or not isinstance(rank, int) or rank != 1:
        raise unavailable("ranked frontier head is not rank 1")
    config_id = first.get("config_id")
    if not isinstance(config_id, str) or _CONFIG_ID.fullmatch(config_id) is None:
        raise unavailable("ranked frontier head has no admissible config_id")

    ceilings = frontier.get("ceilings")
    if not isinstance(ceilings, Mapping) or set(ceilings) != set(CEILING_KEYS):
        raise unavailable("frontier ceilings missing, unexpected or unreadable")
    if _finite_number(ceilings["ram_ceiling_mib"], positive=True) is None:
        raise unavailable("ram_ceiling_mib must be a positive finite number")
    if _finite_number(ceilings["min_memory_headroom_mib"]) is None:
        raise unavailable("min_memory_headroom_mib must be a non-negative finite number")
    latency = ceilings["max_latency_ms"]
    if latency is not None and _finite_number(latency) is None:
        raise unavailable("max_latency_ms must be None or a non-negative finite number")

    try:
        report_digest = provenance_digest(dict(frontier))
    except (TypeError, ValueError) as error:
        raise unavailable(f"frontier report not canonicalizable: {error}") from error

    return {
        "schema": frontier["schema"],
        "status": status,
        "frontier_sha256": report_sha256,
        "ceilings": dict(ceilings),
        "selected": {key: first.get(key) for key in SELECTED_POINT_KEYS},
        "frontier_points": len(points),
        "report_sha256": report_digest,
    }


def _build_provenance(gate_part: dict, frontier_part: dict) -> dict:
    block = {
        "schema": SCHEMA,
        "view_schema": VIEW_SCHEMA,
        "gate": dict(gate_part),
        "frontier": dict(frontier_part),
    }
    return {**block, "bridge_sha256": provenance_digest(block)}


def _header_lines(gate_part: dict, frontier_part: dict) -> list[str]:
    ceilings = frontier_part["ceilings"]
    latency = ceilings["max_latency_ms"]
    latency_text = "sans plafond" if latency is None else f"{latency} ms"
    selected = frontier_part["selected"]
    return [
        f"Synthèse dirigeant sous gate de jugement · verdict {gate_part['verdict']} · "
        f"décision {gate_part['decision']}",
        f"Provenance verdict · verdict_sha256 {gate_part['verdict_sha256']} · "
        f"graph_sha256 {gate_part['graph_sha256']}",
        f"Limite de budget contexte · plafond RAM {ceilings['ram_ceiling_mib']} MiB · "
        f"marge minimale {ceilings['min_memory_headroom_mib']} MiB · "
        f"latence max {latency_text} · point retenu {selected['config_id']} "
        f"(rang {selected['rank']})",
        f"Provenance budget · frontier_sha256 {frontier_part['frontier_sha256']} · "
        f"rapport {frontier_part['report_sha256']}",
    ]


@dataclass(frozen=True)
class Synthesis:
    """A gated executive synthesis: rendered view plus deterministic provenance."""

    snapshot_id: str
    verdict: str
    decision: str
    provenance: dict
    view: Any
    text: str

    def render(self) -> str:
        return self.text

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "snapshot_id": self.snapshot_id,
            "verdict": self.verdict,
            "decision": self.decision,
            "provenance": dict(self.provenance),
            "view": self.view.to_dict(),
            "text": self.text,
        }


def render_synthesis(
    gate: object,
    frontier: object,
    snapshot: object,
    now: object,
    freshness_seconds: int | None = None,
) -> Synthesis:
    """Render the executive view only after gate and frontier admission.

    Order of admission: judgment gate verdict, then context budget frontier
    limits, then the snapshot projection itself.  ``ABSTAIN``/``REJECT``
    verdicts and an unavailable frontier raise :class:`BridgeRefusal` and no
    view is produced.  Inputs are never mutated; equal inputs render
    byte-identically.
    """

    gate_part = _admit_gate(gate)
    frontier_part = _admit_frontier(frontier)

    try:
        view = _view.project(snapshot, now, freshness_seconds)
    except _view.Refusal as error:
        raise BridgeRefusal(SYNTHESIS_REFUSED, error.reason) from error

    provenance = _build_provenance(gate_part, frontier_part)
    lines = _header_lines(gate_part, frontier_part)
    lines.extend(view.text.split("\n"))
    lines.append(
        f"Empreinte bridge · {SCHEMA} · bridge_sha256 {provenance['bridge_sha256']}"
    )
    return Synthesis(
        snapshot_id=view.snapshot_id,
        verdict=gate_part["verdict"],
        decision=gate_part["decision"],
        provenance=provenance,
        view=view,
        text="\n".join(lines),
    )


# Short integration aliases; all use the same admission order and provenance.
synthesize = render_synthesis
bridge = render_synthesis


__all__ = [
    "ADMITTED_VERDICTS",
    "CEILING_KEYS",
    "FRONTIER_SCHEMA",
    "FRONTIER_UNAVAILABLE",
    "GATE_DECISIONS",
    "GATE_KEYS",
    "GATE_PROVENANCE_UNATTESTED",
    "GATE_VERDICT_ABSTAIN",
    "GATE_VERDICT_NOT_ADMITTED",
    "GATE_VERDICT_REJECT",
    "INPUT_INVALID",
    "REASONS",
    "RENDERABLE_VERDICTS",
    "SCHEMA",
    "SYNTHESIS_REFUSED",
    "VERDICT_ABSTAIN",
    "VERDICT_APPROVE",
    "VERDICT_REJECT",
    "VIEW_SCHEMA",
    "BridgeRefusal",
    "Synthesis",
    "bridge",
    "canonical_json",
    "provenance_digest",
    "render_synthesis",
    "synthesize",
]
