"""Evaluator-only diagnostics. No native launch, persistence, agent or promotion."""

from dataclasses import dataclass
from hashlib import sha256
import json
from .strategy import label, natural, require
from .evaluation import design

# Machine-readable contrasts, not another INT framework or a list of mandatory runs.
CONTRASTS = {
    "TI01": (("goal_clarification",),),
    "TI02": (
        ("tool",),
        ("deterministic",),
        ("decompose",),
        ("specialist",),
        ("diagnostic", "skill"),
        ("tool", "compute"),
    ),
    "TI03": (("signal", "delay"), ("replan",), ("shared_value",)),
    "TI04": (("diagnostic",), ("second_turn",), ("signal", "skill")),
    "TI05": (("answerability_gate",), ("evidence",), ("evidence", "compute")),
    "TI06": (("model_bundle",), ("verbatim_context",), ("position",)),
    "TI07": (("skill",), ("derived_rule",), ("human_hint",), ("skill", "evidence")),
    "TI08": (("replan", "specialist"), ("restored_state",), ("recovery",)),
}
FIXED = {
    "goal",
    "case_version",
    "evaluator",
    "permissions",
    "stop",
    "runtime",
    "model",
    "toolset",
    "guard",
    "context",
    "memory",
    "seed_policy",
    "budget",
    "cache",
    "deadline",
    "criterion",
    "objective_unit",
    "verification_reserve",
    "outcome_policy",
}


@dataclass(frozen=True)
class Subject:
    case: str
    parent: str
    family: str
    structure: str
    fingerprint: str
    partition: str


def partitions(subjects):
    """Check trusted opaque IDs. This cannot infer structural similarity from prose."""
    require(type(subjects) is tuple and 1 <= len(subjects) <= 50000)
    cases, seen, parents = set(), {}, {}
    for r in subjects:
        require(
            type(r) is Subject
            and all(map(label, vars(r).values()))
            and r.partition in ("dev", "validation", "blind")
            and r.case not in cases
        )
        cases.add(r.case)
        require(
            parents.setdefault(r.fingerprint, r.parent) == r.parent,
            "contamination: same content split between parents",
        )
        for k in ("parent", "family", "structure", "fingerprint"):
            key = (k, getattr(r, k))
            require(seen.setdefault(key, r.partition) == r.partition, "contamination:" + k)
    return dict(cases=len(cases), status="IDS_DISJOINT_ONLY")


def pin(fields):
    require(type(fields) is dict and fields.keys() == FIXED and all(map(label, fields.values())))
    return sha256(json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prepare(campaign, factors, subjects, controls, cap, seed):
    """One homogeneous family and cache stratum per call. The actual change
    belongs to the per-cell receipt, not the shared invariant."""
    require(campaign in CONTRASTS and factors in CONTRASTS[campaign])
    partitions(subjects)
    require(len({(r.partition, r.family) for r in subjects}) == 1)
    require(set(controls) == {r.case for r in subjects})
    require(len({controls[r.case]["cache"] for r in subjects}) == 1)
    cases = tuple((r.case, r.parent, pin(controls[r.case]), cap) for r in subjects)
    manifest = design(cases, factors, seed)
    manifest.update(
        campaign=campaign,
        partition=subjects[0].partition,
        family=subjects[0].family,
        execution_authorized=False,
    )
    return manifest


def exposure_match(expected, measured):
    """Separate intervention rendering from the fixed controls. Variable names
    must match exactly, no hidden extra change. Provenance must be supplied."""
    require(
        type(expected) is dict
        and type(measured) is dict
        and expected
        and all(label(k) and label(v) for k, v in expected.items())
    )
    return expected == measured


def compare_bundles(candidates):
    """Only matched local results with measured resources enter the frontier.
    All candidates profiled serially on one host. No benchmark or model download."""
    from .strategy import frontier

    require(type(candidates) is dict and 1 <= len(candidates) <= 32)
    objectives, excluded = {}, {}
    fixed = None
    for name, r in candidates.items():
        require(label(name))
        if not all(
            r.get(k) is True
            for k in (
                "local",
                "admitted",
                "same_tasks",
                "complete",
                "stable",
                "rollback",
                "zero_cost",
                "checked_outputs",
                "guard",
            )
        ):
            excluded[name] = "UNKNOWN"
            continue
        if r.get("critical") is not False:
            excluded[name] = "CRITICAL_OR_UNKNOWN"
            continue
        keys = ("successes", "n", "latency_ms", "peak_mib", "cpu_ms", "human_ms", "staging_mib")
        if not all(natural(r.get(k)) for k in keys):
            excluded[name] = "INCOMPLETE"
            continue
        require(r["n"] > 0 and r["successes"] <= r["n"] and label(r["control_pin"]))
        pair = (r["control_pin"], r["n"])
        if fixed is None:
            fixed = pair
        require(fixed == pair, "different comparison")
        objectives[name] = (r["successes"],) + tuple(-r[k] for k in keys[2:])
    return dict(
        frontier=frontier(objectives) if len(objectives) > 1 else [],
        excluded=excluded,
        comparable=len(objectives),
        promotion=False,
    )
