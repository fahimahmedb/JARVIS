#!/usr/bin/env python3
"""PR5 design-attachment witness. Runs only wholly fabricated rows; not a scorer."""
from collections import defaultdict
from hashlib import sha256
import json

ARMS = ("baseline", "candidate")
SEEDS = (101, 202, 303)
IDENTITY = ("family", "campaign", "split", "prompt", "fixture", "rubric",
            "treatment", "attempt")
SHARED = ("prompt", "fixture", "rubric")
ROW_FIELDS = {"mission", "seed", "arm", "outcome", *IDENTITY}
STATUSES = ("SUCCESS", "SYSTEM_FAILURE", "EXTERNAL_CANCELLATION")
COUNT_SCOPE = "COUNTS_ONLY_NOT_QUALIFICATION"


def digest(*parts):
    return sha256(json.dumps(parts, separators=(",", ":"), ensure_ascii=True)
                  .encode("ascii")).hexdigest()


def key(row):
    return row["mission"], row["seed"], row["arm"]


def fixture():
    # Build invented assignments before fabricating outcomes. Plan immutability and
    # independent custody are assumptions of this DEV toy, not authenticated here.
    expected, observed = {}, []
    for family in range(6):
        misses = 2 if family == 0 else 1
        for index in range(12):
            mission = f"synthetic-{family}-{index:02}"
            for seed in SEEDS:
                for arm in ARMS:
                    frozen = {
                        "mission": mission, "seed": seed, "arm": arm,
                        "family": family, "campaign": "invented-dev-epoch-1",
                        "split": "synthetic-dev-only",
                        **{field: digest(mission, field) for field in SHARED},
                        "treatment": digest("invented-treatment", arm),
                        "attempt": digest("scheduled-attempt", mission, seed, arm),
                    }
                    expected[key(frozen)] = frozen
                    status = "SYSTEM_FAILURE" if index < misses and arm == "candidate" else "SUCCESS"
                    observed.append({**frozen, "outcome": status})
    return expected, observed


def inspect_grid(expected, rows):
    """Only structure, not real collection/provenance or equality to frozen plan."""
    joined = {}
    seen_attempts = set()
    for row in rows:
        if (type(row) is not dict or set(row) != ROW_FIELDS
                or type(row["mission"]) is not str or type(row["seed"]) is not int
                or type(row["arm"]) is not str or type(row["outcome"]) is not str
                or row["outcome"] not in STATUSES
                or type(row["attempt"]) is not str or not row["attempt"]):
            return "UNKNOWN_ROW"
        slot = key(row)
        if slot not in expected or slot in joined or row["attempt"] in seen_attempts:
            return "UNKNOWN_DUPLICATE_OR_UNPLANNED_SLOT"
        joined[slot] = row
        seen_attempts.add(row["attempt"])
    return joined if len(joined) == len(expected) else "UNKNOWN_MISSING_SLOT"


def summarize(joined):
    missions = defaultdict(list)
    failures = 0
    cancellations = 0
    for (mission, seed, arm), row in joined.items():
        failures += arm == "candidate" and row["outcome"] == "SYSTEM_FAILURE"
        cancellations += row["outcome"] == "EXTERNAL_CANCELLATION"
        if arm == "candidate":
            missions[(mission, row["family"])].append(row["outcome"])
    if cancellations:
        return ("UNKNOWN_EXTERNAL_CANCELLATION", cancellations, failures)
    counts = [0] * 6
    for (_mission, family), statuses in missions.items():
        counts[family] += len(statuses) == 3 and all(s == "SUCCESS" for s in statuses)
    # Counts below intentionally do not evaluate Wilson, VETO, or human comparison.
    return (COUNT_SCOPE, sum(counts), tuple(counts), failures)


def weak(expected, rows):
    """Stylized control: no comparison with the frozen values, only consistency."""
    observed = inspect_grid(expected, rows)
    if type(observed) is str:
        return (observed,)
    by_mission = {}
    for (mission, _seed, _arm), row in observed.items():
        values = tuple(row[field] for field in SHARED)
        if by_mission.setdefault(mission, values) != values:
            return ("UNKNOWN_INCONSISTENT_PAIR",)
    return summarize(observed)


def pinned(expected, rows):
    observed = inspect_grid(expected, rows)
    if type(observed) is str:
        return (observed,)
    for slot, frozen in expected.items():
        if any(type(observed[slot][f]) is not type(frozen[f])
               or observed[slot][f] != frozen[f] for f in IDENTITY):
            return ("UNKNOWN_PLAN_DRIFT",)
    return summarize(observed)


def alter(rows, predicate, **changes):
    return [{**row, **changes} if predicate(row) else row for row in rows]


def run_cases():
    expected, rows = fixture()
    nominal = (COUNT_SCOPE, 65, (10, 11, 11, 11, 11, 11), 21)
    one_failure = (COUNT_SCOPE, 64, (9, 11, 11, 11, 11, 11), 22)
    same_mission = lambda r: r["mission"] == "synthetic-0-02"
    specific = lambda r: same_mission(r) and r["seed"] == 101 and r["arm"] == "candidate"
    failed = alter(rows, specific, outcome="SYSTEM_FAILURE")
    replacement = alter(failed, specific, attempt=digest("unscheduled-retry"), outcome="SUCCESS")
    cancellation = alter(rows, specific, outcome="EXTERNAL_CANCELLATION")
    one_drift = alter(rows, specific, fixture=digest("cross-arm-revision"))
    both_drift = alter(rows, same_mission, prompt=digest("post-freeze-revision"))
    other_campaign = alter(rows, lambda r: True, campaign="invented-dev-epoch-2")
    cases = [
        ("nominal", rows, pinned, nominal),
        ("reverse_row_order", list(reversed(rows)), pinned, nominal),
        ("same_valid_grid_weak", rows, weak, nominal),
        ("extra_real_system_failure", failed, pinned, one_failure),
        ("retry_replacement_weak", replacement, weak, nominal),
        ("retry_replacement_pinned", replacement, pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("one_arm_drift_weak", one_drift, weak, ("UNKNOWN_INCONSISTENT_PAIR",)),
        ("one_arm_drift_pinned", one_drift, pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("common_revision_weak", both_drift, weak, nominal),
        ("common_revision_pinned", both_drift, pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("rubric_change_pinned", alter(rows, same_mission, rubric=digest("new-evaluation")),
         pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("whole_campaign_relabelled_weak", other_campaign, weak, nominal),
        ("whole_campaign_relabelled_pinned", other_campaign, pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("treatment_relabelled", alter(rows, specific, treatment=digest("other-condition")),
         pinned, ("UNKNOWN_PLAN_DRIFT",)),
        ("external_cancellation_not_replaced", cancellation, pinned,
         ("UNKNOWN_EXTERNAL_CANCELLATION", 1, 21)),
        ("external_cancellation_and_system_failure",
         alter(cancellation, lambda r: key(r) == ("synthetic-0-03", 101, "candidate"),
               outcome="SYSTEM_FAILURE"), pinned, ("UNKNOWN_EXTERNAL_CANCELLATION", 1, 22)),
        ("unknown_outcome", alter(rows, specific, outcome="UNKNOWN"), pinned, ("UNKNOWN_ROW",)),
        ("outcome_type_invalid", alter(rows, specific, outcome=True), pinned, ("UNKNOWN_ROW",)),
        ("seed_type_invalid", alter(rows, specific, seed="101"), pinned, ("UNKNOWN_ROW",)),
        ("missing_slot", rows[1:], pinned, ("UNKNOWN_MISSING_SLOT",)),
        ("duplicated_slot_replacing_another_slot", rows[1:] + rows[1:2], pinned,
         ("UNKNOWN_DUPLICATE_OR_UNPLANNED_SLOT",)),
        ("unscheduled_seed", alter(rows, specific, seed=404), pinned,
         ("UNKNOWN_DUPLICATE_OR_UNPLANNED_SLOT",)),
        ("attempt_id_reuse_across_arms", alter(rows, specific, attempt=
          expected[("synthetic-0-02", 101, "baseline")]["attempt"]), pinned,
         ("UNKNOWN_DUPLICATE_OR_UNPLANNED_SLOT",)),
        ("coercible_but_wrong_family_type", alter(rows, specific, family=False), pinned,
         ("UNKNOWN_PLAN_DRIFT",)),
    ]
    for name, grid, judge, wanted in cases:
        got = judge(expected, grid)
        assert got == wanted, (name, got, wanted)
        print(name, json.dumps(got, separators=(",", ":")))

    def wrong_value(field, row):
        if field == "family":
            return (row[field] + 1) % 6
        return digest("unscheduled-value", row["mission"], row["seed"], row["arm"], field)

    single_assertions = 0
    for index, row in enumerate(rows):
        for field in IDENTITY:
            altered = rows.copy()
            altered[index] = {**row, field: wrong_value(field, row)}
            assert pinned(expected, altered) == ("UNKNOWN_PLAN_DRIFT",), (index, field)
            single_assertions += 1
    common_assertions = 0
    for mission in sorted({r["mission"] for r in rows}):
        for field in SHARED:
            altered = alter(rows, lambda r: r["mission"] == mission,
                            **{field: digest(mission, "common-drift", field)})
            assert weak(expected, altered) == nominal, (mission, field)
            assert pinned(expected, altered) == ("UNKNOWN_PLAN_DRIFT",), (mission, field)
            common_assertions += 1
    assert (len(rows), len(cases), single_assertions, common_assertions) == (432, 24, 3456, 216)
    print("SLOTS=432 FIXED_CASES=24 SINGLE_FIELD_CASES=3456 COMMON_DRIFT_CASES=216")
    print("PASS_SCOPE_PROSPECTIVE_DESIGN_ATTACHMENT_ONLY")


if __name__ == "__main__":
    run_cases()
