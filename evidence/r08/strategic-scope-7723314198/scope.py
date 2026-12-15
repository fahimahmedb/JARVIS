"""DEV comparison: separate global reference regret from admissible regret."""
from astra2.strategy import alternatives, label, require


def compare_scope(utilities, eligible, *, worlds, unit, snapshot, objective_version,
                  scope_attested, confirmed, current, running):
    """A descriptive companion only, not a replacement for direction.revise.
    Caller supplies comparable utility and current eligibility for every option.
    Never infer authority, reversibility, preference, or option preservation.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **extra):
        return dict(base, status=status, **extra)
    if running is False:
        return end('STOP')
    if running is not True or confirmed is not True or current is not True or scope_attested is not True:
        return end('UNKNOWN')
    try:
        require(type(worlds) is tuple and 1 <= len(worlds) <= 32
                and all(map(label,worlds)) and len(set(worlds))==len(worlds)
                and all(map(label,(unit,snapshot,objective_version)))
                and type(utilities) is dict and 1 <= len(utilities) <= 256
                and all(type(v) is tuple and len(v)==len(worlds) for v in utilities.values())
                and type(eligible) is dict and eligible.keys()==utilities.keys()
                and all(type(v) is bool for v in eligible.values()))
        full = alternatives(utilities)
        subset = {k:v for k,v in utilities.items() if eligible[k]}
        if not subset:
            return end('BLOCK', excluded=sorted(utilities))
        local = alternatives(subset)
        # Same global ideal, restricted selection; keep only admissible nondominated ties.
        best_global = min(full['regret'][k] for k in subset)
        global_ref = sorted(k for k in local['frontier'] if full['regret'][k]==best_global)
        return end('DEV_COMPARISON_ONLY', full=full, admissible=local,
                   global_reference_regret={k:full['regret'][k] for k in subset},
                   global_reference_best=global_ref,
                   scope_material=set(global_ref)!=set(local['minimax_regret']),
                   worst_gap=max(full['worst'].values())-max(local['worst'].values()),
                   regret_gap=best_global-min(full['regret'].values()),
                   excluded=sorted(set(utilities)-subset.keys()),
                   scope=(unit,snapshot,objective_version,worlds))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return end('UNKNOWN')
