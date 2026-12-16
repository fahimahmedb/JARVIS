"""DEV only; check per-row classification and same-snapshot signal coherence."""
from source import Read, delayed, premortem, response


def checked_delayed(reads, definitions, outcomes, *, as_of, frozen, independent):
    flags = dict(as_of=as_of, frozen=frozen, independent=independent)
    if independent is not True or frozen is not True:
        return response('UNKNOWN')
    try:
        if type(reads) is not tuple or not 1 <= len(reads) <= 256:
            return response('UNKNOWN')
        contradiction = False
        for read in reads:
            if type(read) is not Read:
                return response('UNKNOWN')
            if read.report.get('status') == 'STOP':
                # Preserve source STOP/validation order; no scoring on a STOP.
                return delayed(reads, definitions, outcomes, **flags)
            rows = read.report['risk_by_id']
            if type(definitions) is not dict or rows.keys() != definitions.keys() or not 1 <= len(definitions) <= 64:
                return response('UNKNOWN')
            observed = {}
            for k, row in rows.items():
                node, signal, consequence, mitigation, deadline, reversible = definitions[k]
                value = row['signal_observed']
                if value is not None and type(value) is not bool:
                    return response('UNKNOWN')
                if signal in observed and observed[signal] is not value:
                    contradiction = True
                observed[signal] = value
                obs = {} if value is None else {signal: value}
                # The status is independent of edges; do not use this graph for impact.
                expected = premortem({node: ()}, {k: definitions[k]}, obs, read.when)[k]['status']
                if type(row['status']) is not str or row['status'] != expected:
                    contradiction = True
        if contradiction:
            return response('UNKNOWN')
        return delayed(reads, definitions, outcomes, **flags)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return response('UNKNOWN')
