"""DEV only: compose structural discrimination with existing value allocation."""
from astra2.science import discriminate, predict
from astra2.strategy import label, natural, require
from astra3.allocation import allocate, Option, Probe, valid


def causal_route(models, observed, options, experiments, *, expected_worlds,
                 scope_attested, left, reserve, seen, depth, objective,
                 confirmed, current, running):
    """Experiments map name -> (intervention, read, cap, fee, signature).
    Costs and utility tables are supplied independently; structural predictions
    are conditional on the supplied rival models, not evidence of truth.
    No intervention is executed here.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra):
        return dict(base, status=status, **extra)
    if running is False:
        return end('STOP')
    if (running is not True or confirmed is not True or current is not True
            or scope_attested is not True or objective != 'maximin'):
        return end('UNKNOWN')
    try:
        require(type(expected_worlds) is tuple and 1 <= len(expected_worlds) <= 12
                and all(map(label, expected_worlds)) and len(set(expected_worlds)) == len(expected_worlds)
                and type(models) is dict and models.keys() == set(expected_worlds)
                and type(options) is dict and 1 <= len(options) <= 12
                and type(experiments) is dict and len(experiments) <= 6
                and not (options.keys() & experiments.keys())
                and all(map(label, options)) and all(map(label, experiments)))
        require(all(type(o) is Option and valid(o.cap) and type(o.net) is dict
                    and o.net.keys() == models.keys()
                    and all(type(v) is int and abs(v) <= 10**9 for v in o.net.values())
                    for o in options.values()))
        for intervention, read, cap, fee, signature in experiments.values():
            require(type(intervention) is dict and all(type(v) is bool for v in intervention.values())
                    and label(read) and valid(cap) and natural(fee) and label(signature))
        result = discriminate(models, observed, {}, 0)
        if result['status'] == 'MODEL_MISS':
            return end('MODEL_MISS')
        worlds = tuple(result['compatible'])
        require(worlds and result['status'] == 'CONDITIONAL_ONLY')
        opts = {k: Option({w:o.net[w] for w in worlds}, o.cap) for k,o in options.items()}
        probes = {name: Probe({w:int(predict(models[w], intervention)[read]) for w in worlds},
                              cap, fee, signature)
                  for name,(intervention,read,cap,fee,signature) in experiments.items()}
        advice = allocate(worlds, opts, probes, left=left, reserve=reserve, seen=seen,
                          depth=depth, objective=objective, confirmed=confirmed,
                          current=current, running=running)
        require(advice['execution_authorized'] is False)
        return end(advice['status'], compatible=worlds, advice=advice)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return end('UNKNOWN')
