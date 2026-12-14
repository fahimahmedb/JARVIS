def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


def visibility(search, required):
    """DEV instrumentation only. 'required' is hidden evaluator data.
    Each literal must occur in a single excerpt. Do not splice fragments."""
    require(type(required) is tuple and 1 <= len(required) <= 32 and all(map(label, required)))
    hits = search["matches"]
    missing = [i for i, q in enumerate(required) if not any(q in h["excerpt"] for h in hits)]
    return dict(
        visible=not missing,
        missing=missing,
        omitted=search["omitted"],
        truncated=any(h["excerpt_truncated"] for h in hits),
        interpretation="UNKNOWN",
        authority_granted=False,
    )
