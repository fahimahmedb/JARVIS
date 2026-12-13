#!/usr/bin/env python3
"""M01: read-only cgroup v2 resource snapshot.

Default: caller's own cgroup. Optional --model-unit: observe an exact live
JARVIS M02 system service from the host, checking invocation and cgroup
identity before and after the read. Never use administrator-session totals
as workload totals. No reset, PID attachment, privilege change, network
call or workload launch. Lifetime peak is not per-run peak unless the
cgroup is freshly dedicated; complete workload coverage must be established.
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time

FIELDS = (
    "memory.current", "memory.peak", "memory.max", "memory.swap.current",
    "memory.swap.max", "memory.events", "memory.stat", "cpu.stat", "cpu.max",
    "pids.current", "pids.max", "io.stat", "cpu.pressure",
    "memory.pressure", "io.pressure",
)


def unescape_mount(value):
    return re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), value)


def membership(text):
    rows = [line[3:] for line in text.splitlines() if line.startswith("0::")]
    if len(rows) != 1 or not rows[0].startswith("/"):
        raise ValueError("unique unified cgroup membership unavailable")
    path = PurePosixPath(rows[0])
    if ".." in path.parts:
        raise ValueError("unsafe cgroup membership")
    return path


def resolve(text, mountinfo):
    member = membership(text)
    candidates = []
    for line in mountinfo.splitlines():
        left, sep, right = line.partition(" - ")
        if not sep or right.split()[0:1] != ["cgroup2"]:
            continue
        parts = left.split()
        if len(parts) < 6:
            raise ValueError("malformed cgroup2 mountinfo")
        root = PurePosixPath(unescape_mount(parts[3]))
        mount = PurePosixPath(unescape_mount(parts[4]))
        if not root.is_absolute() or not mount.is_absolute():
            raise ValueError("invalid cgroup2 mount")
        if ".." in root.parts or ".." in mount.parts:
            raise ValueError("unsafe cgroup2 mount")
        try:
            relative = member.relative_to(root)
        except ValueError:
            continue
        candidates.append((len(root.parts), str(mount / relative)))
    if not candidates:
        raise ValueError("membership not mapped by a cgroup2 mount")
    best = max(item[0] for item in candidates)
    paths = {path for depth, path in candidates if depth == best}
    if len(paths) != 1:
        raise ValueError("ambiguous cgroup2 mount")
    return str(member), Path(paths.pop())


def values(directory):
    data, unavailable = {}, {}
    for field in FIELDS:
        try:
            data[field] = (directory / field).read_text().strip()
        except OSError as exc:
            data[field] = None
            unavailable[field] = type(exc).__name__
    return data, unavailable


def snapshot():
    proc = Path("/proc/self")
    start = time.monotonic_ns()
    member, directory = resolve((proc / "cgroup").read_text(),
                                (proc / "mountinfo").read_text())
    before = directory.stat()
    data, unavailable = values(directory)
    end_member, end_directory = resolve((proc / "cgroup").read_text(),
                                        (proc / "mountinfo").read_text())
    after = end_directory.stat()
    if (member, directory, before.st_dev, before.st_ino) != (
            end_member, end_directory, after.st_dev, after.st_ino):
        raise ValueError("cgroup identity changed while sampling")
    return {
        "schema": "m01-cgroup-snapshot-v1",
        "pid": os.getpid(),
        "membership": member,
        "directory": str(directory),
        "device": before.st_dev,
        "inode": before.st_ino,
        "start_monotonic_ns": start,
        "end_monotonic_ns": time.monotonic_ns(),
        "scope": "caller_cgroup_dedication_not_verified",
        "peak_semantics": "kernel_lifetime_peak_no_reset_not_per_process",
        "values": data,
        "unavailable": unavailable,
    }



def model_unit_properties(unit):
    if not re.fullmatch(r"jarvis-m02-model-[A-Za-z0-9_-]+\.service", unit):
        raise ValueError("only an exact JARVIS M02 model unit may be observed")
    raw = subprocess.check_output(
        ["systemctl", "--system", "--no-pager", "show",
         "-p", "ControlGroup", "-p", "InvocationID", "-p", "ActiveState",
         "--", unit], text=True, timeout=4)
    rows = [line.partition("=") for line in raw.splitlines()]
    names = {"ControlGroup", "InvocationID", "ActiveState"}
    if len(rows) != len(names) or {key for key, sep, _ in rows if sep} != names:
        raise ValueError("incomplete or ambiguous model unit identity")
    result = {key: value for key, _, value in rows}
    if (result["ControlGroup"] != "/system.slice/" + unit
            or not re.fullmatch(r"[a-f0-9]{32}", result["InvocationID"])
            or result["InvocationID"] == "0" * 32
            or result["ActiveState"] not in ("active", "activating")):
        raise ValueError("model unit is not an identifiable live system service")
    return result


def observe_model_unit(unit):
    """Observe only a named existing JARVIS unit from the host, without attaching."""
    start = time.monotonic_ns()
    wall_start = time.time_ns()
    props = model_unit_properties(unit)
    member, directory = resolve("0::" + props["ControlGroup"],
                                Path("/proc/self/mountinfo").read_text())
    if directory != Path("/sys/fs/cgroup") / member.lstrip("/"):
        raise ValueError("expected host cgroup mount unavailable")
    before = directory.stat()
    data, unavailable = values(directory)
    after_props = model_unit_properties(unit)
    after = directory.stat()
    if (props != after_props or (before.st_dev, before.st_ino)
            != (after.st_dev, after.st_ino)):
        raise ValueError("model unit identity changed while sampling")
    return {
        "schema": "m01-cgroup-snapshot-v1",
        "pid": os.getpid(),
        "unit": unit,
        "invocation_id": props["InvocationID"],
        "membership": member,
        "directory": str(directory),
        "device": before.st_dev,
        "inode": before.st_ino,
        "start_monotonic_ns": start,
        "end_monotonic_ns": time.monotonic_ns(),
        "start_wall_ns": wall_start,
        "end_wall_ns": time.time_ns(),
        "scope": "named_model_unit_full_workload_coverage_not_verified",
        "peak_semantics": "kernel_lifetime_peak_no_reset_not_per_process",
        "values": data,
        "unavailable": unavailable,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-unit", help="exact live JARVIS M02 model unit; read-only host observation")
    args = parser.parse_args()
    try:
        result = observe_model_unit(args.model_unit) if args.model_unit else snapshot()
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"status": "BLOCK", "error": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
