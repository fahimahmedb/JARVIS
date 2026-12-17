"""Read-only DEV preflight on an exact, closed ordinary Store backup.

Runs the independent M03 journal reader on the same captured bytes as the
M01 current-state check. Never installs, upgrades, restores, resumes or
authorizes re-admission, including when both checks are clear.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from tools.m03_legacy_stop_audit import analyze, read_closed

SCHEMA = "JARVIS-M01-ORDINARY-SNAPSHOT-PREFLIGHT/1"
def outcome(status, reason, **fields):
    report = {"schema": SCHEMA, "scope": "closed DEV ordinary snapshot only",
              "status": status, "reason": reason, "install_or_restore_authorized": False,
              "history_complete": "NOT_ATTESTED", "database_written": False, **fields}
    raw = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return {**report, "preflight_sha256": hashlib.sha256(raw).hexdigest()}

def preflight(path, expected_snapshot_sha256):
    try:
        p = Path(path)
        if not (p.is_absolute() and p.resolve(strict=True) == p
                and p.suffix == ".sqlite" and type(expected_snapshot_sha256) is str
                and re.fullmatch(r"[a-f0-9]{64}", expected_snapshot_sha256)):
            return outcome("BLOCK", "INVALID_SNAPSHOT_REFERENCE")
        parent, file = p.parent.stat(), p.lstat()
        if (parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) != 0o700
                or file.st_uid != os.geteuid() or not stat.S_ISREG(file.st_mode)):
            return outcome("BLOCK", "SNAPSHOT_NOT_PRIVATE_REGULAR")
        raw = read_closed(p)
        sha = hashlib.sha256(raw).hexdigest()
        if not hmac.compare_digest(sha, expected_snapshot_sha256):
            return outcome("BLOCK", "SNAPSHOT_SHA256_MISMATCH")
        audit = analyze(raw)
        if audit["snapshot_sha256"] != sha:
            return outcome("BLOCK", "AUDIT_NOT_BOUND_TO_SNAPSHOT")
        fields = {"snapshot_sha256": sha, "journal_audit_sha256": audit["audit_sha256"],
                  "retained_legacy_markers": audit["counts"]["retained_legacy_markers"],
                  "reacquired_after_stop": audit["counts"]["reacquired_after_stop"],
                  "candidate_effect_replayed": "NOT_ESTABLISHED"}
        if not audit["snapshot_stopped"]:
            return outcome("BLOCK", "DURABLE_STOP_REQUIRED", **fields)
        if audit["status"] == "MANUAL_REVIEW_REQUIRED":
            return outcome("BLOCK", "LEGACY_STOP_HISTORY_REQUIRES_RECONCILIATION", **fields)
        if audit["status"] != "NO_RETAINED_REPLAY_SIGNAL":
            return outcome("BLOCK", "SNAPSHOT_HISTORY_UNVERIFIED", **fields)
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(raw)
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            active = db.execute("SELECT EXISTS(SELECT 1 FROM tasks WHERE status='LEASED')").fetchone()
        if active != (0,):
            return outcome("BLOCK", "LEASES_NOT_QUIESCED", **fields)
        return outcome("NO_RETAINED_SIGNAL", "NOT_AN_INSTALL_OR_RESTORE_APPROVAL", **fields)
    except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, KeyError):
        return outcome("BLOCK", "SNAPSHOT_PREFLIGHT_UNVERIFIED")

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--closed-dev-copy", required=True, type=Path)
    cli.add_argument("--expected-sha256", required=True)
    opt = cli.parse_args(argv)
    result = preflight(opt.closed_dev_copy.absolute(), opt.expected_sha256)
    print(json.dumps(result, sort_keys=True))
    return 2 if result["status"] == "BLOCK" else 0

if __name__ == "__main__":
    raise SystemExit(main())
