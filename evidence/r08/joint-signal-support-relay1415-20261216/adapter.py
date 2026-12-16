"""DEV only: encode attested joint signal support for the unchanged Astra adviser."""
from information import advise


def joint_advice(values, signals, support, budget, reserve, *,
                 support_confirmed, support_current, confirmed, current, running,
                 objective, depth=2):
    def end(status):
        return dict(status=status, execution_authorized=False)

    if running is False:
        return end("STOP")
    if not (running is True and confirmed is True and current is True
            and support_confirmed is True and support_current is True
            and type(objective) is str and objective == "maximin"):
        return end("UNKNOWN")
    if not (type(values) is tuple and 1 <= len(values) <= 12
            and type(values[0]) is tuple and 1 <= len(values[0]) <= 12
            and type(signals) is tuple and len(signals) <= 6
            and type(support) is tuple and len(support) == len(values[0])):
        return end("UNKNOWN")
    n, m = len(values[0]), len(signals)
    if not all(type(row) is tuple and len(row) == n
               and all(type(x) is int and abs(x) <= 10**9 for x in row)
               for row in values):
        return end("UNKNOWN")
    if not all(type(s) is tuple and len(s) == 2
               and type(s[0]) is tuple and len(s[0]) == n
               and type(s[1]) is int and 0 <= s[1] <= 10**9
               and all((type(x) is int and x in (0, 1))
                       or (type(x) is str and x == "?") for x in s[0])
               for s in signals):
        return end("UNKNOWN")
    expanded = []
    for w, vectors in enumerate(support):
        if not (type(vectors) is tuple and 1 <= len(vectors) <= 12
                and all(type(v) is tuple and len(v) == m
                        and all(type(bit) is int and bit in (0, 1) for bit in v)
                        for v in vectors)):
            return end("UNKNOWN")
        if len(set(vectors)) != len(vectors):
            return end("UNKNOWN")
        for j, (codes, _) in enumerate(signals):
            required = {0, 1} if codes[w] == "?" else {codes[w]}
            if {v[j] for v in vectors} != required:
                return end("UNKNOWN")
        expanded.extend((w, v) for v in vectors)
        if len(expanded) > 12:
            return end("UNKNOWN")
    utilities = tuple(tuple(row[w] for w, _ in expanded) for row in values)
    observations = tuple((tuple(v[j] for _, v in expanded), fee)
                         for j, (_, fee) in enumerate(signals))
    return advise(utilities, observations, budget, reserve, confirmed=confirmed,
                  current=current, running=running, objective=objective, depth=depth)
