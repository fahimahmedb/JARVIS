"""Synthetic integration witness, not a dispatcher or authority."""
import json
from test_restore_preflight import RestoreTests
from m02_pilot_hermes_tool import handle


def report(case):
    fixture = RestoreTests("test_wal_snapshot_clean_and_read_only")
    try:
        fixture.setUp()
        if case == "interrupted":
            fixture.db.execute("UPDATE tasks SET status='running', claim_lock='fixture', current_run_id=2, worker_pid=12 WHERE id='new'")
            fixture.db.execute("INSERT INTO task_runs(id,task_id,status,claim_lock,worker_pid) VALUES(2,'new','running','fixture',12)")
        fixture.transfer()
        if case == "tampered":
            (fixture.dst_files / "done" / "proof.txt").write_bytes(b"proof-B-0001")
        result = fixture.check()
        assert result["resume_authorized"] is False
        return result
    finally:
        fixture.doCleanups()


def rows(a, b, permit_a=True, permit_b=True):
    # Declared synthetic permissions, not measured access or real admission.
    result = []
    for identity, snapshot, permit, priority in (("A", a, permit_a, 1), ("B", b, permit_b, 3)):
        comparison_clear = (snapshot["verdict"] == "CLEAR_COMPARISON_ONLY"
                            and not snapshot["issues"] and not snapshot["reconcile_task_ids"]
                            and snapshot["resume_authorized"] is False)
        result.append(dict(id=identity, autorise=permit, preuve=comparison_clear,
                           priorite=priority, note="synthetic comparison only"))
    return result


def check(name, data, candidate, decision, verdict):
    args = {"tasks": data}
    if candidate is not None:
        args["candidate"] = candidate
    out = json.loads(handle(args))
    assert out["decision"] == decision and out["verdict"] == verdict, (name, out)
    assert out["execution_authorized"] is False and out["promotion"] is False
    print(name, json.dumps(out, sort_keys=True), flush=True)


def main():
    clean = report("clean")
    interrupted = report("interrupted")
    tampered = report("tampered")
    assert clean["verdict"] == "CLEAR_COMPARISON_ONLY"
    assert interrupted["reconcile_task_ids"] == ["new"] and interrupted["verdict"] == "BLOCK"
    assert "ATTACHMENT_BYTES_CHANGED:1" in tampered["issues"] and tampered["verdict"] == "BLOCK"
    check("priority_without_recovery", rows(clean, interrupted), None, "A", "REFERENCE_ONLY")
    check("wrong_candidate_refused", rows(clean, interrupted), "B", "A", "BLOCK_MODEL_MISMATCH")
    check("tamper_refused", rows(clean, tampered), "A", "A", "MATCH_REFERENCE_ONLY")
    check("all_blocked", rows(interrupted, tampered), "PARK", "PARK", "MATCH_REFERENCE_ONLY")
    check("declared_permission_refused", rows(clean, clean, permit_b=False), "A", "A", "MATCH_REFERENCE_ONLY")
    check("higher_priority_clean", rows(clean, clean), "B", "B", "MATCH_REFERENCE_ONLY")
    print("PASS_SCOPE_M03_M02_SYNTHETIC_RECOMMENDATION_ONLY=6/6", flush=True)


if __name__ == "__main__":
    main()
