"""DEV only: compile corroborated evidence into the existing Probe contract."""
from astra2.evidence import reconcile
from astra2.strategy import label, natural, require
from astra3.team import corroborate
from astra3.allocation import Probe, valid


def probe_from_claims(worlds, keys, claims, versions, *, now, minimum, roots,
                      verified, cap, fee, signature):
    """keys is the controller's independently bound world/instrument map.
    '?' preserves both possible outcomes. Agreement is not ground truth.
    All acquisition and checking costs must already be accounted for upstream.
    """
    base = dict(execution_authorized=False, promotion=False)
    try:
        require(type(worlds) is tuple and 1 <= len(worlds) <= 12
                and all(map(label, worlds)) and len(set(worlds)) == len(worlds)
                and type(keys) is dict and keys.keys() == set(worlds)
                and all(map(label, keys.values())) and len(set(keys.values())) == len(worlds)
                and natural(now) and type(minimum) is int and 2 <= minimum <= 14
                and valid(cap) and natural(fee) and label(signature))
        outcomes, evidence = {}, {}
        for w in worlds:
            key = keys[w]
            result = corroborate(key, claims, versions, now=now, minimum=minimum,
                                 roots=roots, verified=verified)
            status = result['status']
            value = '?'
            if status == 'SUPPORTED':
                values = reconcile(key, claims, versions, now, minimum)['counts']
                if len(values) == 1 and next(iter(values)) in ('0', '1'):
                    value = int(next(iter(values)))
                else:
                    status = 'UNREPRESENTABLE'
            outcomes[w] = value
            evidence[w] = status
        return dict(base, status='DEV_TABLE', probe=Probe(outcomes, cap, fee, signature),
                    evidence=evidence)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return dict(base, status='UNKNOWN')
