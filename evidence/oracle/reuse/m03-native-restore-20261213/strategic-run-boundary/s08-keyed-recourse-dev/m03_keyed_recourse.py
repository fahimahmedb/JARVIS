"""S08 DEV handoff to existing Astra recourse; no action or new solver."""


def compare_recourse(*, worlds, utilities, switch_costs, signal_id, signal,
                     objective, objective_version, snapshot_id, confirmed,
                     current, running, recourse_fn):
    """Bind names across one attested scenario table and one future signal.

    Utilities are total final outcomes from the same origin; a switch debit
    includes sunk loss, None forbids a transition, staying costs zero.
    All utilities/debits share one caller-attested unit. Names and flags are
    not authentication or evidence of actual reversibility. Advisory only.
    """
    unknown = dict(status="UNKNOWN", execution_authorized=False)
    if running is False:
        return dict(unknown, status="STOP")
    if (running is not True or confirmed is not True or current is not True
            or type(objective) is not str or objective != "maximin"
            or not callable(recourse_fn)):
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
                           or (type(v) is str and v == "?") for v in signal.values())
                or type(utilities) is not dict or not 1 <= len(utilities) <= 12
                or not all(label(k) for k in utilities)
                or type(switch_costs) is not dict or switch_costs.keys() != utilities.keys()):
            return unknown
        names = tuple(sorted(utilities))
        values, costs = {}, {}
        for name in names:
            row, fees = utilities[name], switch_costs[name]
            if (type(row) is not dict or row.keys() != keys
                    or not all(type(v) is int and abs(v) <= 10**9 for v in row.values())
                    or type(fees) is not dict or fees.keys() != utilities.keys()
                    or any(v is not None and (type(v) is not int or not 0 <= v <= 10**9)
                           for v in fees.values())
                    or fees[name] != 0):
                return unknown
            values[name] = tuple(row[w] for w in ordered)
            costs[name] = {k: fees[k] for k in names}
        result = recourse_fn(values, costs, tuple(signal[w] for w in ordered),
                            confirmed=confirmed, current=current, running=running)
        if (result["status"] != "DEV_ADVICE" or result["execution_authorized"] is not False
                or type(result["by_commitment"]) is not dict
                or result["by_commitment"].keys() != utilities.keys()):
            return unknown
        return dict(status="DEV_ADVICE", execution_authorized=False, objective=objective,
                    objective_version=objective_version, snapshot_id=snapshot_id,
                    signal_id=signal_id, worlds=ordered, by_commitment=result["by_commitment"])
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return unknown
