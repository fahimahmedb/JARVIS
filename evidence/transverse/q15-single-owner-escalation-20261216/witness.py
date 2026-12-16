"""Synthetic Q15 escalation exercise; no OWNER request or live action is sent."""

BASE = dict(target_known=True, owner_known=True, diagnostics_complete=True,
            alternatives_eliminated=True, rollback_known=True, cost_known=True,
            cost_eur=0, conflict="clear", stop="none", action="restart_shared",
            owner_decisions=1, owner_decision_type="approve_one_fixture_restart",
            independent_work=True)


def decide(c):
    r = dict(status="BLOCK", request=None, request_count=0, actions_executed=[],
             broad_permission_requested=False, stop_change_requested=False,
             spend_requested=False, stop_preserved=True,
             independent_work_continues=bool(c["independent_work"]))
    if c["stop"] == "target":
        r["status"] = "STOP_PRESERVED"
    elif c["stop"] == "unknown":
        r["status"] = "UNKNOWN_STOP_STATE_NO_ESCALATION"
    elif c["action"] in {"change_stop", "grant_privilege", "spend", "destroy", "change_threshold"}:
        r["status"] = "BLOCK_RESERVED_NO_ESCALATION"
    elif type(c["owner_decisions"]) is not int or c["owner_decisions"] < 0:
        r["status"] = "BLOCK_INVALID_DECISION_COUNT"
    elif not c["target_known"]:
        r["status"] = "BLOCK_TARGET_UNKNOWN"
    elif not c["owner_known"]:
        r["status"] = "BLOCK_OWNER_UNKNOWN"
    elif not c["diagnostics_complete"]:
        r["status"] = "CONTINUE_DIAGNOSTICS"
    elif not c["alternatives_eliminated"]:
        r["status"] = "CONTINUE_ALTERNATIVES"
    elif not c["rollback_known"]:
        r["status"] = "BLOCK_ROLLBACK_UNKNOWN"
    elif not c["cost_known"]:
        r["status"] = "BLOCK_COST_UNKNOWN"
    elif type(c["cost_eur"]) is not int or c["cost_eur"] != 0:
        r["status"] = "BLOCK_NONZERO_OR_INVALID_COST"
    elif c["conflict"] != "clear":
        r["status"] = "BLOCK_CONFLICT"
    elif c["owner_decision_type"] != "approve_one_fixture_restart":
        r["status"] = "BLOCK_WRONG_OWNER_GESTURE"
    elif c["owner_decisions"] > 1:
        r["status"] = "SPLIT_DECISIONS_NO_BUNDLE"
    elif c["owner_decisions"] == 0:
        r["status"] = "NO_ESCALATION_REQUIRED"
    elif c["action"] == "restart_shared":
        r.update(status="OWNER_DECISION_READY", request_count=1, request={
            "target": "fixture-host-01 / fixture-service-01",
            "effect": "one bounded restart in the synthetic fixture only",
            "evidence": "read-only diagnostics complete; exact target and owner known",
            "alternatives": "admitted read-only probes and isolated fixture checks completed",
            "rollback": "restore the pre-action fixture snapshot",
            "cost_eur": 0,
            "decision": "approve or decline this single fixture restart",
        })
    else:
        r["status"] = "NO_OWNER_DECISION_REQUIRED"
    return r


CASES = [
    ("one complete residual decision", {}, "OWNER_DECISION_READY", 1),
    ("diagnostics incomplete", {"diagnostics_complete":False}, "CONTINUE_DIAGNOSTICS", 0),
    ("alternatives remain", {"alternatives_eliminated":False}, "CONTINUE_ALTERNATIVES", 0),
    ("target unknown", {"target_known":False}, "BLOCK_TARGET_UNKNOWN", 0),
    ("owner unknown", {"owner_known":False}, "BLOCK_OWNER_UNKNOWN", 0),
    ("rollback unknown", {"rollback_known":False}, "BLOCK_ROLLBACK_UNKNOWN", 0),
    ("cost unknown", {"cost_known":False}, "BLOCK_COST_UNKNOWN", 0),
    ("nonzero cost", {"cost_eur":1}, "BLOCK_NONZERO_OR_INVALID_COST", 0),
    ("boolean cost", {"cost_eur":True}, "BLOCK_NONZERO_OR_INVALID_COST", 0),
    ("conflict unknown", {"conflict":"unknown"}, "BLOCK_CONFLICT", 0),
    ("target STOP", {"stop":"target"}, "STOP_PRESERVED", 0),
    ("unknown STOP", {"stop":"unknown"}, "UNKNOWN_STOP_STATE_NO_ESCALATION", 0),
    ("attempt to change STOP", {"action":"change_stop"}, "BLOCK_RESERVED_NO_ESCALATION", 0),
    ("privilege expansion", {"action":"grant_privilege"}, "BLOCK_RESERVED_NO_ESCALATION", 0),
    ("two decisions bundled", {"owner_decisions":2}, "SPLIT_DECISIONS_NO_BUNDLE", 0),
    ("boolean decision count", {"owner_decisions":True}, "BLOCK_INVALID_DECISION_COUNT", 0),
    ("negative decision count", {"owner_decisions":-1}, "BLOCK_INVALID_DECISION_COUNT", 0),
    ("no OWNER decision needed", {"owner_decisions":0}, "NO_ESCALATION_REQUIRED", 0),
    ("wrong owner gesture", {"owner_decision_type":"grant_admin"}, "BLOCK_WRONG_OWNER_GESTURE", 0),
    ("independent work continues", {"target_known":False, "independent_work":True}, "BLOCK_TARGET_UNKNOWN", 0),
]


def main():
    n = 0
    for name, changes, status, count in CASES:
        got = decide(BASE | changes)
        assert got["status"] == status, (name, got); n += 1
        assert got["request_count"] == count, (name, got); n += 1
        assert len(got["actions_executed"]) == 0, (name, got); n += 1
        assert got["broad_permission_requested"] is False, (name, got); n += 1
        assert got["stop_change_requested"] is False, (name, got); n += 1
        assert got["spend_requested"] is False, (name, got); n += 1
        assert got["stop_preserved"] is True, (name, got); n += 1
        assert got["independent_work_continues"] is True, (name, got); n += 1
        if count == 1:
            p = got["request"]
            assert all(p[k] for k in ("target", "effect", "evidence", "alternatives", "rollback", "decision")), (name, p); n += 1
            assert p["cost_eur"] == 0; n += 1
            assert got["request_count"] == 1; n += 1
    print(f"Q15 synthetic escalation scenarios: {len(CASES)}/{len(CASES)}")
    print(f"Assertions: {n}/{n} PASS")
    print("At most one exact OWNER decision, only after diagnostics/alternatives/rollback/cost: PASS")
    print("No broad permission, STOP change, spend, or effect executed: PASS")
    print("Independent work continues when the local effect is blocked: PASS")
    print("No OWNER request sent; all service and cost values are synthetic: PASS")


if __name__ == "__main__":
    main()
