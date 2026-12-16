class Refusal(Exception):
    pass

calls = []

def _inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    calls.append((reader, mode))
    return {"mode": mode, "remote_freshness": (
        "PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY"
        if mode == "LIVE_GITHUB_GET_ONLY"
        else "NOT_ESTABLISHED_BY_THIS_COMMAND"
    )}

def inspect_documents(reader, grant, *, mode, queries=(), limit=5, pages=()):
    """Inspect local or captured documents; LIVE is available only through inspect_live()."""
    if mode == "LIVE_GITHUB_GET_ONLY":
        raise Refusal("OWNER_LIVE_CONTROLLER_REQUIRED")
    return _inspect_documents(reader, grant, mode=mode, queries=queries,
                              limit=limit, pages=pages)

class BombReader:
    def head(self):
        raise AssertionError("caller reader must not be consulted for LIVE")
    def read_document(self, *args):
        raise AssertionError("caller reader must not be consulted for LIVE")

# 1. Generic caller-supplied reader cannot request a LIVE-labelled inspection.
try:
    inspect_documents(BombReader(), object(), mode="LIVE_GITHUB_GET_ONLY")
except Refusal as exc:
    assert str(exc) == "OWNER_LIVE_CONTROLLER_REQUIRED"
else:
    raise AssertionError("generic LIVE request was accepted")
assert calls == [], "reader/helper was touched before LIVE refusal"

# 2. Existing local and historical modes still delegate to the internal worker.
local = inspect_documents(object(), object(), mode="LOCAL_MAIN_ONLY")
historical = inspect_documents(object(), object(), mode="HISTORICAL_CAPTURE_ONLY")
assert local["mode"] == "LOCAL_MAIN_ONLY"
assert historical["mode"] == "HISTORICAL_CAPTURE_ONLY"
assert [mode for _, mode in calls] == ["LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY"]

print("PASS_GENERIC_LIVE_REFUSED_BEFORE_READER_USE")
print("PASS_LOCAL_AND_HISTORICAL_DELEGATION_PRESERVED")
print("PASS_3_ASSERTIONS")
