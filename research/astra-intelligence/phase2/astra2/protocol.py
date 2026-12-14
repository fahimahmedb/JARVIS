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


def first_body(raw, expected_sha256, *, pristine, expected_tools, dispatched):
    """Evaluator-only check of the first rendered Chat Completions turn.
    expected_sha256 is computed from an independently frozen body per arm.
    'pristine' includes absent prior pin and new session, confirmed outside.
    'dispatched' is an observed count for this attempt, not a model report.
    No names, prompts or schema content are returned. This never grants a right.
    """

    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate key")
        return obj

    def reject_number(_):
        raise ValueError("nonfinite")

    if pristine is not True:
        return "UNCONFIRMED_SESSION"
    if not natural(dispatched) or type(raw) is not bytes or not 1 <= len(raw) <= 2**20:
        return "UNKNOWN"
    try:
        require(type(expected_tools) is list)
        body = json.loads(
            raw.decode("utf8"), object_pairs_hook=unique, parse_constant=reject_number
        )
        require(type(body) is dict and label(body.get("model")))
        # Reject extensions we cannot interpret as a controlled first request.
        allowed = {
            "model",
            "messages",
            "tools",
            "tool_choice",
            "max_tokens",
            "max_completion_tokens",
            "temperature",
            "stream",
            "stream_options",
            "seed",
            "top_p",
            "stop",
            "presence_penalty",
            "frequency_penalty",
            "parallel_tool_calls",
            "reasoning_effort",
        }
        require(body.keys() <= allowed)
        # Hermes pinned diagnostic observed medium; other values remain unqualified.
        require("reasoning_effort" not in body or body["reasoning_effort"] == "medium")
        messages = body["messages"]
        require(type(messages) is list and 1 <= len(messages) <= 64)
        require(
            all(
                type(m) is dict
                and m.keys() == {"role", "content"}
                and m["role"] in ("system", "user", "developer")
                and type(m["content"]) is str
                for m in messages
            )
        )
        require([m["role"] for m in messages].count("user") == 1 and messages[-1]["role"] == "user")
        defs = body.get("tools", [])
        for group in (defs, expected_tools):
            require(type(group) is list and len(group) <= 128)
            names = []
            for item in group:
                require(type(item) is dict and item.get("type") == "function")
                function = item["function"]
                require(
                    type(function) is dict
                    and label(function.get("name"))
                    and type(function.get("parameters")) is dict
                )
                names.append(function["name"])
            require(len(set(names)) == len(names))
        # Never treat Python's True == 1 or a name-only match as proof.
        if json.dumps(defs, sort_keys=True, allow_nan=False) != json.dumps(
            expected_tools, sort_keys=True, allow_nan=False
        ):
            return "TOOL_DRIFT"
        if not defs and (body.get("tool_choice", "none") != "none" or dispatched):
            return "TOOL_DRIFT"
        if defs and body.get("tool_choice", "auto") not in ("auto", "required"):
            return "UNSUPPORTED_CHOICE"
        json.dumps(body, allow_nan=False)
        return "FIRST_BODY_ONLY" if sha256(raw).hexdigest() == expected_sha256 else "BODY_DRIFT"
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return "UNKNOWN"


def skill_preamble(frames, skill, *, expected_body, tools, prefix, suffix, section):
    """Narrow evaluator diagnostic for a skill rendered in the first system
    message. B, B+skill, B must be three separate first requests. The custodian
    supplies expected wire hashes and independently isolated rendered bytes.
    Not suitable for a later skill_view turn or a registry-only announcement.
    """
    from .evidence import exposure

    require(
        type(frames) is tuple
        and len(frames) == 3
        and type(expected_body) is tuple
        and len(expected_body) == 3
    )
    require(
        all(type(s) is str for s in (prefix, suffix, section))
        and section.strip()
        and section not in prefix + suffix
        and sha256(section.encode()).hexdigest() == skill
    )
    require(type(tools) is list and tools)
    comparison, evidence, problems = [], [], []
    for i, (frame, pin) in enumerate(zip(frames, expected_body)):
        session, invariant, packages, pristine, raw = frame
        status = first_body(raw, pin, pristine=pristine, expected_tools=tools, dispatched=0)
        if status != "FIRST_BODY_ONLY":
            problems.append((i, status))
            continue
        value = json.loads(raw)
        messages = value["messages"]
        system = messages[0]
        active = i == 1
        if (
            system["role"] != "system"
            or len(messages) != 2
            or system["content"] != prefix + (section if active else "") + suffix
        ):
            problems.append((i, "UNCONTROLLED_SECTION"))
            continue
        system["content"] = prefix + suffix
        canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
        # Inspect decoded strings (including object keys), not only the escaped
        # JSON serialization. Also refuse the two standard JSON string escape
        # forms if another field contains an already-serialized string.
        spellings = (section, json.dumps(section, ensure_ascii=False)[1:-1],
                     json.dumps(section, ensure_ascii=True)[1:-1])
        pending = [value]
        residual = section in canonical
        while pending and not residual:
            part = pending.pop()
            if isinstance(part, dict):
                pending.extend(part.keys())
                pending.extend(part.values())
            elif isinstance(part, list):
                pending.extend(part)
            elif isinstance(part, str):
                residual = any(spelling in part for spelling in spellings)
        if residual:
            problems.append((i, "RESIDUAL_CONTENT"))
        comparison.append(canonical)
        evidence.append((session, invariant, packages, (skill,) if active else ()))
    if problems or len(set(comparison)) != 1:
        return dict(
            status="INCOMPARABLE", issues=problems or [("all", "OUTSIDE_SECTION")], promotion=False
        )
    return dict(status=exposure(skill, tuple(evidence)), issues=[], promotion=False)
