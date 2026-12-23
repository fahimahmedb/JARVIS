"""Measure the last continuous window in the existing systemd journal, never certify production."""

import json, subprocess
from datetime import datetime, timezone


def samples(lines):
    groups = {}
    for line in lines:
        obj = json.loads(line)
        key = obj.get("_SYSTEMD_INVOCATION_ID")
        if not key:
            continue
        try:
            d = json.loads(obj["MESSAGE"])
        except (ValueError, TypeError, KeyError):
            continue
        if not isinstance(d, dict):
            continue
        bucket = groups.setdefault(key, {})
        for k in ("mono", "model", "integrity"):
            if k in d:
                bucket[k] = d
    return groups.values()


def measure(groups, now):
    last = None
    start = None
    seen = 0
    breaks = {}
    for g in groups:
        try:
            a, b, c = g["mono"], g["model"], g["integrity"]
            t = datetime.fromisoformat(a["utc"]).timestamp()
            units = [a[u] for u in ("jarvis-chat", "jarvis-qwen")]
            identity = (
                a["boot"],
                a["version"],
                sorted(c["versions"].items()),
                [
                    (u["MainPID"], u["InvocationID"], u["NRestarts"], u["MemoryMax"])
                    for u in units
                ],
            )
            ok = (
                all(
                    u["ActiveState"] == "active"
                    and u["MainPID"] != "0"
                    and u["InvocationID"]
                    for u in units
                )
                and a["enabled"]
                and b["chat"]
                and b["model"]
                and c["integrity"]
                and c["enabled"]
                and c["build"] == a["version"]
            )
            mono = a["mono"]
        except (KeyError, ValueError, TypeError):
            ok = False
        reason = None
        if not ok:
            reason = "missing_or_unhealthy"
        elif last:
            elapsed = t - last[0]
            if identity != last[2]:
                reason = "identity_change"
            elif elapsed > 1020:
                reason = "gap"
            elif elapsed <= 0 or mono <= last[1] or abs(elapsed - (mono - last[1])) > 5:
                reason = "clock"
        if reason:
            breaks[reason] = breaks.get(reason, 0) + 1
            last = start = None
            seen = 0
        if ok:
            if start is None:
                start = t
            last = t, mono, identity
            seen += 1
    fresh = bool(last and 0 <= now - last[0] <= 1020)
    seconds = int(last[0] - start) if fresh else 0
    return dict(
        observation="current" if fresh else "unknown",
        samples=seen,
        continuous_seconds=seconds,
        version=last[2][1] if last else None,
        breaks=breaks,
        elapsed_days=[d for d in (1, 7, 30) if seconds >= d * 86400],
        production="unqualified",
    )


if __name__ == "__main__":
    with subprocess.Popen(
        [
            "journalctl",
            "--user",
            "-u",
            "jarvis-qualification-sample.service",
            "--since",
            "31 days ago",
            "--output-fields=_SYSTEMD_INVOCATION_ID,MESSAGE",
            "-o",
            "json",
            "--no-pager",
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        groups = samples(proc.stdout)
        if proc.wait():
            raise SystemExit("Journal unavailable")
    print(json.dumps(measure(groups, datetime.now(timezone.utc).timestamp())))
