"""Source-derived counterexample for the Qwen tool-gate slot guard.

Copied verbatim from tools/qwen_tool_gate.py at blob
9bdafafe0aae5e95a4bcf35544f2454ac0a04842 (check_slots + require/Block helpers).
This confirms current behavior; it does not call any runtime.
"""
class Block(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise Block(reason)

def check_slots(slots):
    require(isinstance(slots,list) and len(slots)==1,"SLOT_COUNT")
    require(isinstance(slots[0],dict),"SLOT_ENTRY")
    n=slots[0].get("n_ctx")
    require(type(n) is int and n>=64000,"CONTEXT_TOO_SMALL")
    return n

def main():
    cases = [
        ("idle", {"id": 0, "n_ctx": 65536, "is_processing": False}),
        ("busy", {"id": 0, "n_ctx": 65536, "is_processing": True}),
    ]
    results = []
    for name, slot in cases:
        try:
            n = check_slots([slot])
            outcome = f"ACCEPTED n_ctx={n} is_processing={slot['is_processing']}"
        except Block as exc:
            outcome = f"BLOCKED reason={exc}"
        results.append((name, outcome))
        print(f"case={name} {outcome}")
    assert results[0][1].startswith("ACCEPTED")
    assert results[1][1].startswith("ACCEPTED")
    print("finding=CONFIRMED_BUSY_SLOT_ACCEPTED")
    print("scope=EXTRACTED_HELPER_ONLY_NO_RUNTIME_NO_HTTP")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
