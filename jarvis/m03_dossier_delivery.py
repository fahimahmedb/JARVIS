"""Persist one offline documentary delivery per owner request, without a daemon.

Use a private state directory you control. The caller authorizes the local
document read separately. No production queue, model, tools, or network.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager, closing
import fcntl
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

from .core import Refusal, canonical, digest
from .m03_manual_review_chain import run as read_and_review
from .m04_dossier import parse_dossier
from .m04_plan import _read_plan
from .model import strict_json

SCHEMA = "JARVIS-M03-OFFLINE-DOSSIER-DELIVERY/1"
REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
HEX64 = re.compile(r"[a-f0-9]{64}")


def require(ok, code):
    if not ok:
        raise Refusal("M03_DELIVERY_" + code)


def signed_shape(value, field):
    return dict(value, **{field: digest(canonical(value).encode("utf-8"))})


def has_digest(value, field):
    return (type(value) is dict and type(value.get(field)) is str
            and value[field] == digest(canonical({k: v for k, v in value.items() if k != field}).encode("utf-8")))


def private_file(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or info.st_nlink != 1):
        os.close(fd)
        raise Refusal("M03_DELIVERY_PRIVATE_STATE")
    return fd


class Delivery:
    def __init__(self, path):
        p = Path(path)
        # No recursive directory creation: path must be under a directory chosen
        # by the local operator. Disallow redirected/shared state directories.
        p.mkdir(mode=0o700, exist_ok=True)
        s = p.lstat()
        require(stat.S_ISDIR(s.st_mode) and s.st_uid == os.getuid()
                and not (s.st_mode & 0o077), "PRIVATE_STATE")
        self.base = p.resolve(strict=True)
        self.file = self.base / "state.sqlite"
        os.close(private_file(self.file))
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS control (id INTEGER PRIMARY KEY CHECK(id=1), "
                      "stopped INTEGER NOT NULL, epoch INTEGER NOT NULL)")
            c.execute("INSERT OR IGNORE INTO control VALUES (1, 0, 0)")
            c.execute("CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, contract TEXT NOT NULL, "
                      "attempt INTEGER NOT NULL, state TEXT NOT NULL, report TEXT)")

    @contextmanager
    def tx(self):
        with closing(sqlite3.connect(self.file, timeout=5, isolation_level=None)) as c:
            c.execute("PRAGMA journal_mode=DELETE")
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except BaseException:
                c.rollback()
                raise
            else:
                c.commit()

    @staticmethod
    def control(c):
        return c.execute("SELECT stopped,epoch FROM control WHERE id=1").fetchone()

    def set_stop(self, stopped):
        require(type(stopped) is bool, "STOP_ARGUMENT")
        with self.tx() as c:
            previous, epoch = self.control(c)
            if bool(previous) is not stopped:
                epoch += 1
                c.execute("UPDATE control SET stopped=?,epoch=? WHERE id=1", (int(stopped), epoch))
            return {"status": "STOPPED" if stopped else "READY", "stop_epoch": epoch}

    def status(self, name):
        self.check_id(name)
        with self.tx() as c:
            stopped, epoch = self.control(c)
            row = c.execute("SELECT attempt,state FROM requests WHERE id=?", (name,)).fetchone()
        status = row[1] if row else "NOT_ADMITTED"
        if status == "READING":
            # A row alone never proves a process is active. If the read lock
            # is free after re-reading the row, the previous reader is gone.
            try:
                with self.read_slot():
                    with self.tx() as c:
                        stopped, epoch = self.control(c)
                        row = c.execute("SELECT attempt,state FROM requests WHERE id=?", (name,)).fetchone()
                    status = "INTERRUPTED_NO_RESULT" if row[1] == "READING" else row[1]
            except Refusal as exc:
                if str(exc) != "M03_DELIVERY_BUSY":
                    raise
                status = "READ_REGISTERED_NO_RESULT"
        return dict(request_id=name, status=status, attempts=row[0] if row else 0,
                    stopped=bool(stopped), stop_epoch=epoch)

    @staticmethod
    def check_id(name):
        require(type(name) is str and REQUEST.fullmatch(name), "REQUEST_ID")

    @contextmanager
    def read_slot(self):
        fd = private_file(self.base / "read.lock")
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Refusal("M03_DELIVERY_BUSY") from exc
            yield
        finally:
            os.close(fd)

    @staticmethod
    def check_report(report, contract):
        fields = {"schema", "status", "mode", "project", "commit", "plan_sha256",
                  "source_receipt_sha256", "handoff_sha256", "literal_review_sha256",
                  "counts", "semantic_claim", "independent_authorship", "summary_fr_reviewed",
                  "profile_screen_reviewed", "remote_freshness", "authority_granted",
                  "mission_qualified", "task_finish", "model_used", "report_sha256"}
        count_fields = {"paths", "distinct_contents", "queries", "references",
                        "displayed_coordinates", "bytes"}
        require(type(report) is dict and report.keys() == fields
                and type(report.get("counts")) is dict and report["counts"].keys() == count_fields
                and all(type(n) is int and n >= 0 for n in report["counts"].values())
                and all(type(report[k]) is str and HEX64.fullmatch(report[k])
                        for k in ("source_receipt_sha256", "handoff_sha256", "literal_review_sha256"))
                and report["project"] == "JARVIS"
                and report["semantic_claim"] == report["independent_authorship"] == "UNKNOWN"
                and report["summary_fr_reviewed"] is report["profile_screen_reviewed"] is False
                and report["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
                and has_digest(report, "report_sha256")
                and report.get("schema") == "JARVIS-M03-MANUAL-READ-AND-REVIEW/1"
                and report.get("status") == "LITERAL_FIELDS_RECOMPUTED"
                and all(report.get(k) == contract[k] for k in ("commit", "mode", "plan_sha256"))
                and report.get("model_used") is False
                and report.get("authority_granted") is False
                and report.get("mission_qualified") is False
                and report.get("task_finish") == "NOT_EXECUTED", "REPORT_SCOPE")

    def verified_payload(self, name, attempt, report, contract):
        payload = strict_json(report)
        require(has_digest(payload, "delivery_sha256")
                and payload.keys() == {"schema", "request_id", "attempt", "status",
                                       "report", "delivery_sha256"}
                and payload.get("request_id") == name
                and type(payload.get("attempt")) is int and payload["attempt"] == attempt
                and payload.get("schema") == SCHEMA
                and payload.get("status") == "DELIVERED_OFFLINE_READ", "STORED_DELIVERY")
        self.check_report(payload.get("report"), contract)
        return payload

    def readback(self, name, pin, *, expected_delivery=None):
        """Read a completed, identified local delivery, never retry the source."""
        self.check_id(name)
        require(type(pin) is str and HEX64.fullmatch(pin), "PLAN_PIN")
        with self.tx() as c:
            stopped, _ = self.control(c)
            require(not stopped, "STOPPED")
            row = c.execute("SELECT contract,attempt,state,report FROM requests WHERE id=?",
                            (name,)).fetchone()
            require(row is not None and row[2] == "DELIVERED", "NO_COMMITTED_REPORT")
            contract = strict_json(row[0])
            require(type(contract) is dict and contract.get("plan_sha256") == pin, "PLAN_PIN")
            payload = self.verified_payload(name, row[1], row[3], contract)
            if expected_delivery is not None:
                require(type(expected_delivery) is str and expected_delivery == payload["delivery_sha256"],
                        "REPORT_PIN")
            return payload

    def run(self, name, plan_raw, pin, *, root, mode):
        self.check_id(name)
        plan = parse_dossier(plan_raw, expected_plan_sha256=pin)
        require(plan.mode == mode, "MODE")
        contract = dict(plan_sha256=pin, commit=plan.grant.commit, mode=mode)
        bound = canonical(contract)
        with self.read_slot():
            with self.tx() as c:
                stopped, epoch = self.control(c)
                require(not stopped, "STOPPED")
                row = c.execute("SELECT contract,attempt,state,report FROM requests WHERE id=?",
                                (name,)).fetchone()
                if row:
                    old, attempt, state, report = row
                    require(old == bound, "REQUEST_CONFLICT")
                    if state == "DELIVERED":
                        return self.verified_payload(name, attempt, report, contract)
                    require(state in {"READING", "FAILED_NO_RESULT", "STOP_INVALIDATED"}
                            and report is None, "STORED_STATE")
                else:
                    attempt = 0
                attempt += 1
                c.execute("INSERT INTO requests VALUES (?,?,?,?,NULL) ON CONFLICT(id) DO UPDATE "
                          "SET attempt=excluded.attempt,state=excluded.state",
                          (name, bound, attempt, "READING"))
            try:
                report = read_and_review(plan_raw, pin, root=root, mode=mode)
                self.check_report(report, contract)
            except Exception:
                with self.tx() as c:
                    stopped_now, epoch_now = self.control(c)
                    state = "STOP_INVALIDATED" if stopped_now or epoch != epoch_now else "FAILED_NO_RESULT"
                    c.execute("UPDATE requests SET state=? WHERE id=?", (state, name))
                raise
            with self.tx() as c:
                stopped_now, epoch_now = self.control(c)
                blocked = bool(stopped_now or epoch != epoch_now)
                if blocked:
                    c.execute("UPDATE requests SET state='STOP_INVALIDATED' WHERE id=?", (name,))
                else:
                    payload = signed_shape(dict(schema=SCHEMA, request_id=name, attempt=attempt,
                                                status="DELIVERED_OFFLINE_READ", report=report),
                                           "delivery_sha256")
                    c.execute("UPDATE requests SET state='DELIVERED',report=? WHERE id=?",
                              (canonical(payload), name))
            require(not blocked, "STOP_INVALIDATED")
            return payload


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir", required=True)
    s = p.add_subparsers(dest="action", required=True)
    for act in ("stop", "resume"):
        s.add_parser(act)
    stat_cmd = s.add_parser("status")
    stat_cmd.add_argument("--request-id", required=True)
    readback = s.add_parser("readback")
    readback.add_argument("--request-id", required=True)
    readback.add_argument("--expected-plan-sha256", required=True)
    readback.add_argument("--expected-delivery-sha256")
    run = s.add_parser("run")
    run.add_argument("--request-id", required=True)
    run.add_argument("--plan", required=True)
    run.add_argument("--expected-plan-sha256", required=True)
    root = run.add_mutually_exclusive_group(required=True)
    root.add_argument("--capture")
    root.add_argument("--repo-root")
    args = p.parse_args(argv)
    try:
        job = Delivery(args.state_dir)
        if args.action == "status":
            out = job.status(args.request_id)
        elif args.action == "readback":
            out = job.readback(args.request_id, args.expected_plan_sha256,
                               expected_delivery=args.expected_delivery_sha256)
        elif args.action in {"stop", "resume"}:
            out = job.set_stop(args.action == "stop")
        else:
            historical = args.capture is not None
            out = job.run(args.request_id, _read_plan(args.plan), args.expected_plan_sha256,
                          root=args.capture if historical else args.repo_root,
                          mode="HISTORICAL_CAPTURE_ONLY" if historical else "LOCAL_MAIN_ONLY")
    except (Refusal, ValueError, UnicodeError, KeyError, TypeError, OSError, sqlite3.Error,
            RecursionError, EOFError) as exc:
        # Never echo corpus text or filesystem paths in a failed command.
        code = str(exc) if type(exc) is Refusal and re.fullmatch(r"M03_DELIVERY_[A-Z_]+", str(exc)) else "INPUT_OR_REVIEW_REJECTED"
        print(canonical(dict(status="NO_DELIVERY", reason=code)), file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
