"""DEV advisory: fixed-snapshot expiry frontier, not a future truth claim.

Uses the existing corroborate contract. No authority or new acceptance gate.
"""


def expiry_frontier(key, claims, versions, *, now, minimum, roots, verified,
                    snapshot_attested, running):
    out = dict(execution_authorized=False, promotion=False, current=None,
               first_loss=None, last_supported_witness=None, loss_status=None)
    if running is False:
        return dict(out, status="STOP")
    if running is not True:
        return dict(out, status="UNKNOWN")
    if type(versions) is not dict or type(roots) is not dict:
        return dict(out, status="UNKNOWN")
    versions, roots = versions.copy(), roots.copy()

    def at(t):
        return corroborate(key, claims, versions, now=t, minimum=minimum,
                           roots=roots, verified=verified)

    current = at(now)
    out["current"] = current
    if snapshot_attested is not True:
        return dict(out, status="UNKNOWN")
    if current["status"] != "SUPPORTED":
        return dict(out, status="NOT_APPLICABLE")
    expiries = sorted({c.valid_until for c in claims if c.key == key and c.visible
                       and c.valid_until > now and versions.get(c.source) == c.version})
    if not expiries:
        return dict(out, status="UNKNOWN")
    # Every active claim only disappears. The independent-witness condition
    # cannot be regained on a currently supported, otherwise fixed snapshot.
    lo, hi = 0, len(expiries) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        s = at(expiries[mid])["status"]
        if s == "SUPPORTED":
            lo = mid + 1
        elif s in ("INSUFFICIENT", "SHARED_ORIGIN"):
            hi = mid
        else:
            return dict(out, status="UNKNOWN")
    first = expiries[lo]
    before, after = at(first - 1), at(first)
    if before["status"] != "SUPPORTED" or after["status"] not in ("INSUFFICIENT", "SHARED_ORIGIN"):
        return dict(out, status="UNKNOWN")
    return dict(out, status="FIXED_SNAPSHOT_ONLY", first_loss=first,
                last_supported_witness=before["witness"], loss_status=after["status"])
