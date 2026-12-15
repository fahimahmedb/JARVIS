"""DEV: retain joint world/fault-mode uncertainty using Astra's allocator."""
from allocation import allocate, Option, Probe
from astra2.strategy import label, require


def joint_allocate(worlds, modes, options, probes, *, scope_attested, **flags):
    """All cells must be supplied, including mode-dependent utility and cost scope.
    Caller independently establishes the relevant worlds/modes and predictions.
    No probability, calibration, observation or execution is inferred here.
    """
    base = dict(execution_authorized=False, promotion=False)
    if flags.get('running') is False:
        return dict(base, status='STOP')
    try:
        require(scope_attested is True and type(worlds) is tuple and type(modes) is tuple
                and 1 <= len(worlds)*len(modes) <= 12 and all(map(label, worlds+modes))
                and len(set(worlds)) == len(worlds) and len(set(modes)) == len(modes)
                and type(options) is dict and type(probes) is dict)
        cells = tuple((w,m) for w in sorted(worlds) for m in sorted(modes))
        expected = set(cells)
        # Collision-free names; do not concatenate user-supplied identifiers.
        ids = {cell:str(i) for i,cell in enumerate(cells)}
        require(all(type(o) is Option and type(o.net) is dict and o.net.keys()==expected
                    for o in options.values())
                and all(type(p) is Probe and type(p.outcomes) is dict and p.outcomes.keys()==expected
                        for p in probes.values()))
        opts = {k:Option({ids[c]:o.net[c] for c in cells},o.cap) for k,o in options.items()}
        obs = {k:Probe({ids[c]:p.outcomes[c] for c in cells},p.cap,p.fee,p.signature)
               for k,p in probes.items()}
        out = allocate(tuple(ids.values()),opts,obs,**flags)
        require(out['execution_authorized'] is False)
        return dict(base,status=out['status'],advice=out,scenario_map=tuple((ids[c],*c) for c in cells))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return dict(base,status='UNKNOWN')
