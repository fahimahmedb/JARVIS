"""Synthetic-only completeness and schedule validator for M03 S01/T1 fixtures.

This is not a scheduler and does not infer missing assumptions. It validates
explicit fixture inputs and a caller-supplied schedule only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

TASK_IDS = ("A1", "A2", "B1")


def validate_fixture(case: object) -> tuple[str, tuple[str, ...]]:
    """Return FIXTURE_COMPLETE only when every T1 assumption is explicit."""
    if not isinstance(case, Mapping):
        return "UNKNOWN_FIXTURE_INPUTS", ("case",)

    required = (
        "case_id",
        "blocked",
        "a1_release",
        "b1_release",
        "capacity",
        "preemption_policy",
        "a_deadline",
        "b_deadline",
        "durations",
    )
    missing = tuple(sorted(key for key in required if key not in case))
    if missing:
        return "UNKNOWN_FIXTURE_INPUTS", missing

    if not isinstance(case["case_id"], str) or not case["case_id"].strip():
        return "INVALID_FIXTURE", ("case_id",)
    if case["blocked"] is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("blocked",)
    if type(case["blocked"]) is not bool:
        return "INVALID_FIXTURE", ("blocked",)
    if case["a1_release"] is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("a1_release",)
    if type(case["a1_release"]) is not int or case["a1_release"] < 0:
        return "INVALID_FIXTURE", ("a1_release",)
    if case["blocked"] and case["a1_release"] == 0:
        return "INVALID_FIXTURE", ("blocked_requires_positive_a1_release",)
    if not case["blocked"] and case["a1_release"] != 0:
        return "INVALID_FIXTURE", ("unblocked_requires_zero_a1_release",)
    if case["b1_release"] is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("b1_release",)
    if type(case["b1_release"]) is not int or case["b1_release"] < 0:
        return "INVALID_FIXTURE", ("b1_release",)
    if case["capacity"] is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("capacity",)
    if type(case["capacity"]) is not int or case["capacity"] < 1:
        return "INVALID_FIXTURE", ("capacity",)
    if case["capacity"] != 1:
        return "UNSUPPORTED_FIXTURE_SCOPE", ("capacity",)

    policy = case["preemption_policy"]
    if policy is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("preemption_policy",)
    if not isinstance(policy, Mapping):
        return "INVALID_FIXTURE", ("preemption_policy_shape",)
    missing_policy = tuple(sorted(task_id for task_id in TASK_IDS if task_id not in policy))
    if missing_policy:
        return "UNKNOWN_FIXTURE_INPUTS", tuple(f"preemption_policy.{task_id}" for task_id in missing_policy)
    if set(policy) != set(TASK_IDS):
        return "INVALID_FIXTURE", ("preemption_policy_extra_keys",)
    unknown_policy = tuple(sorted(task_id for task_id in TASK_IDS if policy[task_id] is None))
    if unknown_policy:
        return "UNKNOWN_FIXTURE_INPUTS", tuple(f"preemption_policy.{task_id}" for task_id in unknown_policy)
    if any(type(policy[task_id]) is not bool for task_id in TASK_IDS):
        return "INVALID_FIXTURE", ("preemption_policy_values",)

    for key in ("a_deadline", "b_deadline"):
        if case[key] is None:
            return "UNKNOWN_FIXTURE_INPUTS", (key,)
        if type(case[key]) is not int or case[key] < 0:
            return "INVALID_FIXTURE", (key,)

    durations = case["durations"]
    if durations is None:
        return "UNKNOWN_FIXTURE_INPUTS", ("durations",)
    if not isinstance(durations, Mapping):
        return "INVALID_FIXTURE", ("durations_shape",)
    missing_durations = tuple(sorted(task_id for task_id in TASK_IDS if task_id not in durations))
    if missing_durations:
        return "UNKNOWN_FIXTURE_INPUTS", tuple(f"durations.{task_id}" for task_id in missing_durations)
    if set(durations) != set(TASK_IDS):
        return "INVALID_FIXTURE", ("durations_extra_keys",)
    unknown_durations = tuple(sorted(task_id for task_id in TASK_IDS if durations[task_id] is None))
    if unknown_durations:
        return "UNKNOWN_FIXTURE_INPUTS", tuple(f"durations.{task_id}" for task_id in unknown_durations)
    if any(type(durations[key]) is not int or durations[key] <= 0 for key in TASK_IDS):
        return "INVALID_FIXTURE", ("durations_values",)

    return "FIXTURE_COMPLETE", ()


def validate_schedule(case: object, schedule: object) -> tuple[str, tuple[str, ...]]:
    """Validate one supplied schedule; never search for or infer a schedule."""
    fixture_status, fixture_detail = validate_fixture(case)
    if fixture_status != "FIXTURE_COMPLETE":
        return fixture_status, fixture_detail
    if not isinstance(schedule, Mapping) or set(schedule) != set(TASK_IDS):
        return "INVALID_SCHEDULE", ("schedule_shape",)

    intervals: list[tuple[int, int, str]] = []
    normalized: dict[str, list[tuple[int, int]]] = {}
    for task_id in TASK_IDS:
        segments = schedule[task_id]
        if not isinstance(segments, Sequence) or isinstance(segments, (str, bytes)) or not segments:
            return "INVALID_SCHEDULE", (f"segments:{task_id}",)
        if len(segments) > 1 and not case["preemption_policy"][task_id]:
            return "PREEMPTION_POLICY_VIOLATION", (task_id,)

        clean: list[tuple[int, int]] = []
        for segment in segments:
            if not isinstance(segment, Sequence) or isinstance(segment, (str, bytes)) or len(segment) != 2:
                return "INVALID_SCHEDULE", (f"interval:{task_id}",)
            start, end = segment
            if type(start) is not int or type(end) is not int or start < 0 or end <= start:
                return "INVALID_SCHEDULE", (f"interval_values:{task_id}",)
            clean.append((start, end))
            intervals.append((start, end, task_id))
        if clean != sorted(clean):
            return "INVALID_SCHEDULE_ORDER", (task_id,)
        normalized[task_id] = clean

        total = sum(end - start for start, end in clean)
        if total != case["durations"][task_id]:
            return "DURATION_MISMATCH", (task_id,)

    release_times = {"A1": case["a1_release"], "A2": 0, "B1": case["b1_release"]}
    for task_id in TASK_IDS:
        if any(start < release_times[task_id] for start, _ in normalized[task_id]):
            return "RELEASE_VIOLATION", (task_id,)

    ordered = sorted(intervals)
    for previous, current in zip(ordered, ordered[1:]):
        if current[0] < previous[1]:
            return "RESOURCE_OVERLAP", (previous[2], current[2])

    a1_finish = max(end for _, end in normalized["A1"])
    a2_start = min(start for start, _ in normalized["A2"])
    if a2_start < a1_finish:
        return "DEPENDENCY_VIOLATION", ("A1", "A2")

    if max(end for _, end in normalized["A1"]) > case["a_deadline"]:
        return "DEADLINE_MISS", ("A1",)
    if max(end for _, end in normalized["A2"]) > case["a_deadline"]:
        return "DEADLINE_MISS", ("A2",)
    if max(end for _, end in normalized["B1"]) > case["b_deadline"]:
        return "DEADLINE_MISS", ("B1",)

    return "SCHEDULE_VALID", ()
