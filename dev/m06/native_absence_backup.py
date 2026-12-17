"""M06 closed copy only: classify a historical native zero-match observation.

No active controller, lease, document re-read or required external archive.
An optional independent report pin improves identity checks, not authority.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import re
import sqlite3
import sys

from dev.m06.delivery_snapshot import read_bytes
from jarvis.core import Refusal, SAFE_NAME, canonical, digest
from jarvis.model import strict_json

HEX40 = re.compile(r"[a-f0-9]{40}")
HEX64 = re.compile(r"[a-f0-9]{64}")
REASON = "D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH"
EVENTS = ("D04_FIXTURE_ATTEMPT","D04_FIXTURE_BUNDLE_BOUND","D04_LITERAL_ABSENCE_REVIEWED","BLOCK")
REPORT = "JARVIS-M03-D04-LITERAL-ABSENCE/1"
OUTPUT = "JARVIS-M06-NATIVE-ABSENCE-COPY/1"
KEYS = {"schema","status","task_id","project","source_commit","attempt_id","generation","request_digest",
        "objective_version","envelope_sha256","profiled_fence_sha256","review_sha256",
        "observations_sha256","scope_sha256","paths","literals_checked","matched_lines",
        "authority_granted","citations","task_finish","live_mission_finish","semantic_claim",
        "no_retry","report_sha256"}


def need(ok):
    if not ok:
        raise Refusal("UNVERIFIED_NATIVE_ABSENCE_COPY")


def hexadecimal(x, pattern=HEX64):
    return type(x) is str and pattern.fullmatch(x) is not None


def event(conn, task, kind):
    rows = conn.execute("SELECT seq,detail FROM events WHERE task_id=? AND kind=? ORDER BY seq LIMIT 2",
                       (task,kind)).fetchall()
    need(len(rows)==1 and type(rows[0][1]) is str and 0 < len(rows[0][1]) <= 16384)
    t, wire = rows[0]
    value = strict_json(wire)
    need(type(t) is int and type(value) is dict and canonical(value)==wire)
    return t,value


def inspect(path, *, project, task_id, expected_report_sha256=None):
    need(type(project) is str and SAFE_NAME.fullmatch(project) and hexadecimal(task_id)
         and (expected_report_sha256 is None or hexadecimal(expected_report_sha256)))
    raw = read_bytes(path)  # closed, no sidecars, bounded before loading
    with closing(sqlite3.connect(":memory:")) as db:
        need(hasattr(db,"deserialize"))
        db.deserialize(raw)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        found={r[0]:r[1] for r in db.execute(
            "SELECT name,type FROM sqlite_master WHERE name IN ('projects','control','tasks','events','receipts')")}
        need(found=={k:"table" for k in ("projects","control","tasks","events","receipts")})
        need([tuple(r) for r in db.execute("PRAGMA quick_check(1)")] == [("ok",)])
        stop=db.execute("""SELECT p.stopped,c.stopped FROM projects p CROSS JOIN control c
                          WHERE p.id=? AND c.id=1 LIMIT 2""",(project,)).fetchall()
        need(len(stop)==1 and all(type(v) is int and v in (0,1) for v in stop[0]))
        row=db.execute("""SELECT status,reason,attempts,generation,owner,lease_until,source_sha
                          FROM tasks WHERE id=? AND project=? LIMIT 2""",(task_id,project)).fetchall()
        need(len(row)<=1)
        result=dict(schema=OUTPUT,scope="CLOSED_COPY_ONLY",task_id=task_id,project=project,
                    snapshot_sha256=digest(raw),snapshot_stopped=any(stop[0]),
                    current_authority="UNKNOWN", current_runtime="NOT_OBSERVED",
                    authority_granted=False, resume_allowed=False, dispatch="NOT_REQUESTED")
        if not row:
            need(expected_report_sha256 is None)
            return dict(result,status="TASK_NOT_IN_COPY")
        record=row[0]
        if record["reason"] != REASON:
            need(expected_report_sha256 is None)
            return dict(result,status="NO_CLASSIFIABLE_NEGATIVE_OBSERVATION")
        need(tuple(record)[:6]==("BLOCK",REASON,1,1,None,None) and hexadecimal(record["source_sha"]) and
             db.execute("SELECT 1 FROM receipts WHERE task_id=? LIMIT 1",(task_id,)).fetchone() is None)
        submitted_seq,submitted=event(db,task_id,"SUBMITTED")
        markers=db.execute("SELECT detail FROM events WHERE task_id=? AND kind=? LIMIT 2",
                           (task_id,"D04_FIXTURE_QUEUE_ENROLLED")).fetchall()
        need(len(markers)<=1)
        bound_queue=None
        if markers:
            marker=markers[0][0]
            item=strict_json(marker)
            need(type(item) is dict and item.keys()=={"contract_sha256"}
                 and hexadecimal(item["contract_sha256"]) and canonical(item)==marker)
            catalog=db.execute("SELECT task_id,detail FROM events WHERE kind=? LIMIT 2",
                               ("D04_FIXTURE_CATALOG_ENROLLED",)).fetchall()
            need(len(catalog)==1 and catalog[0][0] is None)
            roster=strict_json(catalog[0][1])
            need(type(roster) is dict and roster.keys()=={"projects"}
                 and type(roster["projects"]) is list and project in roster["projects"]
                 and all(type(p) is str and SAFE_NAME.fullmatch(p) for p in roster["projects"])
                 and roster["projects"]==sorted(set(roster["projects"]))
                 and canonical(roster)==catalog[0][1])
            bound_queue=item["contract_sha256"]
        ordered=[event(db,task_id,kind) for kind in EVENTS]
    sequence=[submitted_seq]+[s for s,_ in ordered]
    need(sequence == sorted(set(sequence)))
    intent,binding,wrapped,terminal=[item for _,item in ordered]
    need(wrapped.keys()=={"result"} and type(wrapped["result"]) is dict)
    report=wrapped["result"]
    extra={"origin_sha256","queue_contract_sha256"}
    origin=submitted.get("origin")
    need(type(origin) is dict and submitted.keys()=={"origin","origin_sha256"}
         and digest(canonical(origin).encode("utf-8"))==submitted["origin_sha256"]
         and origin.get("commit")==report.get("source_commit")
         and origin.get("source_sha")==record["source_sha"])
    if report.keys()==KEYS|extra:
        need(report["origin_sha256"]==submitted["origin_sha256"]
             and report["queue_contract_sha256"]==bound_queue)
    need(report.keys() in (KEYS,KEYS|extra) and report["schema"]==REPORT
         and report["status"]=="DEV_REQUESTED_LITERALS_ABSENT"
         and report["task_id"]==task_id==binding.get("id")
         and report["project"]==project==intent.get("project")
         and report["attempt_id"]==intent.get("attempt_id")==binding.get("attempt_id")
         and report["generation"]==intent.get("generation")==1
         and terminal=={"reason":REASON,"generation":1}
         and all(report[k]==binding.get(k) for k in ("profiled_fence_sha256","envelope_sha256","objective_version"))
         and all(hexadecimal(report[k]) for k in ("attempt_id","request_digest","envelope_sha256",
                  "profiled_fence_sha256","review_sha256","observations_sha256","scope_sha256","report_sha256"))
         and hexadecimal(report["source_commit"],HEX40)
         and type(report["generation"]) is int and type(report["objective_version"]) is int
         and 1 <= report["objective_version"] and type(report["paths"]) is int
         and 1 <= report["paths"] <= 8 and type(report["literals_checked"]) is int
         and report["paths"] <= report["literals_checked"] <= 4 * report["paths"]
         and type(report["citations"]) is type(report["matched_lines"]) is int
         and report["citations"]==report["matched_lines"]==0 and report["semantic_claim"]=="UNKNOWN"
         and report["task_finish"]==report["live_mission_finish"]=="NOT_EXECUTED"
         and report["authority_granted"] is False and report["no_retry"] is True)
    pin=digest(canonical({k:v for k,v in report.items() if k!="report_sha256"}).encode("utf-8"))
    need(pin==report["report_sha256"] and (expected_report_sha256 is None or expected_report_sha256==pin))
    return dict(result,status="HISTORICAL_ABSENCE_LOCALLY_CONSISTENT_UNATTESTED",
                report_sha256=pin, independent_pin_matched=None if expected_report_sha256 is None else True,
                source_commit=report["source_commit"],paths=report["paths"], literals_checked=report["literals_checked"],
                literal_matches=0,semantic_claim="UNKNOWN", task_finish="NOT_EXECUTED",
                report_binds_origin_and_queue=report.keys()==KEYS|extra)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("snapshot","project","task-id"):
        p.add_argument("--"+key,required=True)
    p.add_argument("--expected-report-sha256")
    a=p.parse_args(argv)
    try:
        out=inspect(a.snapshot,project=a.project,task_id=a.task_id,
                    expected_report_sha256=a.expected_report_sha256)
    except (Refusal, ValueError, UnicodeError, TypeError, OSError, sqlite3.Error, RecursionError):
        print('{"status":"UNVERIFIED_NATIVE_ABSENCE_COPY"}',file=sys.stderr)
        return 2
    print(canonical(out))
    return 0


if __name__=="__main__":
    sys.exit(main())
