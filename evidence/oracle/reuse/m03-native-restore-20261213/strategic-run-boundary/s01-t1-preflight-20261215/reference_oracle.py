#!/usr/bin/env python3
"""M03 S01/T1 preflight oracle; synthetic reference only, not a product test."""
from itertools import permutations


def enumerate_serial(tasks, enforce_deadlines=True):
    """Enumerate serial, non-preemptive topological schedules at earliest start."""
    feasible = []
    for order in permutations(tasks):
        finish = {}
        timeline = []
        now = 0
        valid = True
        for task_id in order:
            task = tasks[task_id]
            if any(parent not in finish for parent in task["after"]):
                valid = False
                break
            start = max([now, task["release"]] + [finish[p] for p in task["after"]])
            end = start + task["duration"]
            if enforce_deadlines and end > task["deadline"]:
                valid = False
                break
            finish[task_id] = end
            timeline.append((task_id, start, end))
            now = end
        if valid:
            feasible.append((order, timeline))
    return feasible


def make_tasks(a_deadline, b_deadline, a1_release=0):
    return {
        "A1": {"duration": 2, "release": a1_release, "deadline": a_deadline, "after": []},
        "A2": {"duration": 2, "release": 0, "deadline": a_deadline, "after": ["A1"]},
        "B1": {"duration": 2, "release": 0, "deadline": b_deadline, "after": []},
    }


def main():
    nominal = enumerate_serial(make_tasks(5, 8))
    swapped = enumerate_serial(make_tasks(8, 3))
    blocked_all = enumerate_serial(make_tasks(5, 8, a1_release=2), enforce_deadlines=True)
    blocked_best_effort = enumerate_serial(make_tasks(5, 8, a1_release=2), enforce_deadlines=False)

    assert [order for order, _ in nominal] == [("A1", "A2", "B1")]
    assert [order for order, _ in swapped] == [("B1", "A1", "A2")]
    assert blocked_all == []
    b_first = next(timeline for order, timeline in blocked_best_effort if order == ("B1", "A1", "A2"))
    assert b_first == [("B1", 0, 2), ("A1", 2, 4), ("A2", 4, 6)]

    # Counterfactual only: if B1 is preemptible and A1 unblocks at t=1,
    # the schedule can preserve both deadlines. This is not assumed by T1.
    preemptive = [("B1", 0, 1), ("A1", 1, 3), ("A2", 3, 5), ("B1", 5, 6)]
    assert preemptive[-1][2] <= 8 and preemptive[2][2] <= 5

    print("NOMINAL_FEASIBLE", nominal)
    print("SWAPPED_PRIORITY_CONSTRAINT_FEASIBLE", swapped)
    print("BLOCKED_NONPREEMPTIVE_ALL_DEADLINES", blocked_all)
    print("BLOCKED_NONPREEMPTIVE_B_FIRST", b_first)
    print("COUNTERFACTUAL_PREEMPTIVE_RELEASE_T1", preemptive)
    print("ASSERTIONS=5/5")
    print("PRODUCT_TEST=NO_REFERENCE_ORACLE_ONLY")


if __name__ == "__main__":
    main()
