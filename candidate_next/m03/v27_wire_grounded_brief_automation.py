"""V27 M03 — fail-closed wiring of a grounded brief through recall, gate, runner.

PRODUCT:F03 integration layer for the non-AI automation path. One brief is
executed only after two independent read-only admissions, always in this
order and always before any side-effect proposal reaches the runner:

1. ``memory_recall_scope.recall`` (candidate_next/m03/preflight1) grounds the
   brief in authorized in-scope memories. Zero usable memories, unknown
   metadata or any returned item outside the brief project blocks the whole
   run with an explicit denial reason. The result is also cross-checked
   against the brief itself: its ``query_id``/``view`` must equal the
   identity recomputed from the brief query with the real recall module, and
   every kept item must carry the explicit booleans the real module sets
   (``current_answer_eligible`` True, ``requested_archive_view`` False), so a
   forged result that omits or fakes eligibility cannot pass. Every kept item
    must also be a dict, and the whole result must survive the audit summary
    and the scope checks without raising: anything that cannot be processed
    fail-closes as ``RECALL_RESULT_INVALID``, so a forged payload (non-dict
    item, hostile mapping, unsummable exclusion reason) yields an explicit
    audited denial and can never escape as an unhandled exception.
2. ``v28_w7_judgment_gate.build_claim_provenance_graph``
   (candidate_next/m02/v28_w7_judgment_gate) must answer ``COMPLETE``. Any
   provenance refusal, a ``PARTIAL``/``UNKNOWN`` verdict or a malformed graph
   blocks the whole run: the runner is never invoked, so no executable action
   can be emitted. The graph is treated as untrusted too: its self-digest is
   recomputed, its decision is recomputed from the claims (so a hand-made
   ``COMPLETE`` over empty or unattested claims is refused), its project and
   base_sha must match the brief and the gate request it was built from, and
   ``truth_status``/``authority_granted`` must stay at the gate's fixed
   fail-closed values. Finally the graph is fully bound to the brief: the
   real gate module rebuilds the canonical graph from this brief's own
   ``gate_request`` and both graph digests must be identical, so an
   auto-coherent ``COMPLETE`` built from different claims or pins is
   refused even when its project and base_sha match.
3. Only when both admissions pass, the batch is dispatched to
   ``v27_non_ai_automation_runner.AutomationRunner`` (allowlisting,
   idempotency and STOP semantics stay entirely delegated to it).

Every returned audit record preserves the recalled scope summary
(query_id, view, per-item project/source pins/reasons, exclusion reasons)
and the judgment-gate verdict (decision, graph digest, attested counts)
alongside the runner report, so a blocked run still shows exactly which
admission denied it and why.

Local isolated DEV wiring only: pure stdlib over caller-supplied in-memory
data, no network, storage, shell, clock, randomness, model call, authority
grant or production mutation. This is not a product qualification.

Stable audit statuses: executed, dry_run, runner_partial, no_action_executed,
blocked_recall, blocked_gate, blocked_runner.
Stable denial tokens: RECALL_REFUSED, RECALL_UNKNOWN_METADATA,
RECALL_SCOPE_MISMATCH, RECALL_OUT_OF_SCOPE, GATE_REFUSED,
GATE_DENIED_PARTIAL, GATE_DENIED_UNKNOWN, RUNNER_REFUSED. Stable denial
details: RECALL_RESULT_INVALID, RECALL_RESULT_MISMATCH,
RECALL_MODULE_MISSING, RECALL_QUERY_ID_MISMATCH, RECALL_VIEW_MISMATCH,
GATE_RESULT_INVALID,
GATE_MODULE_MISSING, GATE_DIGEST_UNCOMPUTABLE, GATE_DIGEST_MISMATCH,
GATE_DECISION_MISMATCH, GATE_FOREIGN_PROJECT, GATE_REQUEST_MISMATCH,
GATE_REQUEST_GRAPH_MISMATCH, GATE_REQUEST_REBUILD_PANIC (plus the real
gate's own refusal code when rebuilding from the brief's request fails).
Brief refusal codes: BRIEF_INVALID, BRIEF_FIELDS_MISSING,
BRIEF_KEYS_UNEXPECTED, BRIEF_ID_INVALID, BRIEF_PROJECT_INVALID,
BRIEF_MEMORIES_INVALID, BRIEF_QUERY_INVALID, BRIEF_GATE_REQUEST_INVALID,
BRIEF_TASKS_INVALID, BRIEF_DRY_RUN_INVALID, BRIEF_STOP_CHECK_INVALID.
Wiring construction codes: WIRING_DEPENDENCY_MISSING, WIRING_FN_INVALID,
WIRING_RUNNER_INVALID.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

_MODULE_DIR = Path(__file__).resolve().parent
for _dep_dir in (_MODULE_DIR, _MODULE_DIR / "preflight1",
                 _MODULE_DIR.parent / "m02"):
    _dep_path = str(_dep_dir)
    if _dep_path not in sys.path:
        sys.path.append(_dep_path)

from v27_non_ai_automation_runner import (  # noqa: E402
    AutomationRunner,
    RunnerError,
    STATUS_BLOCKED,
    STATUS_DRY_RUN,
    STATUS_EXECUTED,
    STATUS_FAILED,
)

try:
    import memory_recall_scope as recall_scope  # noqa: E402

    RecallError = recall_scope.Unknown
except ImportError:  # dependency absent: construction fails closed below
    recall_scope = None

    class RecallError(Exception):
        code = ""

GATE_GRAPH_SCHEMA = "JARVIS-M02-V28-W7-CLAIM-PROVENANCE-GRAPH/1"

try:
    import v28_w7_judgment_gate as judgment_gate  # noqa: E402

    GateError = judgment_gate.ProvenanceRefusal
    GATE_GRAPH_SCHEMA = judgment_gate.GRAPH_SCHEMA
except ImportError:  # dependency absent: construction fails closed below
    judgment_gate = None

    class GateError(Exception):
        code = ""
        path = ""

AUDIT_SCHEMA = "jarvis.m03.wired_grounded_brief_automation/1"

STATUS_BLOCKED_RECALL = "blocked_recall"
STATUS_BLOCKED_GATE = "blocked_gate"
STATUS_BLOCKED_RUNNER = "blocked_runner"
STATUS_NO_ACTION = "no_action_executed"
STATUS_RUNNER_PARTIAL = "runner_partial"

GATE_ATTESTED = "ATTESTED"
GATE_COMPLETE = "COMPLETE"
GATE_PARTIAL = "PARTIAL"
GATE_UNKNOWN = "UNKNOWN"
_GATE_DECISIONS = (GATE_COMPLETE, GATE_PARTIAL, GATE_UNKNOWN)

MAX_TASKS = 64

_BRIEF_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")

_BRIEF_REQUIRED = ("brief_id", "project", "memories", "query",
                   "gate_request", "tasks")
_BRIEF_KEYS = frozenset(_BRIEF_REQUIRED) | {"dry_run", "stop_check"}

_RECALL_ITEM_FIELDS = ("memory_id", "project", "source_id", "source_version",
                       "reason", "permission", "current_answer_eligible",
                       "requested_archive_view")

LIMITS = (
    "Local DEV wiring only: no product qualification is implied.",
    "No network, storage, shell, clock, model call or production mutation.",
    "Recall scope and judgment gate are consulted before any runner call.",
    "A blocked run never emits an executable action and keeps its reasons.",
    "The audit record preserves the recalled scope and the gate verdict.",
)


class WiringError(Exception):
    """Raised for malformed brief envelopes with a stable code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def canonical_json(obj):
    """Strict canonical JSON (sorted keys, compact, no NaN) for digests."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def audit_digest(audit):
    """SHA-256 of the canonical audit rendering."""
    return hashlib.sha256(canonical_json(audit).encode("utf-8")).hexdigest()


def _blank_audit(brief_id, project):
    return {"schema": AUDIT_SCHEMA, "brief_id": brief_id, "project": project,
            "status": None, "denial_reason": None, "denial_detail": None,
            "denial_exclusions": [], "recall": None, "gate": None,
            "runner": None, "executable_actions": [],
            "executable_action_emitted": False, "limits": list(LIMITS)}


def _set_denial(audit, reason, detail="", exclusions=None):
    audit["denial_reason"] = reason
    audit["denial_detail"] = detail
    audit["denial_exclusions"] = list(exclusions or [])


def _exclusion_rows(result):
    """Compact, explicit exclusion rows: reason + identity when known."""
    rows = []
    for entry in result["excluded"]:
        memory_id = None
        if isinstance(entry, dict):
            descriptor = entry.get("descriptor")
            if isinstance(descriptor, dict):
                candidate = descriptor.get("memory_id")
                if isinstance(candidate, str):
                    memory_id = candidate
        reason = entry.get("reason") if isinstance(entry, dict) else None
        rows.append({"reason": reason, "memory_id": memory_id})
    return rows


def _valid_recall_shape(result):
    if not isinstance(result, dict):
        return False
    if not isinstance(result.get("query_id"), str) or \
            not isinstance(result.get("view"), str):
        return False
    if not isinstance(result.get("items"), list) or \
            not isinstance(result.get("excluded"), list):
        return False
    # A recall result is untrusted input: every kept item must at least be a
    # dict before any scope check or audit summary touches it, so a forged
    # non-dict item can never surface later as an unhandled AttributeError.
    if any(not isinstance(item, dict) for item in result["items"]):
        return False
    if type(result.get("returned")) is not int or \
            type(result.get("unknown")) is not int:
        return False
    return result["returned"] >= 0 and result["unknown"] >= 0


def _recall_section(result):
    """Compact audit summary of the recalled scope (no memory body text)."""
    return {"query_id": result["query_id"], "view": result["view"],
            "returned": result["returned"], "unknown": result["unknown"],
            "items": [{field: item.get(field)
                       for field in _RECALL_ITEM_FIELDS}
                      for item in result["items"]],
            "exclusion_reasons": sorted({row["reason"]
                                         for row in _exclusion_rows(result)
                                         if row["reason"]})}


def _expected_recall_binding(query):
    """Recompute the real recall module's (query_id, view) from the brief.

    Returns (binding, None) or (None, denial_detail): when the binding cannot
    be derived from the brief query with the real recall module, no returned
    identity can be trusted and the run fails closed.
    """
    if recall_scope is None:
        return None, "RECALL_MODULE_MISSING"
    try:
        parsed = recall_scope.parse_query(query)
    except Exception as exc:
        return None, str(getattr(exc, "code", "") or "RECALL_QUERY_INVALID")
    return (recall_scope.query_identity(query), parsed["mode"]), None


def _recall_item_in_scope(item, project):
    if not isinstance(item, dict):
        return False
    if item.get("project") != project or item.get("permission") != "granted":
        return False
    if not isinstance(item.get("memory_id"), str) or not item["memory_id"]:
        return False
    if not isinstance(item.get("source_version"), str):
        return False
    if not isinstance(item.get("reason"), str):
        return False
    # Only the real recall module sets these two flags, and a side-effect
    # wiring admits strictly current answers: a forged item that omits,
    # falsifies or only loosely types eligibility never passes (identity, not
    # truthiness, so "true"/1 are refused too).
    if item.get("current_answer_eligible") is not True:
        return False
    if item.get("requested_archive_view") is not False:
        return False
    return True


def _gate_section(graph):
    claims = graph["claims"]
    attested = sum(1 for claim in claims
                   if isinstance(claim, dict)
                   and claim.get("provenance_status") == GATE_ATTESTED)
    return {"decision": graph["decision"],
            "graph_sha256": graph["graph_sha256"],
            "truth_status": graph.get("truth_status"),
            "authority_granted": graph.get("authority_granted"),
            "claims_total": len(claims), "attested_claims": attested}


def _valid_gate_shape(graph):
    if not isinstance(graph, dict):
        return False
    if graph.get("schema") != GATE_GRAPH_SCHEMA:
        return False
    if graph.get("decision") not in _GATE_DECISIONS:
        return False
    if not isinstance(graph.get("claims"), list):
        return False
    if not isinstance(graph.get("graph_sha256"), str):
        return False
    if not isinstance(graph.get("project"), str) or \
            not isinstance(graph.get("base_sha"), str):
        return False
    # The gate must never hand authority to this wiring, may never declare a
    # factual truth verdict and may never claim external effects.
    if graph.get("authority_granted") is not False:
        return False
    if graph.get("truth_status") != GATE_UNKNOWN:
        return False
    return graph.get("external_effects") == "NONE"


def _gate_decision_of(claims):
    """Recompute the gate's decision from the graph's own claim statuses."""
    attested = sum(1 for claim in claims
                   if isinstance(claim, dict)
                   and claim.get("provenance_status") == GATE_ATTESTED)
    if not claims or attested == 0:
        return GATE_UNKNOWN
    if attested < len(claims):
        return GATE_PARTIAL
    return GATE_COMPLETE


def _runner_status(report, dry_run):
    counts = report.get("counts") if isinstance(report, dict) else None
    if not isinstance(counts, dict):
        return STATUS_RUNNER_PARTIAL
    if counts.get(STATUS_BLOCKED, 0) or counts.get(STATUS_FAILED, 0):
        return STATUS_RUNNER_PARTIAL
    if counts.get(STATUS_EXECUTED, 0):
        return STATUS_EXECUTED
    if dry_run and counts.get(STATUS_DRY_RUN, 0):
        return STATUS_DRY_RUN
    return STATUS_NO_ACTION


def _executable_actions(report):
    actions = []
    results = report.get("results") if isinstance(report, dict) else None
    if not isinstance(results, list):
        return actions
    for res in results:
        if isinstance(res, dict) and res.get("status") == STATUS_EXECUTED:
            actions.append({"handler": res.get("handler"),
                            "idempotency_key": res.get("idempotency_key"),
                            "result": res.get("result")})
    return actions


class GroundedBriefAutomation:
    """recall -> judgment gate -> automation runner, fail-closed at each hop.

    ``recall_fn``, ``gate_fn`` and ``runner`` default to the real repository
    modules and are injectable only for tests: the default path is the real
    integration. A denied admission short-circuits: later components are
    never invoked and the runner can therefore not emit any action.
    """

    def __init__(self, recall_fn=None, gate_fn=None, runner=None):
        if recall_fn is None:
            if recall_scope is None:
                raise WiringError("WIRING_DEPENDENCY_MISSING")
            recall_fn = recall_scope.recall
        if gate_fn is None:
            if judgment_gate is None:
                raise WiringError("WIRING_DEPENDENCY_MISSING")
            gate_fn = judgment_gate.build_claim_provenance_graph
        if not callable(recall_fn) or not callable(gate_fn):
            raise WiringError("WIRING_FN_INVALID")
        if runner is None:
            runner = AutomationRunner()
        elif not callable(getattr(runner, "run", None)):
            raise WiringError("WIRING_RUNNER_INVALID")
        self._recall_fn = recall_fn
        self._gate_fn = gate_fn
        self._runner = runner

    @property
    def runner(self):
        return self._runner

    # -- stages ------------------------------------------------------------

    def _run_recall(self, brief):
        """Return (recall_section_or_None, denial_or_None).

        Fail-closed on every path: a refused or panicking recall, and any
        forged result whose items cannot be scope-checked or summarized
        without raising (e.g. a hostile dict whose ``get`` blows up), produce
        an explicit audited denial instead of an escaping exception.
        """
        try:
            result = self._recall_fn(brief["memories"], brief["query"])
        except RecallError as exc:
            return None, ("RECALL_REFUSED", getattr(exc, "code", ""), [])
        except Exception as exc:
            return None, ("RECALL_REFUSED",
                          "RECALL_PANIC_" + type(exc).__name__, [])
        try:
            return self._inspect_recall(result, brief)
        except Exception:
            # Defense in depth: even if a forged result slips past the shape
            # check or breaks the audit summary, the run dies fail-closed
            # with an explicit denial and the runner is never invoked.
            return None, ("RECALL_REFUSED", "RECALL_RESULT_INVALID", [])

    @staticmethod
    def _inspect_recall(result, brief):
        """Scope-check one shape-valid recall result (may raise, guarded)."""
        if not _valid_recall_shape(result):
            return None, ("RECALL_REFUSED", "RECALL_RESULT_INVALID", [])
        if result["returned"] != len(result["items"]):
            return None, ("RECALL_REFUSED", "RECALL_RESULT_MISMATCH", [])
        binding, detail = _expected_recall_binding(brief["query"])
        if binding is None:
            return None, ("RECALL_REFUSED", detail, [])
        expected_query_id, expected_view = binding
        if result["query_id"] != expected_query_id:
            return (_recall_section(result),
                    ("RECALL_SCOPE_MISMATCH", "RECALL_QUERY_ID_MISMATCH",
                     _exclusion_rows(result)))
        if result["view"] != expected_view:
            return (_recall_section(result),
                    ("RECALL_SCOPE_MISMATCH", "RECALL_VIEW_MISMATCH",
                     _exclusion_rows(result)))
        if result["unknown"] > 0:
            return (_recall_section(result),
                    ("RECALL_UNKNOWN_METADATA", "", []))
        for item in result["items"]:
            if not _recall_item_in_scope(item, brief["project"]):
                return (_recall_section(result),
                        ("RECALL_SCOPE_MISMATCH", "",
                         _exclusion_rows(result)))
        if not result["items"]:
            return (_recall_section(result),
                    ("RECALL_OUT_OF_SCOPE", "", _exclusion_rows(result)))
        return _recall_section(result), None

    def _run_gate(self, brief):
        """Return (gate_section_or_None, denial_or_None)."""
        try:
            graph = self._gate_fn(brief["gate_request"])
        except GateError as exc:
            return None, ("GATE_REFUSED", getattr(exc, "code", ""), [])
        except Exception as exc:
            return None, ("GATE_REFUSED",
                          "GATE_PANIC_" + type(exc).__name__, [])
        if not _valid_gate_shape(graph):
            return None, ("GATE_REFUSED", "GATE_RESULT_INVALID", [])
        section = _gate_section(graph)
        if judgment_gate is None:
            # Without the real gate module the self-digest and the decision
            # cannot be re-derived, so nothing here can be trusted.
            return section, ("GATE_REFUSED", "GATE_MODULE_MISSING", [])
        try:
            recomputed = judgment_gate.graph_digest(graph)
        except Exception:
            return section, ("GATE_REFUSED", "GATE_DIGEST_UNCOMPUTABLE", [])
        if recomputed != graph["graph_sha256"]:
            return section, ("GATE_REFUSED", "GATE_DIGEST_MISMATCH", [])
        if graph["decision"] != _gate_decision_of(graph["claims"]):
            # A hand-made COMPLETE over empty or unattested claims dies here.
            return section, ("GATE_REFUSED", "GATE_DECISION_MISMATCH", [])
        request = brief["gate_request"]
        if graph["project"] != brief["project"]:
            return section, ("GATE_REFUSED", "GATE_FOREIGN_PROJECT", [])
        if request.get("project") != graph["project"] or \
                request.get("base_sha") != graph["base_sha"]:
            # The graph must have been built from this brief's own request.
            return section, ("GATE_REFUSED", "GATE_REQUEST_MISMATCH", [])
        try:
            # Full content binding: the real gate rebuilds the canonical
            # graph from this brief's request; the graph_digest covers every
            # field except the self-digest, so an identical digest proves the
            # returned graph is exactly the one this request produces. An
            # auto-coherent COMPLETE over other claims/pins dies here.
            rebuilt = judgment_gate.build_claim_provenance_graph(request)
        except GateError as exc:
            return section, ("GATE_REFUSED",
                             str(getattr(exc, "code", "")
                                 or "GATE_REQUEST_UNBUILDABLE"), [])
        except Exception:
            return section, ("GATE_REFUSED", "GATE_REQUEST_REBUILD_PANIC", [])
        if rebuilt["graph_sha256"] != graph["graph_sha256"]:
            return section, ("GATE_REFUSED", "GATE_REQUEST_GRAPH_MISMATCH",
                             [])
        if graph["decision"] == GATE_COMPLETE:
            return section, None
        if graph["decision"] == GATE_PARTIAL:
            return section, ("GATE_DENIED_PARTIAL", "", [])
        return section, ("GATE_DENIED_UNKNOWN", "", [])

    # -- entry point ---------------------------------------------------------

    def execute_brief(self, brief):
        """Run one grounded brief end to end and return its audit record."""
        brief = self._validate_brief(brief)
        audit = _blank_audit(brief["brief_id"], brief["project"])

        recall_section, denial = self._run_recall(brief)
        audit["recall"] = recall_section
        if denial:
            audit["status"] = STATUS_BLOCKED_RECALL
            _set_denial(audit, *denial)
            return audit

        gate_section, denial = self._run_gate(brief)
        audit["gate"] = gate_section
        if denial:
            audit["status"] = STATUS_BLOCKED_GATE
            _set_denial(audit, *denial)
            return audit

        try:
            report = self._runner.run(brief["tasks"],
                                      dry_run=brief["dry_run"],
                                      stop_check=brief["stop_check"])
        except RunnerError as exc:
            audit["status"] = STATUS_BLOCKED_RUNNER
            _set_denial(audit, "RUNNER_REFUSED", exc.code)
            return audit
        except Exception as exc:
            audit["status"] = STATUS_BLOCKED_RUNNER
            _set_denial(audit, "RUNNER_REFUSED",
                        "RUNNER_PANIC_" + type(exc).__name__)
            return audit

        audit["runner"] = report
        actions = _executable_actions(report)
        audit["executable_actions"] = actions
        audit["executable_action_emitted"] = bool(actions)
        audit["status"] = _runner_status(report, brief["dry_run"])
        return audit

    @staticmethod
    def _validate_brief(brief):
        if not isinstance(brief, dict):
            raise WiringError("BRIEF_INVALID")
        keys = set(brief)
        if any(name not in keys for name in _BRIEF_REQUIRED):
            raise WiringError("BRIEF_FIELDS_MISSING")
        if keys - _BRIEF_KEYS:
            raise WiringError("BRIEF_KEYS_UNEXPECTED")
        brief_id = brief["brief_id"]
        if not isinstance(brief_id, str) or \
                not _BRIEF_ID_RE.fullmatch(brief_id):
            raise WiringError("BRIEF_ID_INVALID")
        project = brief["project"]
        if not isinstance(project, str) or not _PROJECT_RE.fullmatch(project):
            raise WiringError("BRIEF_PROJECT_INVALID")
        if not isinstance(brief["memories"], list):
            raise WiringError("BRIEF_MEMORIES_INVALID")
        if not isinstance(brief["query"], dict):
            raise WiringError("BRIEF_QUERY_INVALID")
        if not isinstance(brief["gate_request"], dict):
            raise WiringError("BRIEF_GATE_REQUEST_INVALID")
        tasks = brief["tasks"]
        if not isinstance(tasks, list) or len(tasks) > MAX_TASKS:
            raise WiringError("BRIEF_TASKS_INVALID")
        dry_run = brief.get("dry_run", False)
        if not isinstance(dry_run, bool):
            raise WiringError("BRIEF_DRY_RUN_INVALID")
        stop_check = brief.get("stop_check")
        if stop_check is not None and not callable(stop_check):
            raise WiringError("BRIEF_STOP_CHECK_INVALID")
        return {"brief_id": brief_id, "project": project,
                "memories": list(brief["memories"]), "query": brief["query"],
                "gate_request": brief["gate_request"], "tasks": list(tasks),
                "dry_run": dry_run, "stop_check": stop_check}


__all__ = [
    "AUDIT_SCHEMA",
    "GroundedBriefAutomation",
    "LIMITS",
    "MAX_TASKS",
    "STATUS_BLOCKED_GATE",
    "STATUS_BLOCKED_RECALL",
    "STATUS_BLOCKED_RUNNER",
    "STATUS_NO_ACTION",
    "STATUS_RUNNER_PARTIAL",
    "WiringError",
    "audit_digest",
    "canonical_json",
]
