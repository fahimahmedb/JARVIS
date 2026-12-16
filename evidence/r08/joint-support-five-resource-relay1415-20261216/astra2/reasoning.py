from .strategy import natural, require


def fits(remaining, reserve, cost):
    """Tokens, calls, wall ms, all inclusive of coordination. No implied conversion."""
    require(
        all(
            type(v) is tuple and len(v) == 3 and all(map(natural, v))
            for v in (remaining, reserve, cost)
        )
    )
    return all(r >= s + c for r, s, c in zip(remaining, reserve, cost))


