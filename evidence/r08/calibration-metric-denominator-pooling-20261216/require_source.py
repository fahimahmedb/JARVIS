def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)
