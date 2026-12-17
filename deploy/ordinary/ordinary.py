#!/usr/bin/env python3
"""JARVIS ordinary local verification. No shell, model, network or host administration."""
import argparse
import datetime
import errno
import fcntl
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import time
from contextlib import contextmanager
from pathlib import Path

# The entry point is installed in a fixed, administrator-owned release directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import MAX_BYTES, OPS, SAFE_NAME, Refusal, Store, canonical, digest, observe

PROJECT = "jarvis-ordinary-local"
OWNER = "ordinary-systemd"
CAPABILITIES = ("local",)
LEASE_SECONDS = 40
DB_LIMIT = 8 * 1024 * 1024
DISK_RESERVE = 32 * 1024 * 1024
TASK_LIMIT = 2048
DEFAULT_STATE = "/var/lib/jarvis-ordinary"
HEX = re.compile(r"[a-f0-9]{64}\Z")
PIN = "package-integrity.txt"
ATTESTATION = b"JARVIS ordinary local verification\ninitial deployment witness\n"


def refuse(reason):
    raise Refusal(reason)


def private_path(p, *, directory=False, missing=False):
    try:
        s = p.lstat()
    except FileNotFoundError:
        if missing:
            return False
        refuse("STATE_NOT_INITIALIZED")
    mode_ok = stat.S_ISDIR(s.st_mode) if directory else (stat.S_ISREG(s.st_mode) and s.st_nlink == 1)
    if not mode_ok or s.st_mode & 0o077 or s.st_uid != os.geteuid():
        refuse("STATE_IDENTITY_OR_MODE_MISMATCH")
    return True


@contextmanager
def lock(state):
    fd = os.open(state / "worker.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.geteuid() or s.st_nlink != 1 or s.st_mode & 0o077:
            refuse("LOCK_IDENTITY_MISMATCH")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            refuse("BUSY")
        yield
    finally:
        os.close(fd)


def state_space(state):
    if shutil.disk_usage(state).free < DISK_RESERVE:
        refuse("STATE_STORAGE_MARGIN_LOW")


def check_state(state):
    inputs = state / "inputs"
    db = state / "queue.sqlite"
    private_path(inputs, directory=True)
    private_path(db)
    private_path(state / "queue.sqlite-journal", missing=True)
    if db.stat().st_size > DB_LIMIT:
        refuse("STATE_SIZE_LIMIT")
    return db, inputs


def bounded_store(db, inputs):
    store = Store(db, inputs)
    try:
        if store.db.execute("SELECT id FROM projects WHERE id<>? LIMIT 1", (PROJECT,)).fetchone():
            refuse("FOREIGN_QUEUE")
        pages = DB_LIMIT // store.db.execute("PRAGMA page_size").fetchone()[0]
        if store.db.execute("PRAGMA max_page_count=" + str(pages)).fetchone()[0] != pages:
            refuse("STATE_SIZE_LIMIT")
        return store
    except BaseException:
        store.close()
        raise


def put_attestation(target):
    if private_path(target, missing=True):
        if target.stat().st_size != len(ATTESTATION) or target.read_bytes() != ATTESTATION:
            refuse("INSTALL_WITNESS_DIFFERS")
        return
    with os.fdopen(os.open(target, os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as f:
        f.write(ATTESTATION)
        f.flush()
        os.fsync(f.fileno())


def initialize(state):
    marker = state / "initialized"
    with lock(state):
        if private_path(marker, missing=True):
            with bounded_store(*check_state(state)):
                return {"status": "INITIALIZED_ALREADY"}
        if (state / "queue.sqlite").exists() or (state / "queue.sqlite").is_symlink():
            refuse("INITIALIZATION_INCOMPLETE_NO_RESET")
        # INPUTS and the admission are created only on explicit package provisioning.
        state_space(state)
        inputs = state / "inputs"
        inputs.mkdir(mode=0o700, exist_ok=True)
        private_path(inputs, directory=True)
        put_attestation(inputs / PIN)
        with Store(state / "queue.sqlite", inputs, create=True) as store:
            queued = store.submit(PROJECT, "sha256", PIN, digest(ATTESTATION), digest(ATTESTATION))
        with os.fdopen(os.open(marker, os.O_CREAT | os.O_WRONLY | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as marker_file:
            marker_file.write(b"JARVIS ordinary state v1\n")
            marker_file.flush()
            os.fsync(marker_file.fileno())
        d = os.open(state, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
        return {"status": "INITIALIZED", "installation_check_id": queued["task_id"]}


def validate_running_marker(state):
    marker = state / "initialized"
    private_path(marker)
    if marker.stat().st_size != len(b"JARVIS ordinary state v1\n") or marker.read_bytes() != b"JARVIS ordinary state v1\n":
        refuse("STATE_MARKER_INVALID")


def valid_input(inputs, name):
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name):
        refuse("INVALID_INPUT")
    p = inputs / name
    # This is controlled local service input, not a path chosen for a host probe.
    s = p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != os.geteuid() or s.st_nlink != 1 or s.st_mode & 0o077:
        refuse("INPUT_NOT_PRIVATE_REGULAR")
    if s.st_size > MAX_BYTES:
        refuse("INPUT_SIZE_LIMIT")


def submit(store, args):
    if not isinstance(args.sha256, str) or not HEX.fullmatch(args.sha256):
        refuse("INVALID_SOURCE_HASH")
    if args.operation == "sha256":
        if args.expected != args.sha256:
            refuse("INVALID_EXPECTED_HASH")
        expected = args.expected
    else:
        if not re.fullmatch(r"[0-9]{1,7}", args.expected):
            refuse("INVALID_EXPECTED_LINE_COUNT")
        expected = int(args.expected)
        if expected > MAX_BYTES:
            refuse("INVALID_EXPECTED_LINE_COUNT")
    valid_input(store.fixtures, args.input)
    if store.db.execute("SELECT count(*) FROM tasks").fetchone()[0] >= TASK_LIMIT:
        refuse("QUEUE_RETENTION_LIMIT")
    # Submit is not an execution effect. Claim enforces the durable STOP atomically.
    # An already submitted duplicate cannot generate a second task or receipt.
    if store.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
        refuse("GLOBAL_STOP")
    return store.submit(PROJECT, args.operation, args.input, expected, args.sha256)


def wake(store):
    state = store.status()
    if state["global_stop"]:
        return {"status": "STOP"}
    if any(t["status"] == "LEASED" and t["lease_until"] > time.time()
           and t["project"] == PROJECT and t["capability"] in CAPABILITIES
           for t in state["tasks"]):
        return {"status": "LEASE_WAIT"}
    lease = store.claim(OWNER, seconds=LEASE_SECONDS, available=CAPABILITIES, allowed_projects=(PROJECT,))
    if lease is None:
        return {"status": "STOP" if store.status()["global_stop"] else "IDLE"}
    if lease["project"] != PROJECT or lease["capability"] != "local" or lease["op"] not in OPS:
        refuse("SCOPE_INVARIANT")
    try:
        valid_input(store.fixtures, lease["input"])
        proposal = observe(store.fixtures, lease["op"], lease["input"])
        valid_input(store.fixtures, lease["input"])
    except (OSError, Refusal):
        # Do not let Store.finish perform a second read of an unadmitted input.
        # These transactional methods are pinned with the rest of the core.
        with store.tx():
            current = store._active(lease, time.time())
            outcome = store._terminal(current, "BLOCK", "INPUT_NOT_ADMITTED")
    else:
        outcome = store.finish(lease, proposal)
    return {**outcome, "generation": lease["generation"], "attempt": lease["attempts"]}


def receipt(store, ident):
    if not HEX.fullmatch(ident):
        refuse("INVALID_TASK_ID")
    s = store.status()
    t = next((t for t in s["tasks"] if t["id"] == ident and t["project"] == PROJECT), None)
    if t is None:
        refuse("TASK_NOT_FOUND")
    r = next((r for r in s["receipts"] if r["task_id"] == ident), None)
    return {"status": t["status"], "task_id": ident, "generation": t["generation"],
            "receipt": json.loads(r["evidence"]) if r else None, "reason": t["reason"]}


def redact_reason(exc):
    if isinstance(exc, Refusal):
        val = str(exc)
        return val if re.fullmatch(r"[A-Z][A-Z_]{1,63}", val) else "REQUEST_REFUSED"
    if isinstance(exc, sqlite3.Error):
        if getattr(exc, "sqlite_errorcode", None) in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
            return "STATE_BUSY"
        return "STATE_DATABASE_ERROR"
    if isinstance(exc, OSError):
        return "STATE_STORAGE_ERROR" if exc.errno in {errno.ENOSPC, errno.EDQUOT} else "LOCAL_IO_ERROR"
    return "STATE_INVALID"


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--state", default=DEFAULT_STATE)
    sub = cli.add_subparsers(dest="action", required=True)
    for name in ("init", "wake", "status", "stop", "resume"):
        sub.add_parser(name)
    req = sub.add_parser("submit")
    req.add_argument("operation", choices=sorted(OPS))
    req.add_argument("input")
    req.add_argument("sha256")
    req.add_argument("expected")
    rec = sub.add_parser("receipt")
    rec.add_argument("task_id")
    args = cli.parse_args(argv)
    os.umask(0o077)
    at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    try:
        if os.geteuid() == 0:
            refuse("ROOT_FORBIDDEN")
        state = Path(args.state)
        if not state.is_absolute() or state != state.resolve():
            refuse("STATE_PATH_NOT_CANONICAL")
        private_path(state, directory=True)
        if args.action == "init":
            out = initialize(state)
        else:
            validate_running_marker(state)
            db, inputs = check_state(state)
            if args.action in {"wake", "submit"}:
                state_space(state)
                with lock(state), bounded_store(db, inputs) as store:
                    out = wake(store) if args.action == "wake" else submit(store, args)
            else:
                with bounded_store(db, inputs) as store:
                    if args.action in {"stop", "resume"}:
                        store.stop(value=args.action == "stop")
                        out = {"status": "STOP" if args.action == "stop" else "RESUME"}
                    elif args.action == "receipt":
                        out = receipt(store, args.task_id)
                    else:
                        s = store.status()
                        counts = {name: 0 for name in ("PENDING", "LEASED", "DONE_VERIFIED", "BLOCK", "PARK", "UNKNOWN")}
                        for t in s["tasks"]:
                            if t["project"] == PROJECT:
                                counts[t["status"]] += 1
                        out = {"status": "STOP" if s["global_stop"] else "AVAILABLE",
                               "global_stop": s["global_stop"], "counts": counts}
        ended = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        print(canonical({"at_utc": ended, "started_utc": at, **out}))
        return 2 if args.action == "wake" and out["status"] == "BLOCK" else 0
    except (OSError, ValueError, sqlite3.Error, Refusal) as exc:
        reason = redact_reason(exc)
        print(canonical({"at_utc": at, "status": "BUSY" if reason == "BUSY" else "BLOCK", "reason": reason}))
        return 0 if args.action == "wake" and reason in {"BUSY", "STALE_OR_STOPPED_LEASE"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
