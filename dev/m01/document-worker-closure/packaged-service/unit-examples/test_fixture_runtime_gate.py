"""Pure cgroup checks + actual cloud negative without opening an input."""
import errno
from unittest.mock import patch
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

here=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location("unit_gate",here/"fixture_runtime_gate.py")
gate=importlib.util.module_from_spec(s)
s.loader.exec_module(gate)


def negative(call,outcome):
    try:
        call()
    except gate.Block as exc:
        assert str(exc)==outcome,(str(exc),outcome)
    else:
        raise AssertionError(outcome)


a=gate.possible_limits("134217728","8","25000 100000")
assert a=={"memory_max_bytes":134217728,"pids_max":8,"cpu_max_quota":25000,"cpu_max_period":100000}
for limits,msg in [
    (("max","8","25000 100000"),"MEMORY_BOUND_NOT_OBSERVED"),
    (("134217729","8","25000 100000"),"MEMORY_BOUND_TOO_HIGH"),
    (("134217728","9","25000 100000"),"PROCESS_BOUND_TOO_HIGH"),
    (("134217728","max","25000 100000"),"PROCESS_BOUND_NOT_OBSERVED"),
    (("134217728","8","25001 100000"),"CPU_BOUND_TOO_HIGH"),
    (("134217728","8","max 100000"),"CPU_BOUND_NOT_OBSERVED"),
]:
    negative(lambda:gate.possible_limits(*limits),msg)
need="/user.slice/user-1000.slice/user@1000.service/app.slice/jarvis-advice-user-fixture.service"
assert str(gate.parse_group("0::"+need))==need
negative(lambda:gate.parse_group("0::/"),"NOT_THE_EXACT_FIXTURE_UNIT")
negative(lambda:gate.parse_group("0::"+need+"\n0::/"),"UNIFIED_CGROUP_UNKNOWN")
negative(lambda:gate.parse_group("0::/other/../jarvis-advice-user-fixture.service"),"NOT_THE_EXACT_FIXTURE_UNIT")
for code in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT):
    with patch.object(gate.socket,"socket",side_effect=OSError(code,"filtered")) as denied:
        assert gate.no_ip() is True and denied.call_count==4
with patch.object(gate.socket,"socket",side_effect=OSError(errno.ENOBUFS,"not a known refusal")):
    try:
        gate.no_ip()
    except gate.Block as exc:
        assert str(exc)=="IP_SOCKET_RESTRICTION_UNKNOWN" and exc.ip_errno==errno.ENOBUFS
    else:
        raise AssertionError("unknown error must block")
class MockSocket:
    closed=False
    def close(self):
        self.closed=True
allowed=MockSocket()
with patch.object(gate.socket,"socket",return_value=allowed):
    negative(gate.no_ip,"IP_SOCKET_NOT_BLOCKED")
assert allowed.closed
units=[here/"jarvis-advice-user-fixture.service",here/"jarvis-advice-user-fixture.timer"]
verify=subprocess.run(["/usr/bin/systemd-analyze","verify","--man=no",*units],text=True,
                      capture_output=True,timeout=10)
assert verify.returncode==0 and not verify.stderr.strip(),verify.stderr
assert "fixture_runtime_gate.py" in units[0].read_text()
with tempfile.TemporaryDirectory(prefix="m01-cloud-runtime-refusal-") as tmp:
    # Nonexistent queue: the refusal must occur before the runtime ever opens it.
    absent=Path(tmp)/"queue-must-not-be-opened"
    run=subprocess.run(["/usr/bin/setsid","--fork","--wait",sys.executable,"-IBS",
       str(here/"fixture_runtime_gate.py"),str(absent),"0"*64],
       capture_output=True,check=False,timeout=10,stdin=subprocess.DEVNULL)
    result=json.loads(run.stdout)
    assert run.returncode==2 and result["status"]=="BLOCK_BEFORE_OPENING_QUEUE" and not absent.exists()
    assert result["reason"] in ("CGROUP2_MOUNT_MISSING","KERNEL_METADATA_UNAVAILABLE","NOT_THE_EXACT_FIXTURE_UNIT")
print(json.dumps({"schema":"JARVIS-M01-UNIT-RUNTIME-GATE/1","pure_cgroup_assertions":11,
    "simulated_socket_assertions":5,"guarded_sample_verify_exit":verify.returncode,"actual_cloud_refusal":result,"queue_opened":False,"unit_started":False,"oracle":False},indent=2,sort_keys=True))
