"""M04: compact a verified answer without claiming independent executions."""
from dev.m04.bound_tool_advice import active
from dev.m04.scoped_documentary_advice import for_admitted_tool


def for_concise_named_tool(admitted, native_recheck, *, question, may_release):
    """Optional server projection, not a new receiver, proof or authorization.

    The full text evidence contract and scoped signature path stay unchanged.
    Within the same question/readback, several archive mentions with an
    identical expurgated claim provide one reason to show that claim. Keep
    distinct outcomes (including PASS + FAIL in an identity abstention).
    Select a stable verified anchor and never display an execution count.
    """
    view = for_admitted_tool(admitted, native_recheck, question=question, may_release=may_release)
    if view is None:
        return None
    support = {}
    for row in view["justifications"]:
        claim = (row["stage"], row["constat"])
        ref = row["ref"]
        locator = (ref["source"], ref["ligne"])
        earlier = support.get(claim)
        if earlier is None or locator < earlier[0]:
            support[claim] = (locator, row)
    if not active(may_release):
        return None
    return {**view, "justifications": [row for _, row in support.values()]}
