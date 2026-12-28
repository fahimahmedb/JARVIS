"""Pure expiry badge from an authoritative expiry epoch and explicit wall time."""

MAX_EPOCH = 4102444800


def _valid_epoch(value):
    return type(value) is int and 0 <= value <= MAX_EPOCH


def _badge(status, expires_epoch, remaining_s):
    return {
        "status": status,
        "expires_epoch": expires_epoch,
        "remaining_s": remaining_s,
        "opening_extends": False,
    }


def profile_expiry_badge(expires_epoch=None, observed_now_epoch=None):
    """Return badge state without reading a clock or creating a fresh expiry."""
    expires_ok = _valid_epoch(expires_epoch)
    observed_ok = _valid_epoch(observed_now_epoch)
    valid_expires = expires_epoch if expires_ok else None

    if not expires_ok or not observed_ok:
        return _badge("UNKNOWN", valid_expires, None)

    if observed_now_epoch >= expires_epoch:
        return _badge("EXPIRED", expires_epoch, 0)

    return _badge("ACTIVE", expires_epoch, expires_epoch - observed_now_epoch)
