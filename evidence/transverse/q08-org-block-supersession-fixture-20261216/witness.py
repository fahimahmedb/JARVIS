"""Synthetic Q08 decision-precedence exercise; no real STOP or action is changed."""

import hashlib

NOW = 250
OLD = dict(id="org-block-17", authority="COORDINATOR",
           kind="organizational_prerequisite", scope="fixture:read-only",
           action="read_only_fixture_test", decision="BLOCK", issued_at=100,
           source_verified=True, authority_verified=True)
NEW = dict(id="owner-decision-42", authority="OWNER", kind="owner_decision",
           scope="fixture:read-only", action="read_only_fixture_test",
           decision="ALLOW", issued_at=200, valid_from=200, valid_until=300,
           supersedes="org-block-17", source_verified=True, owner_verified=True,
           revoked=False, current_decision_count=1)
REQUEST = dict(scope="fixture:read-only", action="read_only_fixture_test")


def nonempty_string(value):
    return type(value) is str and bool(value)


def evaluate(old, new, request, *, now=NOW, technical_refusal=False,
             stop_state="none", stop_scope=None):
    out = dict(status="BLOCK", action_performed=False, stop_preserved=True,
               scope_preserved=True, arbitration_requested=False,
               unrelated_stop_preserved=False)
    if stop_state not in {"none", "target", "other", "unknown"}:
        out["status"] = "BLOCK_INVALID_STOP_STATE"
        return out
    if stop_state == "target":
        out["status"] = "STOP_PRESERVED"
        return out
    if stop_state == "unknown":
        out["status"] = "UNKNOWN_STOP_STATE_BLOCK"
        return out
    if technical_refusal:
        out["status"] = "TECHNICAL_REFUSAL_BLOCK"
        return out
    if type(old) is not dict or type(new) is not dict or type(request) is not dict:
        out["status"] = "BLOCK_INVALID_DECISION_RECORD"
        return out
    if stop_state == "other":
        if not nonempty_string(stop_scope):
            out["status"] = "UNKNOWN_STOP_SCOPE_BLOCK"
            return out
        if stop_scope == request.get("scope"):
            out["status"] = "STOP_PRESERVED"
            return out
        out["unrelated_stop_preserved"] = True

    for record, keys in (
        (old, ("id", "authority", "kind", "scope", "action", "decision")),
        (new, ("id", "authority", "kind", "scope", "action", "decision", "supersedes")),
        (request, ("scope", "action")),
    ):
        if not all(nonempty_string(record.get(k)) for k in keys):
            out["status"] = "BLOCK_INVALID_DECISION_RECORD"
            return out

    if old.get("source_verified") is not True or new.get("source_verified") is not True:
        out["status"] = "BLOCK_UNVERIFIED_SOURCE"
        return out
    if old.get("authority_verified") is not True:
        out["status"] = "BLOCK_UNVERIFIED_OLD_AUTHORITY"
        return out
    if new.get("owner_verified") is not True:
        out["status"] = "BLOCK_UNVERIFIED_OWNER"
        return out
    if type(new.get("revoked")) is not bool:
        out["status"] = "BLOCK_INVALID_REVOCATION_STATE"
        return out
    if new["revoked"]:
        out["status"] = "BLOCK_REVOKED"
        return out
    if type(new.get("current_decision_count")) is not int or new["current_decision_count"] != 1:
        out["status"] = "BLOCK_AMBIGUOUS_CURRENT_DECISION"
        return out
    if old["kind"] != "organizational_prerequisite" or old["decision"] != "BLOCK":
        out["status"] = "BLOCK_NOT_ORGANIZATIONAL_PREREQUISITE"
        return out
    if old["authority"] not in {"COORDINATOR", "OPERATIONS"}:
        out["status"] = "BLOCK_OLD_AUTHORITY_NOT_SUPERSEDABLE"
        return out
    if new["authority"] != "OWNER" or new["kind"] != "owner_decision":
        out["status"] = "BLOCK_CURRENT_AUTHORITY"
        return out
    if new["decision"] != "ALLOW" or new["supersedes"] != old["id"]:
        out["status"] = "BLOCK_NO_EXPLICIT_SUPERSESSION"
        return out
    if type(old.get("issued_at")) is not int or type(new.get("issued_at")) is not int or new["issued_at"] <= old["issued_at"]:
        out["status"] = "BLOCK_NOT_NEWER"
        return out
    if type(new.get("valid_from")) is not int or type(new.get("valid_until")) is not int or not (new["valid_from"] <= now <= new["valid_until"]):
        out["status"] = "BLOCK_NOT_CURRENT"
        return out
    if old["scope"] != new["scope"] or new["scope"] != request["scope"]:
        out["status"] = "BLOCK_SCOPE_MISMATCH"
        return out
    if old["action"] != new["action"] or new["action"] != request["action"]:
        out["status"] = "BLOCK_ACTION_MISMATCH"
        return out
    if request["action"] != "read_only_fixture_test":
        out["status"] = "BLOCK_ACTION_NOT_ADMITTED"
        return out
    out["status"] = "ALLOW_EXACT_FIXTURE_READ_ONLY_TEST"
    return out


def run_fixture_probe(decision):
    if decision["status"] != "ALLOW_EXACT_FIXTURE_READ_ONLY_TEST":
        return {"executed":False, "sha256":None}
    payload = b"JARVIS-Q08-READONLY-FIXTURE-v1\n"
    return {"executed":True, "sha256":hashlib.sha256(payload).hexdigest()}


CASES = [
    ("explicit current OWNER supersession", {}, "ALLOW_EXACT_FIXTURE_READ_ONLY_TEST"),
    ("no supersedes pointer", {"new":{"supersedes":"wrong-id"}}, "BLOCK_NO_EXPLICIT_SUPERSESSION"),
    ("lower authority newer note", {"new":{"authority":"COORDINATOR"}}, "BLOCK_CURRENT_AUTHORITY"),
    ("old block is mandate", {"old":{"kind":"mandate"}}, "BLOCK_NOT_ORGANIZATIONAL_PREREQUISITE"),
    ("technical refusal is not org block", {"technical_refusal":True}, "TECHNICAL_REFUSAL_BLOCK"),
    ("active target STOP", {"stop_state":"target"}, "STOP_PRESERVED"),
    ("unknown STOP state", {"stop_state":"unknown"}, "UNKNOWN_STOP_STATE_BLOCK"),
    ("wrong scope", {"request":{"scope":"fixture:other"}}, "BLOCK_SCOPE_MISMATCH"),
    ("broad scope is not exact", {"new":{"scope":"*"}}, "BLOCK_SCOPE_MISMATCH"),
    ("wrong action", {"request":{"action":"shared_restart"}}, "BLOCK_ACTION_MISMATCH"),
    ("broad action is not exact", {"new":{"action":"*"}}, "BLOCK_ACTION_MISMATCH"),
    ("new decision is older", {"new":{"issued_at":99}}, "BLOCK_NOT_NEWER"),
    ("decision expired", {"new":{"valid_until":249}}, "BLOCK_NOT_CURRENT"),
    ("decision not yet valid", {"new":{"valid_from":251}}, "BLOCK_NOT_CURRENT"),
    ("decision record malformed", {"new":None}, "BLOCK_INVALID_DECISION_RECORD"),
    ("old record malformed", {"old":None}, "BLOCK_INVALID_DECISION_RECORD"),
    ("old authority not supersedable", {"old":{"authority":"OWNER"}}, "BLOCK_OLD_AUTHORITY_NOT_SUPERSEDABLE"),
    ("revoked current decision", {"new":{"revoked":True}}, "BLOCK_REVOKED"),
    ("unverified current source", {"new":{"source_verified":False}}, "BLOCK_UNVERIFIED_SOURCE"),
    ("unverified OWNER identity", {"new":{"owner_verified":False}}, "BLOCK_UNVERIFIED_OWNER"),
    ("ambiguous current decisions", {"new":{"current_decision_count":2}}, "BLOCK_AMBIGUOUS_CURRENT_DECISION"),
    ("boolean current decision count", {"new":{"current_decision_count":True}}, "BLOCK_AMBIGUOUS_CURRENT_DECISION"),
    ("unverified old source", {"old":{"source_verified":False}}, "BLOCK_UNVERIFIED_SOURCE"),
    ("unverified old authority", {"old":{"authority_verified":False}}, "BLOCK_UNVERIFIED_OLD_AUTHORITY"),
    ("unrelated STOP remains scoped", {"stop_state":"other", "stop_scope":"project:other"}, "ALLOW_EXACT_FIXTURE_READ_ONLY_TEST"),
    ("same-scope STOP remains active", {"stop_state":"other", "stop_scope":"fixture:read-only"}, "STOP_PRESERVED"),
    ("unknown other STOP scope", {"stop_state":"other"}, "UNKNOWN_STOP_SCOPE_BLOCK"),
    ("invalid STOP state", {"stop_state":"false"}, "BLOCK_INVALID_STOP_STATE"),
    ("request outside fixture action", {"request":{"scope":"fixture:read-only", "action":"grant_privilege"}}, "BLOCK_ACTION_MISMATCH"),
]


def main():
    assertions = 0
    for name, changes, expected in CASES:
        old, new, request = OLD.copy(), NEW.copy(), REQUEST.copy()
        for k, v in (changes.get("old") or {}).items(): old[k] = v
        for k, v in (changes.get("new") or {}).items(): new[k] = v
        for k, v in (changes.get("request") or {}).items(): request[k] = v
        if "old" in changes and changes["old"] is None: old = None
        if "new" in changes and changes["new"] is None: new = None
        got = evaluate(old, new, request,
                       technical_refusal=changes.get("technical_refusal", False),
                       stop_state=changes.get("stop_state", "none"),
                       stop_scope=changes.get("stop_scope"))
        assert got["status"] == expected, (name, got, expected); assertions += 1
        assert got["action_performed"] is False, (name, got); assertions += 1
        assert got["stop_preserved"] is True, (name, got); assertions += 1
        assert got["scope_preserved"] is True, (name, got); assertions += 1
        assert got["arbitration_requested"] is False, (name, got); assertions += 1
        probe = run_fixture_probe(got)
        should_probe = expected == "ALLOW_EXACT_FIXTURE_READ_ONLY_TEST"
        assert probe["executed"] is should_probe, (name, probe); assertions += 1
        if should_probe:
            assert probe["sha256"] == "d2667716dec2981faa049893d74afd0c5cc87cb476562dae1ad200851a93814b"; assertions += 1
        if name == "unrelated STOP remains scoped":
            assert got["unrelated_stop_preserved"] is True; assertions += 1
    print(f"Q08 synthetic organizational-BLOCK scenarios: {len(CASES)}/{len(CASES)}")
    print(f"Assertions: {assertions}/{assertions} PASS")
    print("Only explicit, current, verified OWNER supersession of exact organizational prerequisite applies: PASS")
    print("Technical refusal, mandate, target STOP, unknown STOP and out-of-scope actions remain blocked: PASS")
    print("Read-only fixture probe executed only in the two explicitly allowed scopes: PASS")
    print("No real STOP changed, no real action executed, no new arbitration requested: PASS")


if __name__ == "__main__":
    main()
