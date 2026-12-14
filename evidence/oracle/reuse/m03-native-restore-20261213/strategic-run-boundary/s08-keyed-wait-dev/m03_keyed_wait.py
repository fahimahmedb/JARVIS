"""S08 DEV adapter: bind scenario and option identities to existing Astra wait_value.
No observation, scheduler, model, permission, persistent state or external effect.
"""


def compare_wait(*, worlds, now_options, later_options, signal_id, signal,
                 delay_cost, slack, delay, objective, objective_version,
                 snapshot_id, confirmed, current, running, wait_value_fn):
    """All tables and the signal must describe the same attested named worlds.

    Option identities may differ after waiting (e.g. expiry). Utilities are in
    one caller-attested unit; delay_cost is a utility debit outside later values.
    slack and delay use one time unit. maximin must be explicitly selected.
    The caller, not this adapter, establishes authority and provenance.
    """
    unknown = dict(status="UNKNOWN", execution_authorized=False)
    if running is False:
        return dict(unknown, status="STOP")
    if (running is not True or confirmed is not True or current is not True
            or type(objective) is not str or objective != "maximin"
            or not callable(wait_value_fn)):
        return unknown

    def label(x):
        return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())

    try:
        if (type(worlds) is not tuple or not 1 <= len(worlds) <= 12
                or not all(label(x) for x in worlds)
                or len(set(worlds)) != len(worlds)
                or not all(label(x) for x in (signal_id, objective_version, snapshot_id))):
            return unknown
        keys = set(worlds)
        ordered = tuple(sorted(worlds))
        if (type(signal) is not dict or signal.keys() != keys
                or not all((type(v) is int and v in (0, 1))
                           or (type(v) is str and v == "?") for v in signal.values())):
            return unknown

        def table(rows):
            if (type(rows) is not dict or not 1 <= len(rows) <= 12
                    or not all(label(k) for k in rows)):
                raise ValueError("options")
            names = tuple(sorted(rows))
            values = []
            for k in names:
                row = rows[k]
                if (type(row) is not dict or row.keys() != keys
                        or not all(type(v) is int and abs(v) <= 10**9 for v in row.values())):
                    raise ValueError("worlds")
                values.append(tuple(row[w] for w in ordered))
            return names, tuple(values)

        before, now = table(now_options)
        after, later = table(later_options)
        codes = tuple(signal[w] for w in ordered)
        result = wait_value_fn(now, later, codes, delay_cost, slack=slack,
                               delay=delay, confirmed=confirmed, current=current, running=running)
        if result["execution_authorized"] is not False:
            return unknown
        if result["status"] not in ("DEV_ADVICE", "BLOCK_WAIT"):
            return unknown
        direct = result["direct"]
        out = dict(status=result["status"], execution_authorized=False,
                   objective=objective, objective_version=objective_version,
                   snapshot_id=snapshot_id, worlds=ordered, direct=direct,
                   direct_options=tuple(k for k, row in zip(before, now) if min(row) == direct))
        if result["status"] == "BLOCK_WAIT":
            return out

        # Astra's positional output is only meaningful with the exact ordered
        # post-delay table and the one signal used above. Never expose indices
        # as if they were durable IDs (or apply a later index to the now table).
        def choice(pair):
            kind, i = pair
            if type(i) is not int or i < 0:
                raise ValueError("index")
            if kind == "direct" and i < len(after):
                return (kind, after[i])
            if kind == "observe" and i == 0:
                return (kind, signal_id)
            raise ValueError("choice")

        def policy(node):
            mapped = dict(node)
            mapped["optima"] = tuple(choice(pair) for pair in node["optima"])
            mapped["branches"] = tuple(
                (choice(("observe", i))[1], value,
                 tuple((obs, policy(child)) for obs, child in groups))
                for i, value, groups in node["branches"])
            return mapped

        if result["later"]["execution_authorized"] is not False:
            return unknown
        delta = result["delta"]
        return dict(out, delta=delta, signal_gain=result["signal_gain"],
                    comparison="WAIT_POSITIVE" if delta > 0 else
                    "ACT_NOW_POSITIVE" if delta < 0 else "TIED",
                    later=policy(result["later"]))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return unknown
