"""Prospective M01 DEV producer/reader positive contract, no real host reads.

Exact subject PR123 6734ef9ec63df09d0cc42acb7802fc6a1aefe58f.
Accept: (A) 2 complete snapshots preserve 30 read bytes, 60 write bytes,
25 CPU usec, peak 220 / cap 1024, swap max 5; (B) 3 snapshots with
unavailable write/swap retain 50 read bytes, UNKNOWN writes and swap;
(C) distinct invocation identities, default output omits writes, no
qualification; all calls to systemctl and cgroup paths are substituted.
No exploit, actual systemd, host cgroup, model, network or service.
"""
import hashlib
import json
from pathlib import Path
import sys
import types
from unittest.mock import patch

PINS = {
    "probe.py": "3e83d2040b0957cea8dd1c8a9e6410a5281accde",
    "report.py": "c11ad46e069f4a86eb1503bdb037d0ad9f0396b2",
}
ROOT = Path(__file__).resolve().parent
def load(name):
    p = ROOT / name
    b = p.read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
    assert actual == PINS[name], (name, actual)
    m = types.ModuleType(name[:-3])
    exec(compile(b, str(p), "exec"), m.__dict__)
    print("PIN", name, actual)
    return m

probe, report = load("probe.py"), load("report.py")
UNIT = "jarvis-m02-model-fixture.service"
GROUP = "/system.slice/" + UNIT
DIR = Path("/sys/fs/cgroup") / GROUP.lstrip("/")
MOUNT = "28 19 0:27 / /sys/fs/cgroup ro - cgroup2 cgroup rw"
PROPS = ["systemctl", "--system", "--no-pager", "show", "-p",
         "ControlGroup", "-p", "InvocationID", "-p", "ActiveState", "--", UNIT]

def sample(inv, inode, t, peak, cpu, read, write, swap):
    fields = {
        "memory.current": "100", "memory.peak": str(peak), "memory.max": "1024",
        "memory.events": "low 0\nhigh 0\nmax 0\noom 0\noom_kill 0",
        "cpu.stat": "usage_usec %s\nthrottled_usec 0" % cpu,
        "io.stat": "8:0 rbytes=%s%s" % (read, "" if write is None else " wbytes=%s" % write),
    }
    if swap is not None:
        fields.update({"memory.swap.current": str(swap), "memory.swap.max": "64"})
    def read_text(p, *a, **kw):
        if p == Path("/proc/self/mountinfo"):
            return MOUNT
        assert p.parent == DIR and p.name in probe.FIELDS, p
        if p.name not in fields:
            raise FileNotFoundError(p.name)
        return fields[p.name] + "\n"
    def stat(p, *a, **kw):
        assert p == DIR, p
        return types.SimpleNamespace(st_dev=32, st_ino=inode)
    def systemctl(args, **kw):
        assert args == PROPS and kw == {"text": True, "timeout": 4}
        return "ControlGroup=%s\nInvocationID=%s\nActiveState=active\n" % (GROUP, inv)
    with patch.object(Path, "read_text", autospec=True, side_effect=read_text), \
         patch.object(Path, "stat", autospec=True, side_effect=stat), \
         patch.object(probe.subprocess, "check_output", side_effect=systemctl) as calls, \
         patch.object(probe.time, "monotonic_ns", side_effect=[t-1, t]), \
         patch.object(probe.time, "time_ns", side_effect=[100+t-1, 100+t]):
        got = probe.observe_model_unit(UNIT)
    assert calls.call_count == 2
    assert got["schema"] == "m01-cgroup-snapshot-v1"
    assert got["scope"] == "named_model_unit_full_workload_coverage_not_verified"
    assert got["peak_semantics"] == "kernel_lifetime_peak_no_reset_not_per_process"
    assert got["end_monotonic_ns"] == t
    assert got["invocation_id"] == inv and got["inode"] == inode
    if swap is None:
        assert got["values"]["memory.swap.current"] is None
        assert got["unavailable"]["memory.swap.current"] == "FileNotFoundError"
    return got

rows = [
    sample("a"*32, 1000, 10, 200, 50, 100, 200, 0),
    sample("b"*32, 1001, 15, 300, 100, 1000, 2000, None),
    sample("a"*32, 1000, 20, 220, 75, 130, 260, 5),
    sample("b"*32, 1001, 25, 310, 120, 1020, None, None),
    sample("b"*32, 1001, 35, 320, 150, 1050, 2080, None),
]
raw = ("\n".join(json.dumps(x, sort_keys=True) for x in rows) + "\n").encode()
res = report.summarize(raw, include_write=True)
assert len(res["runs"]) == 2
a,b = res["runs"]
assert a["invocation_id"] == "a"*32 and a["samples"] == 2
assert a["identity"] == (32,1000)
assert a["observed_peak_bytes"] == 220 and a["remaining_bytes"] == 804
assert a["observed_interval"]["elapsed_ns"] == 10
assert a["observed_interval"]["read_bytes"] == 30
assert a["observed_interval"]["write_bytes"] == 60
assert a["observed_interval"]["usage_usec"] == 25
assert a["swap_observations"] == {"current_samples":2,"max_sampled_current_bytes":5,"limit_samples":2,"limits_observed":[64]}
assert a["status"] == "NO_LIMIT_EVENT_OBSERVED"
print("PASS_A_COMPLETE", json.dumps(a,sort_keys=True))
assert b["invocation_id"] == "b"*32 and b["samples"] == 3
assert b["identity"] == (32,1001)
assert b["observed_interval"]["read_bytes"] == 50
assert b["observed_interval"]["write_bytes"] is None
assert b["latest_interval"]["read_bytes"] == 30
assert b["latest_interval"]["write_bytes"] is None
assert b["swap_observations"] == {"current_samples":0,"max_sampled_current_bytes":None,"limit_samples":0,"limits_observed":[]}
print("PASS_B_MISSING_OPTIONAL", json.dumps(b,sort_keys=True))
default = report.summarize(raw)
assert res["qualified"] is False and default["qualified"] is False
assert res["scope"] == default["scope"] == "archived_partial_observations_only"
for row in default["runs"]:
    assert "write_bytes" not in row["observed_interval"]
assert "Écriture disque" in report.markdown(res,include_write=True)
assert "Écriture disque" not in report.markdown(default)
assert "UNKNOWN" in report.markdown(res,include_write=True)
assert "qualified = false" in report.markdown(res,include_write=True)
print("PASS_C_SCOPE_DEFAULT_AND_IDENTITY", "snapshots=5", "mocked_show_calls=10")
print("RESULT=PASS_SCOPE_M01_SYNTHETIC_PROBE_REPORT_CONTRACT_3_OF_3")
