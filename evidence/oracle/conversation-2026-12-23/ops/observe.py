"""Read-only sample. Counters, identity and timing only. Runs from the Oracle install root."""

from pathlib import Path
import argparse, datetime, json, shutil, sqlite3, subprocess, time, sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "app"))
import skills_runtime


def collect(commit=None, manifest_sha256=None):
    home = root / "conversation"
    sample = dict(
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        mono=time.monotonic(),
        boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        version=skills_runtime.release_id(),
        disk_free=shutil.disk_usage(root).free,
    )
    if commit or manifest_sha256:
        from release_checks import verify_app
        verify_app(root,manifest_sha256,commit)
        sample.update(candidate_commit=commit,manifest_sha256=manifest_sha256,observation='FILES_VERIFIED_NOT_SERVICE_ATTESTATION')
    else:
        sample['observation']='HISTORICAL_ATELIER_ONLY'
    with sqlite3.connect(
        (home / "control.db").as_uri() + "?mode=ro", uri=True, timeout=4
    ) as db:
        db.execute("BEGIN")
        epoch, enabled, until = db.execute(
            "SELECT epoch,enabled,until FROM policy WHERE id=1"
        ).fetchone()
        sample["enabled"] = bool(
            enabled and until > time.time() and not (home / "STOP").exists()
        )
        if sample["enabled"]:
            sample["turns"] = db.execute(
                "SELECT status,count(*),sum(attempts),max(coalesce(finished,unixepoch())-created) FROM turns WHERE epoch=? GROUP BY status",
                (epoch,),
            ).fetchall()
            sample["functions"] = db.execute(
                "SELECT count(*) FROM lessons WHERE active=1 AND epoch=?", (epoch,)
            ).fetchone()[0]
            sample["trials"] = db.execute(
                "SELECT status,count(*) FROM trials WHERE epoch=? GROUP BY status",
                (epoch,),
            ).fetchall()
    for unit in ("jarvis-chat", "jarvis-qwen"):
        status = subprocess.check_output(
            [
                "systemctl",
                "--user",
                "show",
                unit,
                "-p",
                "MainPID,InvocationID,ActiveState,NRestarts,MemoryCurrent,MemoryPeak,MemoryMax,CPUUsageNSec,IOReadBytes,IOWriteBytes,TasksCurrent,WorkingDirectory",
            ],
            text=True,
            timeout=5,
        )
        sample[unit] = dict(
            line.split("=", 1) for line in status.splitlines() if "=" in line
        )
    return sample


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--commit');p.add_argument('--manifest-sha256')
    args=p.parse_args()
    print(json.dumps(collect(args.commit,args.manifest_sha256), sort_keys=True))
