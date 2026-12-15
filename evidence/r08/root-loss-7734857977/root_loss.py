"""DEV single-root loss sensitivity; not an admission or proof of root truth."""


def diagnose(corroborate, key, claims, versions, *, now, minimum, roots,
             verified, running, current):
    base = dict(execution_authorized=False, promotion=False)
    if running is False:
        return dict(base, status="STOP")
    if running is not True or current is not True:
        return dict(base, status="UNKNOWN")
    try:
        if type(versions) is not dict or type(roots) is not dict:
            return dict(base, status="UNKNOWN")
        versions, roots = versions.copy(), roots.copy()
        args = dict(now=now, minimum=minimum, roots=roots, verified=verified)
        nominal = corroborate(key, claims, versions, **args)
        if nominal["status"] != "SUPPORTED":
            return dict(base, status="UNKNOWN" if nominal["status"] == "UNKNOWN"
                        else "NOMINAL_NOT_SUPPORTED", nominal=nominal)
        valid = tuple(c for c in claims if c.key == key and c.visible
                      and c.valid_until > now and versions.get(c.source) == c.version)
        # Every root listed for a basis is assumed necessary. No inference of
        # provenance, independence, substitute sources or live availability.
        universe = set().union(*(roots[c.basis] for c in valid))
        if not universe or len(universe) > 64:
            return dict(base, status="UNKNOWN", nominal=nominal)
        losses = {}
        for root in sorted(universe):
            remaining = tuple(c for c in valid if root not in roots[c.basis])
            losses[root] = corroborate(key, remaining, versions, **args)
        statuses = {x["status"] for x in losses.values()}
        status = ("UNKNOWN" if not statuses <= {"SUPPORTED", "SHARED_ORIGIN", "INSUFFICIENT"}
                  else "ROBUST_SINGLE_LOSS" if statuses == {"SUPPORTED"}
                  else "FRAGILE_SINGLE_LOSS")
        return dict(base, status=status, nominal=nominal, losses=losses,
                    critical_roots=tuple(k for k, v in losses.items()
                                         if v["status"] in {"SHARED_ORIGIN", "INSUFFICIENT"}))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return dict(base, status="UNKNOWN")
