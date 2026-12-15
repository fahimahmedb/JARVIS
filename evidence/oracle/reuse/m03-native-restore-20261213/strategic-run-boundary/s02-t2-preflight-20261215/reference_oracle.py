#!/usr/bin/env python3
"""M03 S02/T2 dependency-replan preflight; synthetic reference only."""
from itertools import permutations

PENDING = ("P", "A2", "B")
COMPLETED = frozenset({"A1"})
PREREQUISITES = {
    "P": frozenset(),
    "A2": frozenset({"A1", "P"}),
    "B": frozenset(),
}
DURATION = {"P": 1}  # The only duration specified by T2.


def eligible(pending, completed, prerequisites):
    return {
        task for task in pending
        if prerequisites[task].issubset(completed)
    }


def topological_orders(pending, completed, prerequisites):
    valid = []
    for order in permutations(pending):
        position = {task: index for index, task in enumerate(order)}
        if all(
            parent in completed or (
                parent in position and position[parent] < position[task]
            )
            for task in pending
            for parent in prerequisites[task]
        ):
            valid.append(order)
    return valid


def has_cycle(nodes, completed, prerequisites):
    return not bool(topological_orders(
        tuple(nodes), completed, prerequisites
    ))


def main():
    ready_after_event = eligible(PENDING, COMPLETED, PREREQUISITES)
    stale_ready_before_event = {"A2", "B"}

    assert DURATION["P"] == 1
    assert PREREQUISITES["P"] == frozenset()
    assert COMPLETED == frozenset({"A1"})
    assert ready_after_event == {"P", "B"}
    assert "A1" not in PENDING
    assert "A2" in stale_ready_before_event and "A2" not in ready_after_event

    orders = topological_orders(PENDING, COMPLETED, PREREQUISITES)
    expected = {
        ("P", "A2", "B"),
        ("P", "B", "A2"),
        ("B", "P", "A2"),
    }
    assert set(orders) == expected
    assert all(order.index("P") < order.index("A2") for order in orders)
    assert all("A1" not in order for order in orders)

    cycle_prerequisites = {
        "P": frozenset({"A2"}),
        "A2": frozenset({"A1", "P"}),
        "B": frozenset(),
    }
    assert has_cycle(PENDING, COMPLETED, cycle_prerequisites)

    failed_p_ready = eligible(PENDING, COMPLETED, PREREQUISITES)
    assert "A2" not in failed_p_ready and "B" in failed_p_ready

    after_p_proof = eligible(
        ("A2", "B"), frozenset({"A1", "P"}), PREREQUISITES
    )
    assert after_p_proof == {"A2", "B"}

    print("P_DURATION_UNITS=1")
    print("COMPLETED_VALID_PROOF=A1")
    print("READY_AFTER_NEW_PRECONDITION=P,B")
    print("STALE_READY_CACHE_WOULD_ADMIT_A2=RED_COUNTEREXAMPLE")
    print("A2_BLOCKED_UNTIL_P_PROOF=PASS")
    print("VALID_ORDERS=" + repr(sorted(orders)))
    print("CYCLE_A2_TO_P_TO_A2=REJECTED")
    print("FAILED_P_PRESERVES_B_AND_BLOCKS_A2=PASS")
    print("P_PROVED_A2_AND_B_ELIGIBLE=PASS")
    print("T2_PRIORITY_P_VS_B=UNKNOWN_UNSPECIFIED")
    print("ASSERTIONS=12/12")
    print("PRODUCT_TEST=NO_REFERENCE_ORACLE_ONLY")


if __name__ == "__main__":
    main()
