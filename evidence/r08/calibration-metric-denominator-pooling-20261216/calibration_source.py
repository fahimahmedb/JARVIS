def calibration(rows, thresholds):
    """All assigned forced predictions with labels, before abstention. Score must
    be fitted out of sample. Refusal costs here refer to a simulated threshold."""

    def prob(x):
        return type(x) in (float, int) and 0 <= x <= 1 and isfinite(x)

    require(
        type(rows) is tuple
        and 1 <= len(rows) <= 100000
        and type(thresholds) is tuple
        and 1 <= len(thresholds) <= 100
        and all(map(prob, thresholds))
    )
    for p, correct, answerable in rows:
        require(
            prob(p)
            and type(correct) is bool
            and type(answerable) is bool
            and (answerable or not correct)
        )
    table = []
    for t in thresholds:
        answered = [ok for p, ok, _ in rows if p >= t]
        table.append(
            dict(
                threshold=t,
                coverage=len(answered) / len(rows),
                risk=1 - mean(answered) if answered else None,
                false_refusals=sum(p < t and a for p, _, a in rows),
                correct_abstentions=sum(p < t and not a for p, _, a in rows),
                successes=sum(answered) + sum(p < t and not a for p, _, a in rows),
            )
        )
    return dict(brier=mean((p - y) ** 2 for p, y, _ in rows), curve=table)
