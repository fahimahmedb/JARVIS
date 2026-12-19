"""M04: verified facts across the native fence, with an exact past model refusal."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import re
import runpy
import shutil
import sys
import tempfile
from unittest.mock import patch

from dev.m04.authorized_decision_facts import for_decision
from dev.m04.bound_tool_advice_fixture import make as make_identity_fixture
from dev.m04.cross_tool_advice_fixture import ROOT,need
from dev.m04.signed_advice_restart_fixture import initial
from dev.m04.textual_evidence_wake_fixture import build
from jarvis.authorized_advice_readback import BOUND,COUNT_ONLY,advice_for_current
from jarvis.core import Store,Refusal,canonical,digest
from jarvis.model import strict_json
from tests.test_m03_authorized_textual_profile import run as native_wake


SUBJECT=("git.source",)
IDENTITY="manifest_same_execution_disagrees"
CASES=("nominal","archived_copy","separate_failure","quoted_not_tested","legacy_no_profile",IDENTITY)
COUNT_KEYS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")


def rejects(call,*args,**kwargs):
    try:
        call(*args,**kwargs)
    except Refusal:
        return True
    return False


def fixture(base,mode,example):
    root=base/mode
    root.mkdir(mode=0o700)
    with patch("dev.m04.signed_advice_restart_fixture.make",make_identity_fixture if mode==IDENTITY else build):
        db,stock,state=initial(root,mode=mode)
    wire=(root/"read-wire").read_bytes()
    (root/"read-wire").unlink()
    pin=None if mode in ("legacy_no_profile",IDENTITY) else digest(canonical(state["request"]).encode())
    done=native_wake(root,"wake",pin)
    need(done.returncode==0)
    summary=strict_json(done.stdout)
    need(summary["wakes"]==1 and summary["verified_source_reads"]==7 and summary["read_wire_absent"])
    tree=Path(state["checkout"]).resolve(strict=True)
    need(tree.is_relative_to(root) and tree!=root)
    shutil.rmtree(tree)
    return example(root,(db,stock,state),mode,signed_wire=wire),wire


def frame_counts(frame):
    return list(map(int,re.findall(rb"<dd>(\d+)</dd>",frame)))


def evaluate(runs,raw_model):
    seen={}
    report={}
    for mode,(demo,wire) in runs.items():
        subjects=("git.manifest",) if mode==IDENTITY else SUBJECT
        # A foreign tool's string, even when received from a configured
        # decision callback, cannot be labeled as a confirming rule.
        original=demo.snapshot()
        bad_calls=[]
        def unauthenticated_model_reply(*args,**kwargs):
            bad_calls.append(1)
            return raw_model
        normal=demo.serve()
        attacked=demo.serve(decision_rule=unauthenticated_model_reply)
        need(normal==attacked and demo.snapshot()==original)
        need("confirmé par la règle M02 sans modèle".encode() not in attacked and raw_model.encode() not in attacked)
        if mode in ("nominal","archived_copy","separate_failure"):
            need(bool(bad_calls))
        with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
            need(len(view.status()["receipts"])==1)
            need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
            with fence.tx():
                native=demo.controller.read_result(view,wire)
                seen[mode]=native
                admitted=advice_for_current(demo.controller,view,fence,signed_read=wire,current_readback=native,
                                    checkpoint_dir=demo.path,may_release=lambda:True)
                args=dict(requested_tools=subjects,may_release=lambda:True)
                packet=for_decision(admitted,native,**args)
                need(rejects(for_decision,raw_model,native,**args))
                need(rejects(for_decision,strict_json(raw_model),native,**args))
                need(rejects(for_decision,admitted,native,requested_tools=("not_admitted",),may_release=lambda:True))
                need(rejects(for_decision,admitted,native,requested_tools=subjects+subjects,may_release=lambda:True))
                # Counts alone never mint an optional facts packet.
                if mode=="legacy_no_profile":
                    need(admitted.status==COUNT_ONLY and packet is None and b"avis indisponible" in attacked)
                else:
                    need(admitted.status==BOUND and [x["tool"] for x in packet["tools"]]==list(subjects))
                    fact,=packet["tools"]
                    need(fact["requirement"]["stage"]=="PLAN" and fact["delivery_statement"]["stage"]=="DELIVERY"
                         and fact["observed_use"]=="NON_ETABLI" and fact["current_service"]=="NON_VERIFIE")
                    expected={"nominal":{"PASS"},"archived_copy":{"PASS"},
                              "separate_failure":{"PASS","FAIL"},"quoted_not_tested":set(),IDENTITY:{"PASS","FAIL"}}[mode]
                    tests=fact["archived_tests"]["references"]
                    need(all(x["stage"]=="TEST" for x in tests) and {x["constat"] for x in tests}==expected)
                    if mode==IDENTITY:
                        need(fact["archived_tests"]["state"]=="IDENTITE_CONTRADICTOIRE" and not bad_calls
                             and b"avis indisponible" in attacked)
                    public=canonical(packet)
                    need(not any(x in public for x in ("decision_route","prochaine_action","receipt_sha256","task_id",
                       "journal_20261217","nouvelle_verification","execution","observation_sha256","lease","repository",
                       native["task_id"],native["receipt_sha256"])))
                    # A second native readback with equal figures is not this
                    # attempt. An alias cannot be used to switch tools.
                    if mode!="nominal":
                        need(seen["nominal"]["result"]==native["result"] and
                             rejects(for_decision,admitted,seen["nominal"],**args))
                    def wrong_tool(source,line):
                        valid=admitted.resolve(source,line)
                        return {**valid,"outil":"task.verify"}
                    need(rejects(for_decision,replace(admitted,resolve=wrong_tool),native,**args))
                    current=iter((True,False))
                    need(rejects(for_decision,admitted,native,requested_tools=subjects,
                                 may_release=lambda:next(current)))
            if packet is not None:
                # The authentic resolver itself is bound to the ended native
                # fence, even if an old caller returns True.
                need(rejects(for_decision,admitted,native,**args))
        counts=[native["result"][x] for x in COUNT_KEYS]
        need(frame_counts(attacked)==counts)
        report[mode]=dict(same_html_without_model=normal==attacked,counters=counts,
                          candidate_callback_checked=bool(bad_calls),packet=packet)
    need(report["nominal"]["packet"]==report["archived_copy"]["packet"])
    need(all(x["counters"]==[7,19,3,3,3] for x in report.values()))
    return report


def main(argv=None):
    args=sys.argv[1:] if argv is None else argv
    need(len(args)==1 and re.fullmatch(r"[a-f0-9]{64}",args[0]))
    raw=sys.stdin.buffer.read(4097)
    need(0<len(raw)<=4096 and digest(raw)==args[0])
    model=raw.decode()
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-facts-not-model-") as p:
        root=Path(p)
        report=evaluate({mode:fixture(root,mode,example) for mode in CASES},model)
    print(canonical(dict(schema="JARVIS-M04-AUTHORIZED-DECISION-FACTS-WITNESS/1",
                         rejected_previous_model_sha256=args[0],scenarios=report,
                         immutable_store_on_delivery=True,signed_current_readback_required=True,
                         no_model_invoked=True,no_model_output_in_frame=True,
                         actual_original_corpus_read=False,iphone=False,oracle=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
