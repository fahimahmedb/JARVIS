"""DEV only: joint support encoding shared by scalar and five-resource advisers."""
from information import advise
from allocation import allocate, Option, Probe
from astra2.strategy import label


def expand_support(values, signals, support):
    """Pure extraction from R08 aa90e15; same domain, returns None on invalid."""
    if not (type(values) is tuple and 1 <= len(values) <= 12
            and type(values[0]) is tuple and 1 <= len(values[0]) <= 12
            and type(signals) is tuple and len(signals) <= 6
            and type(support) is tuple and len(support) == len(values[0])):
        return None
    n, m = len(values[0]), len(signals)
    if not all(type(row) is tuple and len(row) == n
               and all(type(x) is int and abs(x) <= 10**9 for x in row)
               for row in values):
        return None
    if not all(type(s) is tuple and len(s) == 2
               and type(s[0]) is tuple and len(s[0]) == n
               and type(s[1]) is int and 0 <= s[1] <= 10**9
               and all((type(x) is int and x in (0, 1))
                       or (type(x) is str and x == "?") for x in s[0])
               for s in signals):
        return None
    expanded = []
    for w, vectors in enumerate(support):
        if not (type(vectors) is tuple and 1 <= len(vectors) <= 12
                and all(type(v) is tuple and len(v) == m
                        and all(type(bit) is int and bit in (0, 1) for bit in v)
                        for v in vectors)):
            return None
        if len(set(vectors)) != len(vectors):
            return None
        for j, (codes, _) in enumerate(signals):
            required = {0, 1} if codes[w] == "?" else {codes[w]}
            if {v[j] for v in vectors} != required:
                return None
        expanded.extend((w, v) for v in vectors)
        if len(expanded) > 12:
            return None
    utilities = tuple(tuple(row[w] for w, _ in expanded) for row in values)
    observations = tuple((tuple(v[j] for _, v in expanded), fee)
                         for j, (_, fee) in enumerate(signals))
    return utilities, observations, len(expanded)


def gate(support_confirmed, support_current, confirmed, current, running, objective):
    if running is False:
        return "STOP"
    if not (running is True and confirmed is True and current is True
            and support_confirmed is True and support_current is True
            and type(objective) is str and objective == "maximin"):
        return "UNKNOWN"
    return None


def joint_advice(values, signals, support, budget, reserve, *,
                 support_confirmed, support_current, confirmed, current, running,
                 objective, depth=2):
    status = gate(support_confirmed, support_current, confirmed, current, running, objective)
    if status:
        return dict(status=status, execution_authorized=False)
    result = expand_support(values, signals, support)
    if result is None:
        return dict(status="UNKNOWN", execution_authorized=False)
    utilities, observations, _ = result
    return advise(utilities, observations, budget, reserve, confirmed=confirmed,
                  current=current, running=running, objective=objective, depth=depth)


def joint_allocate(worlds, options, probes, support, *, left, reserve, seen, depth,
                   support_confirmed, support_current, confirmed, current, running,
                   objective):
    def end(status):
        return dict(status=status, execution_authorized=False)

    status = gate(support_confirmed, support_current, confirmed, current, running, objective)
    if status:
        return end(status)
    if not (type(worlds) is tuple and 1 <= len(worlds) <= 12 and all(map(label, worlds))
            and len(set(worlds)) == len(worlds)
            and type(options) is dict and 1 <= len(options) <= 12 and all(map(label, options))
            and type(probes) is dict and len(probes) <= 6 and all(map(label, probes))
            and not (options.keys() & probes.keys())
            and all(type(a) is Option and type(a.net) is dict and a.net.keys() == set(worlds)
                    for a in options.values())
            and all(type(p) is Probe and type(p.outcomes) is dict and p.outcomes.keys() == set(worlds)
                    for p in probes.values())):
        return end("UNKNOWN")
    # Support vectors are ordered by the sorted probe IDs, not caller insertion order.
    names = tuple(sorted(probes))
    values = tuple(tuple(a.net[w] for w in worlds) for a in options.values())
    signals = tuple((tuple(probes[k].outcomes[w] for w in worlds), probes[k].fee) for k in names)
    result = expand_support(values, signals, support)
    if result is None:
        return end("UNKNOWN")
    utilities, observations, count = result
    latent = tuple(f"latent-{i}" for i in range(count))
    opts = {k: Option(dict(zip(latent, row)), a.cap)
            for (k, a), row in zip(options.items(), utilities)}
    obs = {k: Probe(dict(zip(latent, codes)), probes[k].cap, fee, probes[k].signature)
           for k, (codes, fee) in zip(names, observations)}
    return allocate(latent, opts, obs, left=left, reserve=reserve, seen=seen, depth=depth,
                    objective=objective, confirmed=confirmed, current=current, running=running)
