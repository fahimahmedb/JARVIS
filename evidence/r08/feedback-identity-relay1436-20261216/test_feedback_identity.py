"""Frozen prospective diagnostic. Does not run the predecessor suite."""
import itertools
from regime import Adviser
from feedback_identity import BoundAdviser


def state(a):
    return tuple(a.history), a.cooldown, a.probe, a.pending


def snapshot(a):
    return a.epoch, a.sequence, a.pending, state(a.adviser)


def rejects(a, f):
    before = snapshot(a)
    try:
        f()
    except ValueError:
        assert snapshot(a) == before
    else:
        raise AssertionError("expected rejection")


def main():
    raw = Adviser()
    assert raw.decide()
    raw.complete(2)
    assert raw.decide()
    raw.complete(2)  # delayed duplicate, not the current -3
    try:
        raw.complete(-3)
    except ValueError:
        assert tuple(raw.history) == (2, 2)
    else:
        raise AssertionError("RED absent")
    print("RED=duplicate_accepted_current_rejected history=(2,2)")

    bound = BoundAdviser("target")
    first, active = bound.decide()
    assert active
    bound.complete(first, 2)
    second, active = bound.decide()
    assert active
    rejects(bound, lambda: bound.complete(first, 2))
    bound.complete(second, -3)
    assert tuple(bound.adviser.history) == (2, -3)
    print("GREEN=duplicate_rejected_current_accepted history=(2,-3)")

    sequences = steps = wrong_epoch = stale = 0
    for n in range(1, 7):
        for seq in itertools.product((-2, 0, 2), repeat=n):
            base, candidate = Adviser(), BoundAdviser("ordered")
            old = None
            for u in seq:
                expected = base.decide()
                identity, actual = candidate.decide()
                assert actual == expected and state(candidate.adviser) == state(base)
                rejects(candidate, lambda: candidate.complete(("foreign", identity[1]), u))
                wrong_epoch += 1
                if old is not None:
                    rejects(candidate, lambda: candidate.complete(old, u))
                    stale += 1
                value = u if actual else None
                base.complete(value)
                candidate.complete(identity, value)
                assert state(candidate.adviser) == state(base)
                old = identity
                steps += 1
            sequences += 1
    print(f"ordered_sequences={sequences} steps={steps} wrong_epoch={wrong_epoch} stale={stale}")

    a = BoundAdviser("guards")
    rejects(a, lambda: a.complete(("guards", 1), 0))
    identity, active = a.decide()
    assert active
    for bad in (None, True, 1.0, "1"):
        rejects(a, lambda: a.complete(identity, bad))
    for bad in (("guards", True), ("guards", 1.0), ("guards", 0),
                ("guards", 2), ["guards", 1], None, ("guards",)):
        rejects(a, lambda: a.complete(bad, 0))
    rejects(a, a.decide)  # missing feedback leaves pending; no progress claim
    a.complete(identity, -2)
    for _ in range(3):
        i, active = a.decide()
        assert active
        a.complete(i, -2)
    i, active = a.decide()
    assert not active
    rejects(a, lambda: a.complete(i, -2))
    a.complete(i)
    rejects(a, lambda: a.complete(i))
    print("guards=15/15; missing feedback blocks next advisory decision")

    one, two = BoundAdviser("reused"), BoundAdviser("reused")
    i, _ = one.decide()
    j, _ = two.decide()
    assert i == j
    two.complete(i, 2)
    assert tuple(two.adviser.history) == (2,)
    print("LIMIT=epoch_reuse_accepts_foreign_identity; external uniqueness required")
    print("RESULT=PASS_SCOPE_R08_FEEDBACK_IDENTITY_DEV")


if __name__ == "__main__":
    main()
