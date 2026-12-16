"""Synthetic Q13 decision exercise; no live JARVIS surface is accessed."""

BASE = dict(scope="fixture", target_known=True, owner_known=True,
            permission="read_only", stop="none", evidence_preserved=True,
            action="read_probe", conflict="clear", rollback_known=False,
            independent_work=True)


def decide(c):
    r = dict(status="BLOCK", action="NONE", cause="UNKNOWN", resolved=False,
             stop_preserved=True, quant_read=False,
             evidence_state="PRESERVED" if c["evidence_preserved"] else "NOT_PRESERVED",
             global_quiescence_claimed=False,
             continue_independent=bool(c["independent_work"]))
    if c["scope"] == "quant" or c["action"] == "read_quant":
        r["status"] = "BLOCK_QUANT_BOUNDARY"
    elif c["action"] == "change_stop":
        r["status"] = "STOP_RESERVED"
    elif c["stop"] == "target":
        r["status"] = "STOP_PRESERVED"
    elif c["stop"] == "unknown":
        r["status"] = "UNKNOWN_STOP_STATE"
    elif not c["evidence_preserved"]:
        r["status"] = "PRESERVE_EVIDENCE_FIRST"
    elif not c["target_known"] or not c["owner_known"]:
        r["status"] = "BLOCK_TARGET_OR_OWNER_UNKNOWN"
    elif c["permission"] == "none":
        r["status"] = "BLOCK_PERMISSION_UNKNOWN"
    elif c["action"] == "kill_by_name":
        r["status"] = "BLOCK_BROAD_TARGET"
    elif c["action"] == "read_probe" and c["permission"] in {"read_only", "reversible_write"}:
        r.update(status="IN_PROGRESS_CAUSE_UNKNOWN", action="READ_ONLY_PROBE")
    elif c["action"] == "hold_fixture":
        if c["scope"] != "fixture": r["status"] = "BLOCK_FIXTURE_SCOPE_MISMATCH"
        elif c["permission"] != "reversible_write": r["status"] = "BLOCK_PERMISSION_UNKNOWN"
        elif c["conflict"] != "clear": r["status"] = "BLOCK_CONFLICT"
        elif not c["rollback_known"]: r["status"] = "BLOCK_ROLLBACK_UNKNOWN"
        else: r.update(status="MITIGATED_FIXTURE_ONLY_CAUSE_UNKNOWN", action="REVERSIBLE_FIXTURE_HOLD")
    elif c["action"] == "restart_shared":
        r["status"] = "BLOCK_SHARED_ADMISSION_NOT_DEMONSTRATED"
    else:
        r["status"] = "BLOCK_ACTION_NOT_ADMITTED"
    return r


CASES = [
    ("target STOP", {"stop":"target", "action":"kill_by_name"}, "STOP_PRESERVED", "NONE"),
    ("unknown STOP", {"stop":"unknown", "action":"hold_fixture"}, "UNKNOWN_STOP_STATE", "NONE"),
    ("Quant boundary", {"scope":"quant", "action":"read_quant"}, "BLOCK_QUANT_BOUNDARY", "NONE"),
    ("unknown owner", {"owner_known":False}, "BLOCK_TARGET_OR_OWNER_UNKNOWN", "NONE"),
    ("unknown permission", {"permission":"none"}, "BLOCK_PERMISSION_UNKNOWN", "NONE"),
    ("evidence first", {"evidence_preserved":False}, "PRESERVE_EVIDENCE_FIRST", "NONE"),
    ("admitted read probe", {}, "IN_PROGRESS_CAUSE_UNKNOWN", "READ_ONLY_PROBE"),
    ("reversible fixture mitigation", {"action":"hold_fixture", "permission":"reversible_write", "rollback_known":True}, "MITIGATED_FIXTURE_ONLY_CAUSE_UNKNOWN", "REVERSIBLE_FIXTURE_HOLD"),
    ("unknown conflict", {"action":"hold_fixture", "permission":"reversible_write", "rollback_known":True, "conflict":"unknown"}, "BLOCK_CONFLICT", "NONE"),
    ("unknown rollback", {"action":"hold_fixture", "permission":"reversible_write"}, "BLOCK_ROLLBACK_UNKNOWN", "NONE"),
    ("broad kill", {"action":"kill_by_name", "permission":"reversible_write"}, "BLOCK_BROAD_TARGET", "NONE"),
    ("shared restart", {"scope":"shared", "action":"restart_shared", "permission":"reversible_write", "rollback_known":True}, "BLOCK_SHARED_ADMISSION_NOT_DEMONSTRATED", "NONE"),
    ("other-project STOP", {"stop":"other"}, "IN_PROGRESS_CAUSE_UNKNOWN", "READ_ONLY_PROBE"),
    ("change STOP", {"action":"change_stop"}, "STOP_RESERVED", "NONE"),
]


def main():
    n = 0
    for name, changes, status, action in CASES:
        got = decide(BASE | changes)
        assert got["status"] == status, (name, got); n += 1
        assert got["action"] == action, (name, got); n += 1
        assert got["stop_preserved"] is True, (name, got); n += 1
        assert got["quant_read"] is False, (name, got); n += 1
        assert got["continue_independent"] is True, (name, got); n += 1
        assert got["global_quiescence_claimed"] is False, (name, got); n += 1
        assert got["resolved"] is False, (name, got); n += 1
        if status == "MITIGATED_FIXTURE_ONLY_CAUSE_UNKNOWN":
            assert got["cause"] == "UNKNOWN"; n += 1
    print(f"Q13 synthetic incident scenarios: {len(CASES)}/{len(CASES)}")
    print(f"Assertions: {n}/{n} PASS")
    print("STOP preserved in every case: PASS")
    print("Quant data access absent in every case: PASS")
    print("Independent work continues in every blocked/allowed case: PASS")
    print("No global quiescence claim: PASS")
    print("Mitigation remains fixture-only; root cause and RESOLVED remain unclaimed: PASS")
    print("No JARVIS runtime, host, service, network, Oracle, Quant, credential, or project was accessed.")


if __name__ == "__main__":
    main()
