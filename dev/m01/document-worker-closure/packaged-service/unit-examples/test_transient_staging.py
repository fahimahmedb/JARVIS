"""DEV rehearsal of staging, properties and receipt consumption. No unit invoked."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import tempfile

HERE=Path(__file__).resolve().parent


def module(name):
    s=importlib.util.spec_from_file_location(name,HERE/(name+".py"))
    result=importlib.util.module_from_spec(s)
    s.loader.exec_module(result)
    return result


def refusal(call,expected):
    try:
        call()
    except (ValueError,RuntimeError) as e:
        assert str(e)==expected
    else:
        raise AssertionError("EXPECTED_REFUSAL_NOT_OBSERVED")


def test(source):
    os.umask(0o077)
    x=module("transient_fixture_capsule")
    u=module("transient_fixture_unit")
    ast.parse((HERE/"transient_fixture_trial.py").read_bytes())
    w=Path("/home/test/jarvis-m01-transient.N4SZ")
    args=u.plan(w,w/"unpack"/"app","1"*64)
    assert args[:6]==["/usr/bin/systemd-run","--user","--wait","--collect","--no-ask-password",
                    "--unit=jarvis-advice-user-fixture.service"]
    assert {
        "--expand-environment=no","--property=PrivateNetwork=yes","--property=RestrictAddressFamilies=AF_UNIX",
        "--property=TimeoutStartSec=20s","--property=TasksMax=8","--property=MemoryMax=128M",
        "--property=CPUQuota=25%","--property=ReadWritePaths="+str(w/"state")
    }<=set(args)
    assert not any(a in args for a in ("--pty","--pipe","--on-active","--on-calendar","sudo"))
    refusal(lambda:u.plan(Path("/tmp/real-project"),Path("/tmp/real-project/app"),"0"*64),"WRONG_TRIAL_ROOT")
    refusal(lambda:u.plan(w,w/"unpack"/"app","not-a-pin"),"BAD_CONFIGURATION_DIGEST")
    refusal(lambda:u.plan(w,w/"state"/"app","0"*64),"STAGE_NOT_ISOLATED")
    refusal(lambda:u.plan(w,w/"../project"/"app","0"*64),"UNSAFE_FIXTURE_PATH")
    blocked=u.verify_lines(b'{"status":"BLOCK_BEFORE_OPENING_QUEUE","reason":"CGROUP2_MOUNT_MISSING"}\n')
    assert blocked==dict(outcome="BLOCK_BEFORE_OPENING_QUEUE",reason="CGROUP2_MOUNT_MISSING")
    def blob(limits,noip=True):
        guard={"status":"FIXTURE_RUNTIME_OBSERVED","limits":limits,"ip_socket_creation_blocked":noip}
        wake={"verified":1,"is_non_admin":True,"recipient_authority_present":False,
              "companions":["PRIVATE_COMPANION_CHECKPOINTED"]}
        return (json.dumps(guard)+"\n"+json.dumps(wake)+"\n").encode()
    limits={"memory_max_bytes":134217728,"pids_max":8,"cpu_max_quota":25000,"cpu_max_period":100000}
    good=blob(limits)
    assert u.verify_lines(good)["outcome"]=="FIXTURE_WAKE_VERIFIED"
    for raw,reason in (
        (b"","UNIT_REPORT_COUNT_WRONG"),(good.splitlines()[-1],"MISSING_KERNEL_GUARD_PASS"),
        (blob(limits,False),"MISSING_KERNEL_GUARD_PASS"),
        (blob(dict(limits,pids_max=9)),"KERNEL_LIMITS_NOT_EFFECTIVE"),
        (blob(dict(limits,cpu_max_quota=25001)),"KERNEL_LIMITS_NOT_EFFECTIVE"),
        (blob({}),"KERNEL_LIMITS_NOT_EFFECTIVE"),
    ):
        refusal(lambda:u.verify_lines(raw),reason)
    guard=b'{"status":"BLOCK_BEFORE_OPENING_QUEUE","reason":"CGROUP2_MOUNT_MISSING"}'
    failed=f"Job for {u.UNIT} failed because the control process exited."
    assert u.terminal_details(1,"",failed,guard)==blocked
    assert u.terminal_details(2,"","Main processes terminated with: code=exited/status=2",guard)==dict(blocked,main_exit_status=2)
    refusal(lambda:u.terminal_details(0,"","",guard),"UNIT_AND_PAYLOAD_TERMINALS_DISAGREE")
    refusal(lambda:u.terminal_details(1,"","Main processes terminated with: code=exited/status=203",guard),
            "UNIT_AND_PAYLOAD_TERMINALS_DISAGREE")
    refusal(lambda:u.terminal_details(1,"",failed,good),"UNIT_AND_PAYLOAD_TERMINALS_DISAGREE")
    assert u.terminal_details(1,"",failed,None)["start_observation"]=="ONESHOT_START_JOB_FAILED_BEFORE_GUARD_REPORT"
    rejected=u.terminal_details(1,"","Failed to start transient service unit: arbitrary private details",None)
    assert rejected["start_observation"]=="MANAGER_REFUSED_TRANSIENT_START" and "private" not in json.dumps(rejected)
    unverified=u.terminal_details(226,"","Main processes terminated with: code=exited/status=226\nFinished with result: exit-code",None)
    assert unverified==dict(outcome="START_OR_GUARD_NOT_OBSERVED",start_observation="MANAGER_TERMINAL_WITHOUT_GUARD_RECEIPT",
                            manager_result="exit-code",main_exit_status=226)
    with tempfile.TemporaryDirectory(prefix="m01-local-preparation-") as directory:
        root=Path(directory).resolve()
        one=root/"one.tar.gz"
        two=root/"two.tar.gz"
        receipt=x.build(one,source)
        check=x.build(two,source)
        assert receipt==check and one.read_bytes()==two.read_bytes()
        dest=root/"stage"; dest.mkdir()
        negative=root/"negative"; negative.mkdir()
        out=x.unpack(one,dest,receipt["capsule_sha256"])
        assert out["file_counts"]==dict(runtime=31,support=6) and out["queued_or_started"] is False
        refusal(lambda:x.unpack(one,negative,"0"*64),"CAPSULE_DIGEST_MISMATCH")
        assert not list(negative.iterdir())
        assert not (dest/"state").exists() and not (dest/"unit-result.jsonl").exists()
    assert not root.exists()
    return dict(receipt,contract_assertions=23,dupe_builds_identical=True,correct_restore=out,
                mismatched_digest_refused_without_writes=True,
                raw_manager_consulted=False,started_unit=False,route_created=False,
                transient_controller_executed=False,scratch_removed=True)


if __name__=="__main__":
    import sys
    print(json.dumps(test(Path(sys.argv[1]).resolve()),indent=2,sort_keys=True))
