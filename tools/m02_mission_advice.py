"""M02 DEV: compare two synthetic options against one M03 board projection.

No scheduler, model call, file, network or task mutation. Only a trusted caller
may supply the projection, permissions and verified facts; no authority here.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path
from threading import RLock
from uuid import uuid4

from m02_pilot_hermes_tool import handle as pilot
from m02_pilot_reference import pilot_task

NAME = "m02_advise_synthetic_pair"
TOOLSET = "m02_synthetic_advice"
MAX_BYTES = 131072
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA = re.compile(r"[0-9a-f]{64}")
FIELDS = {"scope", "project_id", "tenant", "snapshot_id", "objective_version",
          "running", "same_snapshot_attested", "projection", "done_receipts", "options"}


def _result(status, verdict, **detail):
    return dict(status=status, verdict=verdict, mode="deterministic_reference_not_ai",
                scope="synthetic_only", execution_authorized=False, promotion=False,
                **detail)


def _require(test):
    if not test:
        raise ValueError("invalid or incomplete input")


def _identifier(value):
    return type(value) is str and ID.fullmatch(value) and value != "PARK"


def _ids(values, graph):
    _require(type(values) in (tuple, list) and len(values) <= len(graph))
    _require(all(type(v) is str and v in graph for v in values))
    result = set(values)
    _require(len(result) == len(values))
    return result


def _check_graph(p, receipts):
    """No DONE inferred from native status; reject incomplete scope."""
    _require(type(p) is dict and p.keys() == {
        "status", "execution_authorized", "verified_completion", "quiescence",
        "graph", "native_states", "open_claims", "unresolved_parent_children",
        "invalid_run_tasks", "dependency_conflicts", "recheck_lower_bound",
        "not_affected_in_visible_graph", "graph_complete_within_scope",
        "remaining_duration", "business_value", "remaining_budget",
    })
    _require(p["status"] in ("DEV_GRAPH_ONLY", "RECONCILE")
             and p["execution_authorized"] is False
             and p["verified_completion"] == p["quiescence"] == "UNKNOWN"
             and p["graph_complete_within_scope"] is True
             and all(p[k] is None for k in ("remaining_duration", "business_value", "remaining_budget")))
    graph, states = p["graph"], p["native_states"]
    _require(type(graph) is type(states) is dict and 1 <= len(graph) <= 100
             and graph.keys() == states.keys() and all(map(_identifier, graph))
             and all(type(s) is str and s for s in states.values()))
    parents = {key: _ids(values, graph) for key, values in graph.items()}
    _require(not _ids(p["unresolved_parent_children"], graph))
    recheck = _ids(p["recheck_lower_bound"], graph)
    _require(_ids(p["not_affected_in_visible_graph"], graph) == graph.keys() - recheck)
    for name in ("open_claims", "invalid_run_tasks", "dependency_conflicts"):
        _require(_ids(p[name], graph) <= recheck)
    _require(type(receipts) is dict and receipts.keys() <= graph.keys()
             and all(type(h) is str and SHA.fullmatch(h) for h in receipts.values()))

    kept = set()
    for key in TopologicalSorter(parents).static_order():
        # A late dependency, contradicted completion or stale ancestor takes
        # precedence over a previously supplied receipt, including transitively.
        if (key in recheck or parents[key] & recheck or states[key] == "running"
                or (key in receipts) != (states[key] == "done")):
            recheck.add(key)
        elif key in receipts:
            if parents[key] <= kept:
                kept.add(key)
            else:
                recheck.add(key)
    return parents, states, kept, recheck


def _reading(conn):
    # This guard is not provenance: the DEV caller must supply :memory:.
    return (type(conn) is sqlite3.Connection and conn.in_transaction
            and conn.execute("PRAGMA query_only").fetchone()[0] == 1
            and conn.execute("PRAGMA database_list").fetchall() == [(0, "main", "")])


def read_m03_pair(conn, *, facts, scope_attested, changed, project_graph, impact_fn):
    """Project a synthetic M03 pair from ONE caller-owned read-only transaction.

    The caller supplies the approved projector, impact function, and external
    facts, but not the priorities. Reject named DBs and attached schemas.
    Returns a context for advise()/register(), or None if unavailable.
    """
    if type(facts) is dict and facts.get("running") is False:
        return {"running": False}
    try:
        _require(type(facts) is dict and facts.keys() == FIELDS - {"projection"}
                 and facts["scope"] == "synthetic_only" and facts["running"] is True
                 and scope_attested is True and facts["same_snapshot_attested"] is True)
        _require(all(_identifier(facts[k]) for k in
                     ("project_id", "tenant", "snapshot_id", "objective_version")))
        pair = facts["options"]
        _require(type(pair) is dict and len(pair) == 2 and all(map(_identifier, pair))
                 and all(type(v) is dict and v.keys() == {"permitted", "readiness"}
                         for v in pair.values()))
        _require(_reading(conn))
        projection = project_graph(
            conn, project_id=facts["project_id"], tenant=facts["tenant"],
            scope_attested=scope_attested, snapshot_current=facts["same_snapshot_attested"],
            changed=changed, impact_fn=impact_fn)
        _require(_reading(conn) and projection["status"] in ("DEV_GRAPH_ONLY", "RECONCILE")
                 and projection["graph_complete_within_scope"] is True)
        rows = conn.execute(
            "SELECT id, priority FROM main.tasks WHERE project_id=? AND tenant=? "
            "AND id IN (?,?) LIMIT 3",
            (facts["project_id"], facts["tenant"], *sorted(pair))).fetchall()
        _require(len(rows) == 2 and {key for key, _ in rows} == pair.keys()
                 and all(type(n) is int and 0 <= n <= 3 for _, n in rows))
        return dict(facts, projection=projection,
                    options={key: dict(pair[key], priority=n) for key, n in rows})
    except (sqlite3.Error, KeyError, TypeError, ValueError, IndexError, OverflowError):
        return None


def _evaluate(context, candidate):
    _require(type(context) is dict and context.keys() == FIELDS
             and context["scope"] == "synthetic_only" and context["running"] is True
             and context["same_snapshot_attested"] is True)
    _require(all(_identifier(context[name]) for name in
                 ("project_id", "tenant", "snapshot_id", "objective_version")))
    raw = json.dumps(context, ensure_ascii=True, sort_keys=True,
                     allow_nan=False, separators=(",", ":")).encode("ascii")
    _require(len(raw) <= MAX_BYTES)
    # Evaluate exactly the serialized view whose digest we return.
    context = json.loads(raw, object_pairs_hook=_unique)
    parents, states, kept, recheck = _check_graph(context["projection"],
                                                  context["done_receipts"])
    options = context["options"]
    _require(type(options) is dict and len(options) == 2 and options.keys() <= states.keys())
    # Caller order never chooses the tie-break. Preserve the existing [A,B]
    # adapter contract; do not change the pinned handler or schema in PR 98.
    aliases = dict(zip(("A", "B"), sorted(options)))
    aliases["PARK"] = "PARK"
    rows, reasons, missing = [], {}, {}
    for alias in ("A", "B"):
        key = aliases[alias]
        data = options[key]
        _require(type(data) is dict and data.keys() == {"permitted", "priority", "readiness"})
        permitted, priority, proof = data["permitted"], data["priority"], data["readiness"]
        _require(type(permitted) is bool and type(priority) is int and 0 <= priority <= 3
                 and (proof is None or type(proof) is str and SHA.fullmatch(proof)))
        issues = []
        if states[key] != "ready":
            issues.append("NOT_READY")
        if key in recheck:
            issues.append("RECHECK")
        if not parents[key] <= kept:
            issues.append("UNPROVEN_DEPENDENCY")
            missing[key] = sorted(parents[key] - kept)
        if proof is None:
            issues.append("NO_READINESS_RECEIPT")
        rows.append(pilot_task(alias, permitted, not issues, priority))
        if not permitted:
            issues.append("NOT_PERMITTED")
        reasons[key] = issues

    request = {"tasks": rows}
    if candidate is not None:
        _require(type(candidate) is str and candidate in aliases.values())
        request["candidate"] = {key: name for name, key in aliases.items()}[candidate]
    result = json.loads(pilot(request))
    _require(result["execution_authorized"] is False and result["promotion"] is False
             and result["verdict"] in {"REFERENCE_ONLY", "MATCH_REFERENCE_ONLY",
                                      "BLOCK_MODEL_MISMATCH"})
    choice = aliases[result["decision"]]
    status = "PARK" if choice == "PARK" else "ADVICE"
    if result["verdict"] == "BLOCK_MODEL_MISMATCH":
        status = "BLOCK"
    return _result(status, result["verdict"], reference=choice, candidate=candidate,
                   reasons=reasons, missing_parents=missing, keep=sorted(kept),
                   recheck=sorted(recheck),
                   subject_sha256=hashlib.sha256(raw).hexdigest())


def advise(context, candidate=None):
    """Compare only: reference is not a replacement action on mismatch."""
    if type(context) is dict and context.get("running") is False:
        return _result("STOP", "STOP")
    try:
        return _evaluate(context, candidate)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return _result("UNKNOWN", "INVALID_OR_INCOMPLETE_CONTEXT")


def _prepare(read_current, *, available, opaque):
    """Prepare a turn callback. A malformed invocation never reads the board."""
    if not callable(read_current):
        raise ValueError("CURRENT_SNAPSHOT_READER_REQUIRED")
    try:
        initial = advise(read_current())
    except Exception:
        raise ValueError("NO_CURRENT_SUBJECT") from None
    if initial["status"] not in ("ADVICE", "PARK"):
        raise ValueError("NO_CURRENT_SUBJECT")
    choices = tuple(sorted(initial["reasons"]))
    labels = dict(zip(("A", "B") if opaque else choices, choices))
    to_label = {key: label for label, key in labels.items()}
    schema = {
        "name": NAME,
        "description": "Check a synthetic choice against current controller evidence. Advice only.",
        "parameters": {
            "type": "object",
            "properties": {"candidate": {"type": "string", "enum": [*labels, "PARK"]}},
            "required": ["candidate"], "additionalProperties": False,
        },
    }

    # Retire this turn after observed invalidation. Do not revive it if an
    # old snapshot reappears. This is not a durable or atomic authority guard.
    retired = False
    lock = RLock()

    def check(args):
        nonlocal retired
        if retired:
            return _result("BLOCK", "REBIND_REQUIRED")
        if (type(args) is not dict or args.keys() != {"candidate"}
                or type(args["candidate"]) is not str
                or (args["candidate"] not in labels and args["candidate"] != "PARK")):
            return _result("BLOCK", "INVALID_TOOL_ARGUMENTS")
        candidate = args["candidate"]
        try:
            live = read_current()
        except Exception:
            retired = True
            return _result("UNKNOWN", "CURRENT_SNAPSHOT_UNAVAILABLE")
        result = advise(live, labels.get(candidate, candidate))
        if result["status"] in ("STOP", "UNKNOWN"):
            retired = True
            return result
        if result["subject_sha256"] != initial["subject_sha256"]:
            retired = True
            return _result("BLOCK", "SUBJECT_CHANGED")
        if retired:
            return _result("BLOCK", "REBIND_REQUIRED")
        wire = {k: v for k, v in result.items() if k not in ("keep", "recheck", "missing_parents")}
        if opaque:
            wire["candidate"] = candidate
            wire["reference"] = ("PARK" if result["reference"] == "PARK"
                                 else to_label[result["reference"]])
            wire["reasons"] = {to_label[key]: value for key, value in result["reasons"].items()}
        return wire

    def handle(args):
        nonlocal retired
        with lock:
            if available() is not True:
                result = _result("BLOCK", "TURN_UNAVAILABLE")
            else:
                result = check(args)
                if available() is not True:
                    retired = True
                    result = _result("BLOCK", "TURN_UNAVAILABLE")
            return json.dumps(result, sort_keys=True, separators=(",", ":"))

    return schema, handle, tuple(labels.items()), initial["subject_sha256"]


def register(registry, read_current):
    """Bind to an isolated registry double. Real Hermes uses bind_hermes_turn."""
    if hasattr(registry, "snapshot_registration") or hasattr(registry, "restore_registration"):
        raise RuntimeError("NATIVE_HERMES_SCOPED_BINDING_REQUIRED")
    if registry.get_entry(NAME) is not None:
        raise RuntimeError("M02_TOOL_COLLISION")
    schema, handler, _, _ = _prepare(read_current, available=lambda: True, opaque=False)
    registry.register(NAME, TOOLSET, schema, handler, override=False)


@dataclass(frozen=True)
class HermesAdviceTurn:
    """Controller-only mapping. The tool schema and reply use A/B/PARK."""
    name: str
    alternatives: tuple[tuple[str, str], ...]
    subject_sha256: str


@contextmanager
def bind_hermes_turn(native, read_current):
    """DEV only. Bind to a fresh session overlay on the existing native registry.

    Uses an in-memory registry key, not a directory or a profile change.
    Caller supplies trustworthy, coherent synthetic controller facts.
    """
    if native.hosted_tool_refusal(NAME) is not None:
        raise RuntimeError("M02_HOSTED_TOOL_REFUSED")
    registry = native.registry
    profile = registry.current_scope_key()
    scope = native.normalize_scope(Path(profile) / ".m02-dev-turns" / uuid4().hex)
    if not scope or scope == profile:
        raise RuntimeError("M02_SESSION_SCOPE_INVALID")
    active = False
    entry = None

    def same_scope():
        return (native.current_session_tool_scope() == scope
                and registry.current_scope_key() == profile
                and native.hosted_tool_refusal(NAME) is None)

    def available():
        return (active and same_scope()
                and registry.snapshot_registration(NAME, scope=scope) is entry
                and registry.get_entry(NAME) is entry)

    with native.session_tool_scope(scope):
        if not same_scope() or registry.get_entry(NAME) is not None:
            raise RuntimeError("M02_TOOL_COLLISION_OR_SCOPE_CHANGED")
        schema, handler, alternatives, digest = _prepare(read_current, available=available, opaque=True)
        if not same_scope() or registry.get_entry(NAME) is not None:
            raise RuntimeError("M02_TOOL_COLLISION_OR_SCOPE_CHANGED")
        registry.register(NAME, TOOLSET, schema, handler, scope=scope, override=False)
        entry = registry.snapshot_registration(NAME, scope=scope)
        if entry is None or entry.handler is not handler:
            raise RuntimeError("M02_TOOL_REGISTRATION_REFUSED")
        active = True
        try:
            yield HermesAdviceTurn(NAME, alternatives, digest)
        finally:
            active = False
            # CAS cleanup: a newer same-toolset registration belongs to its
            # author and must never be removed when this turn ends.
            if registry.snapshot_registration(NAME, scope=scope) is entry:
                registry.restore_registration(NAME, entry, None, scope=scope)


def _unique(items):
    result = {}
    for key, value in items:
        _require(key not in result)
        result[key] = value
    return result


def _text(result):
    status = result["status"]
    if status == "ADVICE":
        headline = "Prochaine tâche conseillée : " + result["reference"]
    else:
        headline = {"PARK": "Aucune des deux tâches n'est admissible.",
                    "BLOCK": "Proposition refusée. Ne rien lancer.",
                    "STOP": "Arrêt demandé.", "UNKNOWN": "Données insuffisantes."}[status]
    lines = [headline]
    if "reference" in result:
        if status == "BLOCK":
            lines.append("Référence déterministe : " + result["reference"])
        lines.extend(["Acquis conservés : " + (", ".join(result["keep"]) or "aucun"),
                      "À revérifier : " + (", ".join(result["recheck"]) or "aucun")])
        explanations = {"RECHECK": "à revérifier", "NOT_READY": "non prête",
                        "NOT_PERMITTED": "non autorisée",
                        "UNPROVEN_DEPENDENCY": "prérequis non prouvé",
                        "NO_READINESS_RECEIPT": "preuve de préparation absente"}
        for key, reasons in result["reasons"].items():
            if reasons:
                detail = ", ".join(explanations[r] for r in reasons)
                if key in result["missing_parents"]:
                    detail += " (dépend de " + ", ".join(result["missing_parents"][key]) + ")"
                lines.append(key + " : " + detail)
    return "\n".join(lines + ["Simulation déterministe. Aucune exécution autorisée."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", help="synthetic task ID or PARK")
    parser.add_argument("--texte", action="store_true", help="résumé en français")
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        _require(len(raw) <= MAX_BYTES)
        context = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        _require(type(context) is dict)
        result = advise(context, args.candidate)
    except (ValueError, RecursionError, OSError):
        result = _result("UNKNOWN", "INVALID_INPUT")
    print(_text(result) if args.texte else json.dumps(result, sort_keys=True))
    return 0 if result["status"] in ("ADVICE", "PARK") else 2


if __name__ == "__main__":
    sys.exit(main())
