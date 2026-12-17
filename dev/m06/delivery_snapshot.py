"""Read one documentary delivery in an already closed, isolated SQLite copy.

Only the offline M03 delivery schema is supported. Takes no lock on the original
database and never starts the service. Snapshot STOP is historical, not authority.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024  # bounded in-memory diagnostic, not a backup policy
MAX_RECEIPT_TEXT = 64 * 1024
REPORT = "JARVIS-M03-MANUAL-READ-AND-REVIEW/1"
DELIVERY = "JARVIS-M03-OFFLINE-DOSSIER-DELIVERY/1"
SCHEMA = "JARVIS-M06-OFFLINE-DELIVERY-SNAPSHOT/1"
HEX40 = re.compile(r"[a-f0-9]{40}")
HEX64 = re.compile(r"[a-f0-9]{64}")
REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MODES = {"HISTORICAL_CAPTURE_ONLY", "LOCAL_MAIN_ONLY"}
COUNTERS = {"paths","distinct_contents","queries","references","displayed_coordinates","bytes"}


def need(condition, reason):
    if not condition:
        raise Refusal(reason)


def check_hex(value, regex=HEX64):
    return type(value) is str and regex.fullmatch(value) is not None


def verify_digest(data, field):
    return type(data) is dict and check_hex(data.get(field)) and \
        data[field] == digest(canonical({k: v for k,v in data.items() if k != field}).encode())


def read_bytes(path):
    p = Path(path)
    for suffix in ("-wal", "-shm", "-journal"):
        need(not os.path.lexists(str(p) + suffix), "SNAPSHOT_HAS_SIDECAR")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        first = os.fstat(stream.fileno())
        need(stat.S_ISREG(first.st_mode) and 0 < first.st_size <= MAX_SNAPSHOT_BYTES,
             "SNAPSHOT_NOT_BOUNDED_FILE")
        data = stream.read(MAX_SNAPSHOT_BYTES + 1)
        last = os.fstat(stream.fileno())
        need(first.st_size == len(data) == last.st_size and first.st_ctime_ns == last.st_ctime_ns
             and first.st_mtime_ns == last.st_mtime_ns, "SNAPSHOT_CHANGED")
    for suffix in ("-wal", "-shm", "-journal"):
        need(not os.path.lexists(str(p) + suffix), "SNAPSHOT_HAS_SIDECAR")
    need(data.startswith(b"SQLite format 3\0"), "SNAPSHOT_NOT_SQLITE")
    return data


def parsed(value, limit):
    need(type(value) is str and 0 < len(value) <= limit, "SNAPSHOT_VALUE_SIZE")
    data = strict_json(value)
    need(type(data) is dict, "SNAPSHOT_VALUE_FORMAT")
    return data


def local_report(name, attempt, contract, text, expect_delivery):
    payload = parsed(text, MAX_RECEIPT_TEXT)
    need(payload.keys() == {"schema","request_id","attempt","status","report","delivery_sha256"}
         and payload["schema"] == DELIVERY and payload["status"] == "DELIVERED_OFFLINE_READ"
         and payload["request_id"] == name and type(payload["attempt"]) is int
         and payload["attempt"] == attempt and verify_digest(payload,"delivery_sha256"),
         "HISTORICAL_DELIVERY_INCONSISTENT")
    if expect_delivery is not None:
        need(payload["delivery_sha256"] == expect_delivery, "DELIVERY_PIN_MISMATCH")
    report = payload["report"]
    fields = {"schema","status","mode","project","commit","plan_sha256","source_receipt_sha256",
              "handoff_sha256","literal_review_sha256","counts","semantic_claim","independent_authorship",
              "summary_fr_reviewed","profile_screen_reviewed","remote_freshness","authority_granted",
              "mission_qualified","task_finish","model_used","report_sha256"}
    need(type(report) is dict and report.keys() == fields
         and report["schema"] == REPORT and report["status"] == "LITERAL_FIELDS_RECOMPUTED"
         and report["project"] == "JARVIS" and all(report[k] == contract[k] for k in contract)
         and all(check_hex(report[k]) for k in ("source_receipt_sha256","handoff_sha256",
                                                 "literal_review_sha256"))
         and report["semantic_claim"] == report["independent_authorship"] == "UNKNOWN"
         and report["task_finish"] == "NOT_EXECUTED"
         and report["remote_freshness"] == "NOT_ESTABLISHED_BY_THIS_COMMAND"
         and all(report[k] is False for k in ("summary_fr_reviewed","profile_screen_reviewed",
                                              "authority_granted","mission_qualified","model_used"))
         and verify_digest(report,"report_sha256"), "HISTORICAL_REPORT_INCONSISTENT")
    counts = report["counts"]
    need(type(counts) is dict and counts.keys() == COUNTERS
         and all(type(n) is int and n >= 0 for n in counts.values())
         and 1 <= counts["distinct_contents"] <= counts["paths"] <= 8
         and 2 <= counts["queries"] <= 4 * counts["paths"]
         and counts["references"] <= 4 * counts["paths"]
         and counts["references"] <= counts["displayed_coordinates"] <= 3 * counts["references"]
         and counts["bytes"] <= 4 * 1024 * 1024,
         "HISTORICAL_COUNTS_INCONSISTENT")
    return {"delivery_sha256":payload["delivery_sha256"],
            "report_sha256":report["report_sha256"],
            "source_receipt_sha256":report["source_receipt_sha256"],"counts":counts}


def inspect(path, name, pin, expect_delivery=None):
    need(type(name) is str and REQUEST.fullmatch(name) is not None
         and check_hex(pin) and (expect_delivery is None or check_hex(expect_delivery)),
         "EXPECTED_IDENTITY_INVALID")
    raw = read_bytes(path)
    with closing(sqlite3.connect(":memory:")) as conn:
        need(hasattr(conn,"deserialize"), "SNAPSHOT_READER_UNAVAILABLE")
        conn.deserialize(raw)
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        tables = {n: (t,) for n,t in conn.execute(
            "SELECT name,type FROM sqlite_master WHERE name IN ('control','requests')")}
        need(tables == {"control":("table",),"requests":("table",)}, "SNAPSHOT_SCHEMA")
        for table, names in (("control",["id","stopped","epoch"]),
                             ("requests",["id","contract","attempt","state","report"])):
            cols = [row[1] for row in conn.execute("PRAGMA table_info(" + table + ")")]
            need(cols == names, "SNAPSHOT_SCHEMA")
        need(conn.execute("PRAGMA quick_check(1)").fetchall() == [("ok",)], "SNAPSHOT_INTEGRITY")
        ctrl = conn.execute("SELECT id,stopped,epoch FROM control LIMIT 2").fetchall()
        need(len(ctrl) == 1 and all(type(v) is int for v in ctrl[0])
             and ctrl[0][0] == 1 and ctrl[0][1] in (0,1) and ctrl[0][2] >= 0,
             "SNAPSHOT_CONTROL")
        rows = conn.execute("SELECT contract,attempt,state,report FROM requests WHERE id=? LIMIT 2",
                            (name,)).fetchall()
    need(len(rows) <= 1, "SNAPSHOT_REQUEST_MULTIPLE")
    result = dict(schema=SCHEMA, request_id=name, expected_plan_sha256=pin,
                  snapshot_stopped=bool(ctrl[0][1]), snapshot_stop_epoch=ctrl[0][2],
                  snapshot_sha256=digest(raw), attempt=0, delivery=None,
                  delivery_pin_matched=None, current_authority="UNKNOWN",
                  current_service_state="NOT_OBSERVED", runtime_qualification="NOT_ESTABLISHED",
                  authority_granted=False, dispatch="NOT_REQUESTED")
    if not rows:
        need(expect_delivery is None, "DELIVERY_NOT_IN_SNAPSHOT")
        return dict(result,status="NO_REQUEST_IN_SNAPSHOT")
    contract, attempt, state, report = rows[0]
    contract = parsed(contract, 1024)
    need(contract.keys() == {"plan_sha256","commit","mode"} and contract["plan_sha256"] == pin
         and check_hex(contract["commit"],HEX40) and type(contract["mode"]) is str
         and contract["mode"] in MODES and type(attempt) is int and attempt > 0
         and type(state) is str, "SNAPSHOT_REQUEST_SCOPE")
    result["attempt"] = attempt
    if state == "DELIVERED":
        result["delivery"] = local_report(name, attempt, contract, report, expect_delivery)
        result["delivery_pin_matched"] = True if expect_delivery is not None else None
        return dict(result,status="HISTORICAL_DELIVERY_LOCALLY_CONSISTENT")
    need(state in ("READING","FAILED_NO_RESULT","STOP_INVALIDATED") and report is None,
         "SNAPSHOT_REQUEST_STATE")
    need(expect_delivery is None, "DELIVERY_NOT_IN_SNAPSHOT")
    return dict(result,status="REQUEST_RECORDED_WITHOUT_DELIVERY", snapshot_recorded_state=state)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, help="copy only, no live database")
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--expected-plan-sha256", required=True)
    parser.add_argument("--expected-delivery-sha256")
    args = parser.parse_args(argv)
    try:
        result = inspect(args.snapshot,args.request_id,args.expected_plan_sha256,
                         args.expected_delivery_sha256)
    except (Refusal, ValueError, UnicodeError, TypeError, OSError, sqlite3.Error, RecursionError):
        print('{"status":"UNVERIFIED_SNAPSHOT"}', file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
