"""M02 TI08 deadline semantics reference fixture; not a production clock verifier."""
from math import isfinite


UNKNOWN = "UNKNOWN"
PASS_DEADLINE = "PASS_DEADLINE"
FAIL_DEADLINE = "FAIL_DEADLINE"
UNKNOWN_SOFT_POLICY = "UNKNOWN_SOFT_POLICY"
SOFT_MISS_PRE_REGISTERED_PENALTY = "SOFT_MISS_PRE_REGISTERED_PENALTY"


def _valid_timestamp(value):
    if type(value) is int:
        return True
    if type(value) is float:
        return isfinite(value)
    return False


def classify_deadline(
    deadline_kind,
    deadline_at,
    finished_at,
    *,
    clock_trusted,
    finish_verified,
    soft_penalty_preregistered=False,
):
    """Classify a synthetic deadline fixture from declared evidence flags.

    The booleans are fixture inputs, not authenticated attestations. A real
    consumer must bind them to independently verifiable clock/finish evidence.
    """
    if deadline_kind not in ("HARD", "SOFT"):
        return UNKNOWN
    if clock_trusted is not True or finish_verified is not True:
        return UNKNOWN
    if not _valid_timestamp(deadline_at) or not _valid_timestamp(finished_at):
        return UNKNOWN

    missed = finished_at > deadline_at
    if deadline_kind == "HARD":
        return FAIL_DEADLINE if missed else PASS_DEADLINE
    if missed:
        if soft_penalty_preregistered is True:
            return SOFT_MISS_PRE_REGISTERED_PENALTY
        return UNKNOWN_SOFT_POLICY
    return PASS_DEADLINE
