#!/usr/bin/env python3
"""Real Hermes registry + M04 find + M06 independent receipt verification.

DEV only: explicit synthetic local Git, no AIAgent, model or network.
Run with the pinned Hermes leaf modules in the same private checkout.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts")]
import utils
from utils.env import env_var_enabled
utils.env_var_enabled=env_var_enabled
from tools import registry as native
from jarvis.core import Refusal
from jarvis.memory import document_page, DocumentGrant
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
from tools.m06_l10_receipt_dev_test import fixture, commit, PATH
from tools.m06_l10_native_find_dev import verify_find_receipt


def main():
    assert sys.flags.isolated and __debug__
    with tempfile.TemporaryDirectory(prefix="m06-find-") as tmp:
        root=Path(tmp).resolve()
        query="transfer accepted"
        quote="archive transfer accepted"
        hidden="independent authority required"
        # Large input, negative context in the final segment. Another true
        # quotation exists in the source but is not exposed by this query.
        raw="synthetic filler\n"*3200+"RULE: "+hidden+"\nDECISION: not "+quote+"\n"
        repo,memory,grant=fixture(root,"a",raw)
        scope=str(root/"session")
        running=True
        def current(g,p):
            return (running and g==grant and p==PATH and memory.head()==g.commit
                    and native.current_session_tool_scope()==scope
                    and native.registry.snapshot_registration(TOOL_NAME,scope=scope) is not None)
        def read(g,p):
            if not current(g,p):raise Refusal("NOT_CURRENT")
            return memory.read_document(g,p)
        # Controller's full pages are acquired independently of the model-facing excerpt.
        doc=memory.read_document(grant,PATH)
        pages=[document_page(doc,i) for i in range(len(doc.segments))]
        assert len(pages)>3
        def verify(result,q=quote,guard=current):
            return verify_find_receipt(grant,PATH,query,q,pages,result,guard)
        def refuse(name,call,expected):
            try:call()
            except Refusal as exc:
                assert str(exc)==expected,(name,str(exc),expected)
                print("NATIVE_FIND_CASE",name,"REFUSED",str(exc),flush=True)
            else:raise AssertionError(name+" accepted")
        with bind_document_tool(native,scope=scope,grant=grant,reader=read,is_running=lambda:running):
            start=time.monotonic()
            wire=native.registry.dispatch(TOOL_NAME,{"path":PATH,"commit":grant.commit,"find":query})
            response=json.loads(wire)
            assert "error" not in response
            result=verify(response)
            assert result["context"]=="DECISION: not "+quote
            assert result["claim_status"]=="UNKNOWN" and result["authority_granted"] is False
            assert result["quote_visible_in_verified_excerpt"] is True
            assert result["model_coverage"]=="EXCERPTS_ONLY"
            full=sum(len(json.dumps(p,ensure_ascii=False,separators=(",",":")).encode()) for p in pages)
            compact=len(wire.encode())
            assert compact<full//10
            print("NATIVE_FIND_CASE exact_native_excerpt_and_context PASS",
                  "compact_bytes",compact,"full_bytes",full,"pages",len(pages),
                  "wall_s",round(time.monotonic()-start,4),flush=True)
            forged=copy.deepcopy(response)
            forged["search"]["matches"][0]["excerpt"]="DECISION: "+quote
            refuse("forged_excerpt_even_exact_source",lambda:verify(forged),"FIND_RESULT_MISMATCH")
            wrong=copy.deepcopy(response)
            wrong["search"]["matching_lines"]=True
            refuse("bool_not_count",lambda:verify(wrong),"FIND_RESULT_MISMATCH")
            refuse("true_quote_not_returned",lambda:verify(response,hidden),"QUOTE_NOT_IN_RETURNED_EXCERPTS")
            calls=0
            def late(g,p):
                nonlocal calls
                calls+=1
                return calls<6 and current(g,p)
            refuse("revoked_after_receipt_before_return",lambda:verify(response,guard=late),
                   "TRANSFER_AUTHORITY_NOT_CURRENT")
            assert calls==6
            commit(repo,raw+"NEW VERSION\n")
            refuse("stale_native_result",lambda:verify(response),"TRANSFER_AUTHORITY_NOT_CURRENT")
        assert native.registry.snapshot_registration(TOOL_NAME,scope=scope) is None
        refuse("scope_closed",lambda:verify(response),"TRANSFER_AUTHORITY_NOT_CURRENT")
        print("PASS_SCOPE_M06_NATIVE_FIND_RECEIPT_DEV=7/7",flush=True)
        print("MODEL=NOT_EXECUTED NATIVE_REGISTRY=ACTUAL NETWORK=NOT_EXECUTED AUTHORITY_GRANTED=FALSE",flush=True)
    print("OWN_FIXTURES_REMOVED",not root.exists(),flush=True)

if __name__=="__main__":main()
