"""Independent, read-only recheck of the two published M01 copy counts.

No package runner, service, network or Store. Both source files must be authorized
local byte copies, explicitly named by the caller. Paths in the receipt are only
labels; they are never opened as filesystem paths.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import sys

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

MAX_BYTES=128*1024
SOURCES=("ROADMAP.md","MANDAT.md")
EXPECTED_SCOPE="jarvis-ordinary-document-copy"
HEX40=re.compile(r"[0-9a-f]{40}")
HEX64=re.compile(r"[0-9a-f]{64}")


def need(ok):
    if not ok:
        raise Refusal("COPY_COUNT_RECHECK_MISMATCH")


def is_hex(value, pattern):
    return type(value) is str and pattern.fullmatch(value) is not None


def read(path):
    fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= MAX_BYTES)
        b=stream.read(MAX_BYTES+1)
        need(len(b) <= MAX_BYTES)
        return b


def check(receipt_wire, expected_receipt_sha256, local):
    need(type(receipt_wire) is bytes and is_hex(expected_receipt_sha256,HEX64)
         and digest(receipt_wire)==expected_receipt_sha256 and type(local) is dict
         and set(local)==set(SOURCES))
    receipt=strict_json(receipt_wire.decode("utf-8"))
    need(type(receipt) is dict and receipt.get("scope")==EXPECTED_SCOPE
         and receipt.get("mode")=="CLOSED_REAL_PROJECT_COPY"
         and receipt.get("runtime_producer")=="NOT_ADMITTED"
         and all(type(receipt.get(k)) is int and receipt[k]==0
                 for k in ("oracle_writes","external_effects"))
         and is_hex(receipt.get("commit"),HEX40))
    rows=receipt.get("results")
    need(type(rows) is list and len(rows)==len(SOURCES) and all(type(r) is dict for r in rows)
         and tuple(r.get("path") for r in rows)==SOURCES)
    distinctions=[]
    for r in rows:
        data=local[r["path"]]
        need(type(data) is bytes and 0 < len(data) <= MAX_BYTES)
        blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()
        need(type(r.get("bytes")) is int and r["bytes"]==len(data)
             and r.get("blob")==blob and r.get("source_sha256")==digest(data))
        lines=data.decode("utf-8").split("\n")
        queries=r.get("queries")
        need(type(queries) is list and 1 <= len(queries) <= 8)
        seen=set()
        for row in queries:
            need(type(row) is dict)
            q=row.get("query")
            need(type(q) is str and 0 < len(q) <= 128 and q.isprintable()
                 and q not in seen and type(row.get("matching_lines")) is int)
            seen.add(q)
            n=sum(q in line for line in lines)
            need(n==row["matching_lines"])
            distinctions.append(n)
    return dict(schema="JARVIS-M06-CLOSED-COPY-COUNTS/1",status="PINNED_LITERAL_COUNTS_REPRODUCED",
                files=len(rows),queried_pairs=len(distinctions),zero_matches=distinctions.count(0),
                counts=distinctions,receipt_sha256=expected_receipt_sha256,
                runtime_producer="NOT_ADMITTED",task_executed=False,authority_granted=False)


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    for key in ("receipt","expected-receipt-sha256","roadmap","mandat"):
        a.add_argument("--"+key,required=True)
    arg=a.parse_args(argv)
    try:
        result=check(read(arg.receipt),arg.expected_receipt_sha256,
                     {"ROADMAP.md":read(arg.roadmap),"MANDAT.md":read(arg.mandat)})
    except (Refusal, ValueError, UnicodeError, OSError, TypeError, RecursionError):
        print('{"status":"UNVERIFIED_COPY_COUNTS"}',file=sys.stderr)
        return 2
    print(canonical(result))
    return 0


if __name__=="__main__":
    sys.exit(main())
