"""Reduce a fresh, process-bound local scheduler observation without inferring delivery."""
from __future__ import annotations

import math
import re

_ACTIVE = {"STARTING", "WAITING", "RUNNING"}
_INSTANCE = re.compile(r"[0-9a-f]{32}\Z")

def _natural(value):
    return type(value) is int and value >= 0

def _number(value):
    return type(value) in (float, int) and math.isfinite(value)

def observe_worker(heartbeat, *, expected_instance, expected_pid, expected_process_alive, observed_at, ttl=4):
    """Same supervised worker only. Not a transport, monitor, task receipt or proof of uptime."""
    out = {"scope": "local DEV worker heartbeat only", "availability": "UNKNOWN",
           "task_delivery": "NOT_ESTABLISHED", "task_resume": "NOT_ESTABLISHED"}
    if (type(heartbeat) is not dict or type(expected_instance) is not str
            or not _INSTANCE.fullmatch(expected_instance) or not _natural(expected_pid) or expected_pid == 0
            or heartbeat.get("instance") != expected_instance or type(heartbeat.get("pid")) is not int
            or heartbeat["pid"] != expected_pid or type(expected_process_alive) is not bool
            or not _number(observed_at) or not _number(heartbeat.get("observed_at"))
            or not _number(ttl) or not 0 < ttl <= 30
            or not 0 <= observed_at - heartbeat["observed_at"] <= ttl
            or not _natural(heartbeat.get("wake")) or not _natural(heartbeat.get("verified"))):
        return out
    if heartbeat.get("phase") == "EXITED" and not expected_process_alive:
        out["availability"] = "STOPPED" if heartbeat.get("reason") == "GLOBAL_STOP" else "OFFLINE"
    if heartbeat.get("phase") in _ACTIVE and expected_process_alive:
        out["availability"] = "OBSERVED_ACTIVE"
        out["worker_local_completions"] = heartbeat["verified"]
    return out
