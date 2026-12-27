"""Bounded plan-shape verifier for the exact M04 observation schedule."""
from __future__ import annotations

MAX_OBSERVATIONS = 128
_SPEC_KEYS = {"path", "queries"}


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def schedule(specs, counts):
    """Return the ordered M04 page/search schedule without performing work."""
    _need(type(specs) is list, "specs must be a list")
    _need(type(counts) is list, "counts must be a list")
    _need(len(specs) == len(counts), "specs/counts length mismatch")

    seen_paths = set()
    normalized = []
    total = 0
    for spec, count in zip(specs, counts):
        _need(type(spec) is dict, "spec must be a dict")
        _need(set(spec) == _SPEC_KEYS, "spec must contain exactly path and queries")
        path = spec["path"]
        queries = spec["queries"]
        _need(type(path) is str, "path must be a string")
        _need(path not in seen_paths, "duplicate path")
        seen_paths.add(path)
        _need(type(count) is int and count > 0, "count must be a positive integer")
        _need(type(queries) is list, "queries must be a list")
        _need(all(type(q) is str for q in queries), "queries must contain strings")
        _need(len(set(queries)) == len(queries), "duplicate query string")
        total += count + (1 if queries else 0)
        normalized.append((path, list(queries), count))

    _need(total <= MAX_OBSERVATIONS, "scheduled observations exceed 128")

    result = []
    for path, _, count in normalized:
        for index in range(count):
            result.append({"path": path, "index": index})
    for path, queries, _ in normalized:
        if queries:
            result.append({"path": path, "find_many": list(queries)})
    return result
