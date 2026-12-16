from fractions import Fraction


def pool_metrics(strata):
    """Pool per-origin sufficient statistics using each metric's denominator.

    Input tuple entries are (origin_label, n, brier_sum, answered_n, errors_n).
    This helper is a DEV candidate only; it does not assert source independence.
    """
    if type(strata) is not tuple or not 1 <= len(strata) <= 64:
        raise ValueError("invalid strata")
    seen = set()
    total_n = 0
    total_answered = 0
    total_errors = 0
    total_brier = Fraction(0, 1)
    by_origin = {}
    for item in strata:
        if type(item) is not tuple or len(item) != 5:
            raise ValueError("invalid stratum tuple")
        origin, n, brier_sum, answered, errors = item
        if type(origin) is not str or not origin or origin in seen:
            raise ValueError("invalid or duplicate origin label")
        if type(n) is not int or n <= 0:
            raise ValueError("invalid population count")
        if type(brier_sum) is not Fraction or brier_sum < 0 or brier_sum > n:
            raise ValueError("invalid Brier sum")
        if type(answered) is not int or not 0 <= answered <= n:
            raise ValueError("invalid answered count")
        if type(errors) is not int or not 0 <= errors <= answered:
            raise ValueError("invalid error count")
        seen.add(origin)
        total_n += n
        total_answered += answered
        total_errors += errors
        total_brier += brier_sum
        by_origin[origin] = {
            "n": n,
            "answered": answered,
            "errors": errors,
            "brier": brier_sum / n,
            "coverage": Fraction(answered, n),
            "risk": Fraction(errors, answered) if answered else None,
        }
    return {
        "n": total_n,
        "answered": total_answered,
        "errors": total_errors,
        "brier": total_brier / total_n,
        "coverage": Fraction(total_answered, total_n),
        "risk": Fraction(total_errors, total_answered) if total_answered else None,
        "by_origin": by_origin,
    }
