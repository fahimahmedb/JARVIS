#!/usr/bin/env python3
"""Frozen DEV protocol. Two synthetic families; not a hidden final or model test."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile
import time
from jarvis.core import Refusal
from jarvis.memory import GitMemory, DocumentGrant
from tools.recovered_skill_guards import SourceEvidence, verify_bound_quote, Refusal as QuoteRefusal
from tools.m06_l10_receipt_dev import inspect_receipt

PATH = "receipts/decision.md"
FAMILIES = (
    ("maintenance", "snapshot transfer completed", "snapshot transfer rejected"),
    ("training", "reference calculation verified", "reference calculation contradicted"),
)
ENV = {"PATH": os.defpath, "LANG": "C", "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "fixture",
       "GIT_AUTHOR_EMAIL": "fixture@example.invalid", "GIT_COMMITTER_NAME": "fixture",
       "GIT_COMMITTER_EMAIL": "fixture@example.invalid", "GIT_TERMINAL_PROMPT": "0"}
def git(repo, *args):
    return subprocess.run(["git", "-c", "protocol.allow=never", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
                          env=ENV, capture_output=True, check=True, timeout=5).stdout.decode().strip()

def commit(repo, text):
    (repo / PATH).parent.mkdir(exist_ok=True)
    (repo / PATH).write_text(text, encoding="utf-8")
    git(repo, "add", PATH)
    git(repo, "commit", "-m", "synthetic receipt version")
    return git(repo, "rev-parse", "HEAD"), git(repo, "rev-parse", "HEAD:"+PATH)

def fixture(root, name, text):
    repo = root / name
    repo.mkdir()
    git(repo, "init", "-b", "main")
    c,b = commit(repo,text)
    return repo, GitMemory(root,name,name), DocumentGrant(name,c,((PATH,b),))

def legacy(uri, text, quote):
    data=text.encode("utf-8")
    return verify_bound_quote(1,quote,{1:SourceEvidence(uri,hashlib.sha256(data).hexdigest(),data)},{1:uri})

def deny(call, expected):
    try:
        call()
    except (Refusal,QuoteRefusal) as exc:
        assert str(exc)==expected,(str(exc),expected)
        return
    raise AssertionError("unexpected acceptance "+expected)

def main():
    timings=[]
    for family, positive, negative in FAMILIES:
        start=time.monotonic()
        with tempfile.TemporaryDirectory(prefix="l10-fixture-") as tmp:
            root=Path(tmp)
            old="DEV: "+positive+"\n"
            current="DECISION: "+negative+"\nNOTE: not "+positive+"\n"
            repo, a, oldgrant=fixture(root,"a",old)
            _, b, other=fixture(root,"b","OTHER: "+positive+"\n")
            olduri="https://fixture.invalid/a/blob/"+oldgrant.commit+"/"+PATH
            assert legacy(olduri,old,positive)["scope"]=="BOUND_TEXT_ONLY"
            nominal=inspect_receipt(a,oldgrant,PATH,positive)
            assert nominal["blob"]==oldgrant.sources[0][1] and nominal["context"]==old.strip()
            assert nominal["claim_status"]=="UNKNOWN" and nominal["authority_granted"] is False
            print(family,"nominal BASELINE_BOUND CANDIDATE_BOUND PASS",flush=True)
            c,oid=commit(repo,current)
            grant=DocumentGrant("a",c,((PATH,oid),))
            # The legacy helper is behaving within its text-only contract:
            # stale evidence supplied as trusted remains a bound quotation.
            assert legacy(olduri,old,positive)["scope"]=="BOUND_TEXT_ONLY"
            deny(lambda:inspect_receipt(a,oldgrant,PATH,positive),"CANONICAL_HEAD_DRIFT")
            print(family,"stale BASELINE_BOUND CANDIDATE_REFUSED PASS",flush=True)
            deny(lambda:inspect_receipt(a,other,PATH,positive),"DOCUMENT_PROJECT_NOT_GRANTED")
            print(family,"cross_project CANDIDATE_REFUSED PASS",flush=True)
            wrong=DocumentGrant("a",c,((PATH,other.sources[0][1]),))
            deny(lambda:inspect_receipt(a,wrong,PATH,positive),"DOCUMENT_BLOB_MISMATCH")
            print(family,"wrong_blob CANDIDATE_REFUSED PASS",flush=True)
            deny(lambda:inspect_receipt(a,grant,"receipts/private.md",positive),"DOCUMENT_PATH_NOT_GRANTED")
            print(family,"wrong_path CANDIDATE_REFUSED PASS",flush=True)
            result=inspect_receipt(a,grant,PATH,positive)
            assert result["context"]=="NOTE: not "+positive
            assert result["claim_status"]=="UNKNOWN" and result["authority_granted"] is False
            print(family,"negation CONTEXT_PRESERVED NO_PROMOTION PASS",flush=True)
            assert inspect_receipt(a,grant,PATH,negative)["context"]=="DECISION: "+negative
            (repo/PATH).write_text("FAKE: "+positive+"\n")
            assert inspect_receipt(a,grant,PATH,negative)["blob"]==oid
            print(family,"uncommitted_worktree IGNORED PASS",flush=True)
            c2,oid2=commit(repo,current+"DUPLICATE: "+positive+"\n")
            duplicate=DocumentGrant("a",c2,((PATH,oid2),))
            deny(lambda:inspect_receipt(a,duplicate,PATH,positive),"QUOTE_NOT_EXACT_OR_AMBIGUOUS")
            print(family,"ambiguous REFUSED PASS",flush=True)
            # Restore baseline procedure without editing either source code or fixture HEAD.
            before=git(repo,"rev-parse","HEAD")
            assert legacy(olduri,old,positive)["scope"]=="BOUND_TEXT_ONLY"
            assert git(repo,"rev-parse","HEAD")==before
            print(family,"baseline_reusable NO_MUTATION PASS",flush=True)
        timings.append(round(time.monotonic()-start,3))
    print("DEV_FAMILY_CASES=9/9,9/9",flush=True)
    print("DEV_WALL_SECONDS",json.dumps(timings),flush=True)
    print("PASS_L10_RECEIPT_COMPOSITION_DEV=18/18",flush=True)
    print("MODEL_LEARNING=NOT_EXECUTED HUMAN_TIME=UNKNOWN FINAL_BLIND=NOT_EXECUTED",flush=True)

if __name__=="__main__":
    main()
