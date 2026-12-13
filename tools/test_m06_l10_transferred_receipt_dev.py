#!/usr/bin/env python3
"""M06 independent-process receipt consumer witness, no model or network.

Worker receives only a fixed synthetic byte object and its grant. Parent
holds current Git HEAD and a synthetic running guard. This tests the result
boundary, not authenticated cross-host transport or native dispatch.
"""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts")]
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant, document_page, pinned_document_from_bytes
from jarvis.model import strict_json
from tools.m06_l10_receipt_dev import inspect_receipt
from tools.m06_l10_receipt_dev_test import fixture, commit, PATH
from tools.m06_l10_transferred_receipt_dev import inspect_transferred_receipt

def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def worker(mode):
    # Test-only fixed invocation. Not a generic service endpoint.
    req = strict_json(sys.stdin.buffer.read(200001))
    assert type(req) is dict and set(req) == {"project","commit","path","blob","raw"}
    assert req["project"] == "a" and req["path"] == PATH
    raw = base64.b64decode(req["raw"], validate=True)
    assert len(raw) <= 100000
    grant = DocumentGrant(req["project"],req["commit"],((req["path"],req["blob"]),))
    doc = pinned_document_from_bytes(grant,req["path"],req["blob"],raw)
    pages = [document_page(doc,i) for i in range(max(1,len(doc.segments)))]
    if mode == "fail":
        sys.stdout.write('{"pages":')
        sys.stdout.flush()
        return 17
    if mode == "partial":
        pages.pop()
    print(json.dumps({"pid":os.getpid(),"pages":pages,
                      "maxrss_native_units":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
                     ensure_ascii=False,separators=(",",":")))
    return 0


def main():
    assert sys.flags.isolated and __debug__
    with tempfile.TemporaryDirectory(prefix="m06-transfer-") as tmp:
        root=Path(tmp).resolve()
        quote="snapshot transfer accepted"
        data=("x"*16383+"€\n"+"synthetic context\n"*1300+
              "DECISION: not "+quote+"\n")
        repo,memory,grant=fixture(root,"a",data)
        assert len(data.encode())>32768
        request=json.dumps({"project":grant.project,"commit":grant.commit,
                            "path":PATH,"blob":dict(grant.sources)[PATH],
                            "raw":base64.b64encode(data.encode()).decode()}).encode()
        running=True
        def current(g,p):
            return running and g == grant and p == PATH and memory.head() == g.commit
        def run(mode):
            start=time.monotonic()
            p=subprocess.run([sys.executable,"-I","-B",__file__,"--worker",mode],
                             input=request,capture_output=True,timeout=10)
            return p,round(time.monotonic()-start,4)
        def accept(pages,guard=current,g=grant,path=PATH):
            return inspect_transferred_receipt(g,path,quote,pages,guard)
        def refuse(name,fn,expected=None):
            try:
                fn()
            except Refusal as exc:
                if expected is not None:
                    assert str(exc)==expected,(name,str(exc),expected)
                print("TRANSFER_CASE",name,"REFUSED",str(exc),flush=True)
            else:
                raise AssertionError(name+" accepted")
        p,elapsed=run("full")
        assert p.returncode==0 and len(p.stdout)<250000
        record=strict_json(p.stdout); pages=record["pages"]
        assert record["pid"]!=os.getpid() and len(pages)>=3
        result=accept(pages)
        baseline=inspect_receipt(memory,grant,PATH,quote)
        assert result=={**baseline,"controller_coverage":"COMPLETE_VERIFIED"}
        assert result["context"]=="DECISION: not "+quote and result["authority_granted"] is False
        assert result["claim_status"]=="UNKNOWN"
        print("TRANSFER_CASE separate_process_exact_context PASS",
              "pid",record["pid"],"pages",len(pages),"request_bytes",len(request),
              "response_bytes",len(p.stdout),"elapsed",elapsed,
              "maxrss_native_units",record["maxrss_native_units"],flush=True)

        incomplete,_=run("partial")
        assert incomplete.returncode==0
        refuse("successful_but_partial_worker",lambda:accept(strict_json(incomplete.stdout)["pages"]))
        corrupt=copy.deepcopy(pages)
        corrupt[-1]["text"]=corrupt[-1]["text"].replace("not "+quote,"YES "+quote)
        assert len(corrupt[-1]["text"].encode())==len(pages[-1]["text"].encode())
        corrupt[-1]["segment_sha256"]=sha(corrupt[-1]["text"].encode())
        fullsha=sha("".join(page["text"] for page in corrupt).encode())
        for page in corrupt:
            page["source_sha256"]=fullsha
        refuse("forged_self_consistent_hashes",lambda:accept(corrupt),"DOCUMENT_COVERAGE_IDENTITY")
        other=DocumentGrant("b",grant.commit,grant.sources)
        refuse("foreign_scope_even_identical_bytes",lambda:accept(pages,g=other),
               "TRANSFER_AUTHORITY_NOT_CURRENT")

        failed,_=run("fail")
        assert failed.returncode==17 and failed.stdout==b'{"pages":'
        # No result accepted when the worker dies or a response is incomplete.
        print("TRANSFER_CASE disconnected_worker_no_result PASS",flush=True)
        recovered,elapsed=run("full")
        assert recovered.returncode==0
        again=strict_json(recovered.stdout)
        assert again["pid"]!=record["pid"] and again["pages"]==pages
        assert accept(again["pages"])==result
        print("TRANSFER_CASE fresh_process_retry_read_only PASS",
              "pid",again["pid"],"elapsed",elapsed,flush=True)

        checks=0
        def late(g,p):
            nonlocal checks
            checks+=1
            return checks<4 and current(g,p)
        refuse("revoked_at_final_controller_check",lambda:accept(pages,guard=late),
               "TRANSFER_AUTHORITY_NOT_CURRENT")
        assert checks==4
        def broken(*args):
            raise OSError("PRIVATE_FIXTURE_SECRET")
        refuse("guard_exception_fail_closed",lambda:accept(pages,guard=broken),
               "TRANSFER_AUTHORITY_NOT_CURRENT")
        running=False
        refuse("stopped_before_use",lambda:accept(pages),"TRANSFER_AUTHORITY_NOT_CURRENT")
        running=True
        commit(repo,data+"NEW VERSION\n")
        assert memory.head()!=grant.commit
        refuse("old_result_after_canonical_head_moves",lambda:accept(pages),
               "TRANSFER_AUTHORITY_NOT_CURRENT")
        print("PASS_SCOPE_M06_TRANSFERRED_RECEIPT_DEV=10/10",flush=True)
        print("CONTROLLER_PID",os.getpid(),"PLATFORM",sys.platform,
              "PYTHON",sys.version.split()[0],"NATIVE_MAXRSS",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
              flush=True)
        print("MODEL=NOT_EXECUTED REAL_TRANSPORT=NOT_EXECUTED AUTHORITY_GRANTED=FALSE",flush=True)
    print("OWN_FIXTURES_REMOVED",not root.exists(),flush=True)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--worker":
        raise SystemExit(worker(sys.argv[2]))
    if len(sys.argv)!=1:
        raise SystemExit(2)
    main()
