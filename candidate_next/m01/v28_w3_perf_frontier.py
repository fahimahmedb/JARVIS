"""Wave 3 batch concurrency rung advisor (M01 perf_frontier DEV candidate).

Deterministic, stdlib-only advisor for batch concurrency planning
(PRODUCT:F04 local engine batches, PRODUCT:F25 Oracle deployment capacity
and restart planning):

Given one request envelope holding the project scope, the Git base SHA pin, a
policy, declared host resource evidence, one batch description and a pinned
ladder of concurrency rungs, the advisor evaluates every rung fail-closed and
recommends the highest admissible rung.  It never launches, allocates or
mutates anything: the output is an advisory only.

Verdicts:

  RECOMMENDED        at least one rung is admissible; the admissible rung with
                     the highest declared concurrency is selected (ties broken
                     by lexicographically smallest rung id),
  NO_ADMISSIBLE_RUNG every rung was evaluated against complete evidence and
                     none is admissible,
  UNKNOWN            required evidence is absent (null cpu_count, null
                     available_ram_mib) or the rung ladder is empty; absent
                     evidence is never guessed.

Rung disqualification reasons, in precedence order:

  POLICY_CONCURRENCY_CAP  concurrency above the policy cap (static check),
  MISSING_CPU_EVIDENCE    cpu_count is null, so CPU fit is indeterminate,
  CPU_CAP_EXCEEDED        projected CPU slots exceed the declared cpu_count,
  MISSING_RAM_EVIDENCE    available_ram_mib is null, so RAM fit is
                          indeterminate,
  RAM_EVIDENCE_INSUFFICIENT  declared RAM below the mandatory headroom, so no
                          positive demand can fit,
  RAM_HEADROOM_REQUIRED   projected peak RAM plus mandatory headroom exceeds
                          the declared available RAM,
  NO_RUNG_EVIDENCE        the pinned ladder is empty.

Malformed input, missing or unexpected fields, an invalid base SHA, a stale
SHA pin, a mismatched project scope, a duplicate rung id and a ladder pin that
does not bind the exact normalized ladder raise :class:`Refusal` with a stable
machine-readable code and path.  The whole request is refused; no partial
advisory is produced.

Scope: isolated local DEV candidate (candidate_next/m01).  Pure stdlib, no
network call, no file I/O, no host read, no wall clock, no randomness, no
model call and no mutation of the caller's objects.  Outputs are deterministic
dictionaries and canonical JSON carrying explicit provenance digests.  Not a
product qualification and not a measured ARM campaign.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

REQUEST_SCHEMA = "JARVIS-M01-V28-W3-PERF-FRONTIER-REQUEST/1"
OUTPUT_SCHEMA = "JARVIS-M01-V28-W3-PERF-FRONTIER-REPORT/1"

VERDICT_RECOMMENDED = "RECOMMENDED"
VERDICT_NO_ADMISSIBLE_RUNG = "NO_ADMISSIBLE_RUNG"
VERDICT_UNKNOWN = "UNKNOWN"

REASON_POLICY_CONCURRENCY_CAP = "POLICY_CONCURRENCY_CAP"
REASON_MISSING_CPU_EVIDENCE = "MISSING_CPU_EVIDENCE"
REASON_CPU_CAP_EXCEEDED = "CPU_CAP_EXCEEDED"
REASON_MISSING_RAM_EVIDENCE = "MISSING_RAM_EVIDENCE"
REASON_RAM_EVIDENCE_INSUFFICIENT = "RAM_EVIDENCE_INSUFFICIENT"
REASON_RAM_HEADROOM_REQUIRED = "RAM_HEADROOM_REQUIRED"
REASON_NO_RUNG_EVIDENCE = "NO_RUNG_EVIDENCE"
REASON_RECOMMENDATION_AVAILABLE = "RECOMMENDATION_AVAILABLE"

# Unknown reasons in fixed precedence order (verdict UNKNOWN).
UNKNOWN_REASONS = (
    REASON_NO_RUNG_EVIDENCE,
    REASON_MISSING_CPU_EVIDENCE,
    REASON_MISSING_RAM_EVIDENCE,
)

MAX_PROJECT = 64
MAX_BATCH_ID = 96
MAX_RUNG_ID = 96
MAX_RUNGS = 64
MAX_CONCURRENCY = 1024
MAX_TASK_COUNT = 1000000
MAX_CPU_COUNT = 1024
MAX_RAM_MIB = 1000000.0

_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_BASE_SHA_RE = re.compile(r"[0-9a-f]{40}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
_RUNG_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")
_BATCH_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}")

_ENVELOPE_KEYS = frozenset(
    {"schema", "project", "base_sha", "policy", "resources", "batch", "ladder"}
)
_POLICY_KEYS = frozenset(
    {
        "project",
        "base_sha",
        "min_memory_headroom_mib",
        "max_total_concurrency",
    }
)
_RESOURCES_KEYS = frozenset({"cpu_count", "available_ram_mib"})
_BATCH_KEYS = frozenset(
    {
        "project",
        "base_sha",
        "batch_id",
        "task_count",
        "per_task_peak_ram_mib",
        "per_task_cpu_slots",
    }
)
_LADDER_KEYS = frozenset({"project", "base_sha", "sha256", "rungs"})
_RUNG_KEYS = frozenset({"id", "concurrency"})

LIMITS = (
    "NO_NETWORK: nothing is fetched, resolved or invoked; every input is a declared in-memory object.",
    "NO_SIDE_EFFECT: the module reads nothing and writes nothing; outputs are deterministic dicts and canonical JSON.",
    "ADVISORY_ONLY: no rung is launched, no resource is allocated and no process is started.",
    "FAIL_CLOSED: malformed input, missing or unexpected fields, stale SHA pins, project scope mismatches and unbound ladder pins refuse the whole request.",
    "UNKNOWN_WHEN_ABSENT: null resource evidence or an empty ladder yields explicit UNKNOWN, never a guessed recommendation.",
)

__all__ = [
    "REQUEST_SCHEMA",
    "OUTPUT_SCHEMA",
    "VERDICT_RECOMMENDED",
    "VERDICT_NO_ADMISSIBLE_RUNG",
    "VERDICT_UNKNOWN",
    "REASON_POLICY_CONCURRENCY_CAP",
    "REASON_MISSING_CPU_EVIDENCE",
    "REASON_CPU_CAP_EXCEEDED",
    "REASON_MISSING_RAM_EVIDENCE",
    "REASON_RAM_EVIDENCE_INSUFFICIENT",
    "REASON_RAM_HEADROOM_REQUIRED",
    "REASON_NO_RUNG_EVIDENCE",
    "REASON_RECOMMENDATION_AVAILABLE",
    "UNKNOWN_REASONS",
    "MAX_PROJECT",
    "MAX_RUNGS",
    "MAX_CONCURRENCY",
    "LIMITS",
    "Refusal",
    "canonical_json",
    "provenance_digest",
    "report_digest",
    "ladder_digest",
    "validate_request",
    "advise",
    "assess",
    "render_json",
]


class Refusal(ValueError):
    """Fail-closed admission error with a stable code and field path."""

    def __init__(self, code: str, path: str):
        super().__init__(f"{code} at {path}")
        self.code = code
        self.path = path


def _need(condition: bool, code: str, path: str) -> None:
    if not condition:
        raise Refusal(code, path)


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


def report_digest(report: object) -> str:
    """Recompute a report digest, excluding only its top-level self-reference."""

    _need(type(report) is dict, "REPORT_SHAPE_INVALID", "report")
    body = {key: value for key, value in report.items() if key != "report_sha256"}
    try:
        return provenance_digest(body)
    except (TypeError, ValueError, RecursionError):
        raise Refusal("REPORT_NOT_CANONICAL", "report")


def ladder_digest(rungs: object) -> str:
    """Digest binding the exact normalized rung ladder (sorted by id)."""

    _need(type(rungs) is list, "RUNGS_SHAPE_INVALID", "rungs")
    normalized = sorted(
        ({"id": rung["id"], "concurrency": rung["concurrency"]} for rung in rungs),
        key=lambda rung: rung["id"],
    )
    return provenance_digest(normalized)


def _exact_keys(value: object, required: frozenset, prefix: str, path: str) -> dict:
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
        and not any(ord(char) < 32 or ord(char) == 127 for char in value),
        code,
        path,
    )
    return value


def _project(value: object, path: str) -> str:
    _need(
        type(value) is str and _PROJECT_RE.fullmatch(value) is not None,
        "PROJECT_INVALID",
        path,
    )
    return value


def _base_sha(value: object, path: str) -> str:
    _need(
        type(value) is str and _BASE_SHA_RE.fullmatch(value) is not None,
        "BASE_SHA_INVALID",
        path,
    )
    return value


def _sha256(value: object, code: str, path: str) -> str:
    _need(type(value) is str and _SHA256_RE.fullmatch(value) is not None, code, path)
    return value


def _integer(value: object, low: int, high: int, code: str, path: str) -> int:
    _need(
        type(value) is int and type(value) is not bool and low <= value <= high,
        code,
        path,
    )
    return value


def _number(value: object, low: float, high: float, code: str, path: str) -> float:
    _need(
        type(value) in (int, float)
        and type(value) is not bool
        and math.isfinite(value)
        and low <= value <= high,
        code,
        path,
    )
    return float(value)


def _parse_policy(raw_policy: object, project: str, base_sha: str) -> dict:
    path = "policy"
    policy = _exact_keys(raw_policy, _POLICY_KEYS, "POLICY", path)
    policy_project = _project(policy["project"], f"{path}.project")
    policy_base = _base_sha(policy["base_sha"], f"{path}.base_sha")
    _need(policy_project == project, "PROJECT_SCOPE_MISMATCH", f"{path}.project")
    _need(policy_base == base_sha, "STALE_BASE_SHA_PIN", f"{path}.base_sha")

    headroom = _number(
        policy["min_memory_headroom_mib"],
        0.0,
        MAX_RAM_MIB,
        "POLICY_HEADROOM_INVALID",
        f"{path}.min_memory_headroom_mib",
    )
    max_concurrency = _integer(
        policy["max_total_concurrency"],
        1,
        MAX_CONCURRENCY,
        "POLICY_MAX_CONCURRENCY_INVALID",
        f"{path}.max_total_concurrency",
    )
    return {
        "project": policy_project,
        "base_sha": policy_base,
        "min_memory_headroom_mib": headroom,
        "max_total_concurrency": max_concurrency,
    }


def _parse_resources(raw_resources: object) -> dict:
    path = "resources"
    resources = _exact_keys(raw_resources, _RESOURCES_KEYS, "RESOURCES", path)

    cpu_count = resources["cpu_count"]
    if cpu_count is None:
        cpu_count = None
    else:
        cpu_count = _integer(
            cpu_count, 1, MAX_CPU_COUNT, "RESOURCES_CPU_COUNT_INVALID", f"{path}.cpu_count"
        )

    available_ram = resources["available_ram_mib"]
    if available_ram is None:
        available_ram = None
    else:
        available_ram = _number(
            available_ram,
            0.0,
            MAX_RAM_MIB,
            "RESOURCES_RAM_INVALID",
            f"{path}.available_ram_mib",
        )
    return {"cpu_count": cpu_count, "available_ram_mib": available_ram}


def _parse_batch(raw_batch: object, project: str, base_sha: str) -> dict:
    path = "batch"
    batch = _exact_keys(raw_batch, _BATCH_KEYS, "BATCH", path)
    batch_project = _project(batch["project"], f"{path}.project")
    batch_base = _base_sha(batch["base_sha"], f"{path}.base_sha")
    _need(batch_project == project, "PROJECT_SCOPE_MISMATCH", f"{path}.project")
    _need(batch_base == base_sha, "STALE_BASE_SHA_PIN", f"{path}.base_sha")

    batch_id = _clean_text(
        batch["batch_id"], MAX_BATCH_ID, "BATCH_ID_INVALID", f"{path}.batch_id"
    )
    task_count = _integer(
        batch["task_count"], 1, MAX_TASK_COUNT, "BATCH_TASK_COUNT_INVALID", f"{path}.task_count"
    )
    per_task_ram = _number(
        batch["per_task_peak_ram_mib"],
        0.0,
        MAX_RAM_MIB,
        "BATCH_PER_TASK_RAM_INVALID",
        f"{path}.per_task_peak_ram_mib",
    )
    per_task_cpu = _integer(
        batch["per_task_cpu_slots"],
        1,
        MAX_CPU_COUNT,
        "BATCH_PER_TASK_CPU_INVALID",
        f"{path}.per_task_cpu_slots",
    )
    return {
        "project": batch_project,
        "base_sha": batch_base,
        "batch_id": batch_id,
        "task_count": task_count,
        "per_task_peak_ram_mib": per_task_ram,
        "per_task_cpu_slots": per_task_cpu,
    }


def _parse_ladder(raw_ladder: object, project: str, base_sha: str) -> tuple:
    path = "ladder"
    ladder = _exact_keys(raw_ladder, _LADDER_KEYS, "LADDER", path)
    ladder_project = _project(ladder["project"], f"{path}.project")
    ladder_base = _base_sha(ladder["base_sha"], f"{path}.base_sha")
    _need(ladder_project == project, "PROJECT_SCOPE_MISMATCH", f"{path}.project")
    _need(ladder_base == base_sha, "STALE_BASE_SHA_PIN", f"{path}.base_sha")
    pin_sha = _sha256(ladder["sha256"], "LADDER_PIN_SHA256_INVALID", f"{path}.sha256")

    rungs_path = f"{path}.rungs"
    raw_rungs = ladder["rungs"]
    _need(type(raw_rungs) is list, "RUNGS_SHAPE_INVALID", rungs_path)
    _need(len(raw_rungs) <= MAX_RUNGS, "TOO_MANY_RUNGS", rungs_path)

    normalized = []
    seen_ids = set()
    for index, raw_rung in enumerate(raw_rungs):
        rung_path = f"{rungs_path}[{index}]"
        rung = _exact_keys(raw_rung, _RUNG_KEYS, "RUNG", rung_path)
        rung_id = rung["id"]
        _need(
            type(rung_id) is str and _RUNG_ID_RE.fullmatch(rung_id) is not None,
            "RUNG_ID_INVALID",
            f"{rung_path}.id",
        )
        _need(rung_id not in seen_ids, "DUPLICATE_RUNG_ID", f"{rung_path}.id")
        seen_ids.add(rung_id)
        concurrency = _integer(
            rung["concurrency"],
            1,
            MAX_CONCURRENCY,
            "RUNG_CONCURRENCY_INVALID",
            f"{rung_path}.concurrency",
        )
        normalized.append({"id": rung_id, "concurrency": concurrency})

    normalized.sort(key=lambda rung: rung["id"])
    expected_sha = ladder_digest(normalized)
    _need(
        pin_sha == expected_sha,
        "STALE_LADDER_PIN",
        f"{path}.sha256",
    )
    return normalized


def validate_request(request: object) -> dict:
    """Validate and normalize the whole request envelope, fail closed."""

    envelope = _exact_keys(request, _ENVELOPE_KEYS, "REQUEST", "request")
    _need(
        envelope["schema"] == REQUEST_SCHEMA,
        "REQUEST_SCHEMA_INVALID",
        "request.schema",
    )
    project = _project(envelope["project"], "request.project")
    base_sha = _base_sha(envelope["base_sha"], "request.base_sha")
    policy = _parse_policy(envelope["policy"], project, base_sha)
    resources = _parse_resources(envelope["resources"])
    batch = _parse_batch(envelope["batch"], project, base_sha)
    rungs = _parse_ladder(envelope["ladder"], project, base_sha)
    return {
        "schema": REQUEST_SCHEMA,
        "project": project,
        "base_sha": base_sha,
        "policy": policy,
        "resources": resources,
        "batch": batch,
        "rungs": rungs,
    }


def _evaluate_rung(
    rung: dict,
    policy: dict,
    resources: dict,
    batch: dict,
) -> dict:
    concurrency = rung["concurrency"]
    projected_ram = concurrency * batch["per_task_peak_ram_mib"]
    projected_cpu = concurrency * batch["per_task_cpu_slots"]
    evaluation = {
        "rung_id": rung["id"],
        "concurrency": concurrency,
        "projected_peak_ram_mib": projected_ram,
        "projected_cpu_slots": projected_cpu,
        "waves": -(-batch["task_count"] // concurrency),
        "admissible": False,
        "reason": None,
        "detail": None,
    }

    def refuse(reason: str, detail: str) -> None:
        evaluation["reason"] = reason
        evaluation["detail"] = detail

    if concurrency > policy["max_total_concurrency"]:
        refuse(
            REASON_POLICY_CONCURRENCY_CAP,
            f"concurrency {concurrency} above policy cap {policy['max_total_concurrency']}",
        )
        return evaluation

    cpu_count = resources["cpu_count"]
    if cpu_count is None:
        refuse(REASON_MISSING_CPU_EVIDENCE, "cpu_count evidence is null")
        return evaluation
    if projected_cpu > cpu_count:
        refuse(
            REASON_CPU_CAP_EXCEEDED,
            f"projected CPU slots {projected_cpu} exceed cpu_count {cpu_count}",
        )
        return evaluation

    available_ram = resources["available_ram_mib"]
    if available_ram is None:
        refuse(REASON_MISSING_RAM_EVIDENCE, "available_ram_mib evidence is null")
        return evaluation
    capacity = available_ram - policy["min_memory_headroom_mib"]
    if capacity < 0:
        refuse(
            REASON_RAM_EVIDENCE_INSUFFICIENT,
            f"available RAM {available_ram} MiB below mandatory headroom "
            f"{policy['min_memory_headroom_mib']} MiB",
        )
        return evaluation
    if projected_ram > capacity:
        refuse(
            REASON_RAM_HEADROOM_REQUIRED,
            f"projected peak RAM {projected_ram} MiB exceeds capacity "
            f"{capacity} MiB after headroom",
        )
        return evaluation

    evaluation["admissible"] = True
    return evaluation


def advise(request: object) -> dict:
    """Validate a request and return the deterministic concurrency rung advisory."""

    clean = validate_request(request)
    project = clean["project"]
    base_sha = clean["base_sha"]
    policy = clean["policy"]
    resources = clean["resources"]
    batch = clean["batch"]
    rungs = clean["rungs"]

    try:
        request_sha = provenance_digest(request)
    except (TypeError, ValueError, RecursionError):
        raise Refusal("REQUEST_NOT_CANONICAL", "request")

    evaluations = [_evaluate_rung(rung, policy, resources, batch) for rung in rungs]
    evaluations.sort(key=lambda evaluation: evaluation["rung_id"])

    unknowns = []
    if not rungs:
        unknowns.append(REASON_NO_RUNG_EVIDENCE)
    if resources["cpu_count"] is None:
        unknowns.append(REASON_MISSING_CPU_EVIDENCE)
    if resources["available_ram_mib"] is None:
        unknowns.append(REASON_MISSING_RAM_EVIDENCE)

    admissible = [evaluation for evaluation in evaluations if evaluation["admissible"]]
    counts = {
        "rungs": len(evaluations),
        "admissible": len(admissible),
        "disqualified": len(evaluations) - len(admissible),
    }

    recommendation = None
    if unknowns:
        verdict = VERDICT_UNKNOWN
        reason = unknowns[0]
    elif admissible:
        best = max(admissible, key=lambda item: (item["concurrency"], ))
        ties = sorted(
            item["rung_id"]
            for item in admissible
            if item["concurrency"] == best["concurrency"]
        )
        selected = next(item for item in admissible if item["rung_id"] == ties[0])
        verdict = VERDICT_RECOMMENDED
        reason = REASON_RECOMMENDATION_AVAILABLE
        recommendation = {
            "rung_id": selected["rung_id"],
            "concurrency": selected["concurrency"],
            "waves": selected["waves"],
            "projected_peak_ram_mib": selected["projected_peak_ram_mib"],
            "projected_cpu_slots": selected["projected_cpu_slots"],
            "memory_headroom_remaining_mib": (
                resources["available_ram_mib"] - selected["projected_peak_ram_mib"]
            ),
        }
    else:
        verdict = VERDICT_NO_ADMISSIBLE_RUNG
        reason = None

    policy_sha = provenance_digest(policy)
    batch_sha = provenance_digest(batch)
    rungs_sha = ladder_digest(rungs)

    body = {
        "schema": OUTPUT_SCHEMA,
        "verdict": verdict,
        "reason": reason,
        "unknowns": unknowns,
        "project": project,
        "base_sha": base_sha,
        "policy_sha256": policy_sha,
        "batch_sha256": batch_sha,
        "rungs_sha256": rungs_sha,
        "request_sha256": request_sha,
        "policy": policy,
        "batch": batch,
        "evaluations": evaluations,
        "counts": counts,
        "recommendation": recommendation,
    }
    body["advisory_sha256"] = provenance_digest(
        {
            "schema": OUTPUT_SCHEMA,
            "verdict": verdict,
            "reason": reason,
            "unknowns": unknowns,
            "counts": counts,
            "evaluations": evaluations,
            "recommendation": recommendation,
        }
    )
    body["report_sha256"] = provenance_digest(body)
    return body


def assess(request: object) -> dict:
    """Alias of :func:`advise` for uniform module entry points."""

    return advise(request)


def render_json(report: object) -> str:
    """Canonical JSON rendering of a report dictionary."""

    return canonical_json(report)
