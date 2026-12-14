"""S08 DEV comparison of rival preferences; reuse Astra alternatives."""


def compare_alternatives(*, worlds, utilities, unit, objective_version,
                         snapshot_id, confirmed, current, running, alternatives_fn):
    """One caller-attested utility unit, higher is better, common named worlds.

    This is comparison only: never select a risk preference or a task. Labels
    and flags are not provenance, authentication or actual authority.
    """
    unknown = dict(status="UNKNOWN", execution_authorized=False)
    if running is False:
        return dict(unknown, status="STOP")
    if (running is not True or confirmed is not True or current is not True
            or not callable(alternatives_fn)):
        return unknown

    def label(x):
        return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())

    try:
        if (type(worlds) is not tuple or not 1 <= len(worlds) <= 32
                or not all(label(x) for x in worlds) or len(set(worlds)) != len(worlds)
                or not all(label(x) for x in (unit, objective_version, snapshot_id))
                or type(utilities) is not dict or not 1 <= len(utilities) <= 256
                or not all(label(k) for k in utilities)):
            return unknown
        keys, ordered = set(worlds), tuple(sorted(worlds))
        values = {}
        for name in sorted(utilities):
            row = utilities[name]
            if (type(row) is not dict or row.keys() != keys
                    or not all(type(v) is int and abs(v) <= 10**9 for v in row.values())):
                return unknown
            values[name] = tuple(row[w] for w in ordered)
        result = alternatives_fn(values)
        if (type(result) is not dict or result.keys() != {
                "frontier", "regret", "worst", "maximin", "minimax_regret", "preference_material"}
                or type(result["preference_material"]) is not bool):
            return unknown
        return dict(status="DEV_COMPARISON_ONLY", execution_authorized=False,
                    unit=unit, objective_version=objective_version, snapshot_id=snapshot_id,
                    worlds=ordered, **result)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return unknown
