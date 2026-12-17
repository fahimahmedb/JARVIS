"""M04 business acceptance across five named tools, with the exact M03 wake/M05 view."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import runpy
import shutil
import tempfile

from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical, digest
from tests.test_m03_authorized_advice_wake import run


ROOT=Path(__file__).resolve().parents[2]
CASES={
    "nominal":("git.source","POSITIF_CONSIGNE","Vérifier l’usage",("TEST",{"PASS"})),
    "manifest_failed":("git.manifest","ECHEC_CONSIGNE","Expliquer l’échec",("TEST",{"FAIL"})),
    "syntax_missing":("python.syntax","NON_ETABLI","Retrouver une preuve",("PLAN",{"SPECIFIE"})),
    "verify_failed":("task.verify","ECHEC_CONSIGNE","Expliquer l’échec",("TEST",{"FAIL"})),
    "project_conflict":("project.status","RESULTATS_CONTRADICTOIRES","Réconcilier la preuve",("TEST",{"PASS","FAIL"})),
    "project_conflict_and_verify_failed":("project.status","RESULTATS_CONTRADICTOIRES","Réconcilier la preuve",
                                        ("TEST",{"PASS","FAIL"})),
}


def need(condition):
    if not condition:
        raise AssertionError("M04 cross-tool business acceptance")


def scenario(base,mode,example_class,*,rule=None,capture_html=False):
    root=base/mode
    root.mkdir(mode=0o700)
    db,store_dir,state=fixture.initial(root,mode=mode)
    # The producer has no recipient claim; only this consumer process keeps it.
    read_wire=(root/"read-wire").read_bytes()
    (root/"read-wire").unlink()
    wake,_pid=run("wake",root)
    need(wake["wakes"]==1 and wake["verified"]==1 and wake["verified_source_reads"]==7
         and wake["read_wire_absent"] and wake["companion"]==["PRIVATE_COMPANION_CHECKPOINTED"])
    checkout=Path(state["checkout"]).resolve(strict=True)
    need(checkout.is_relative_to(root) and checkout!=root)
    shutil.rmtree(checkout)
    x=example_class(root,(db,store_dir,state),mode,signed_wire=read_wire)
    before=x.snapshot()
    raw=x.serve()
    need(x.snapshot()==before)
    with Store(db,store_dir) as view,Store(db,store_dir) as fence:
        need(len(view.status()["receipts"])==1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
        with fence.tx():
            native=x.controller.read_result(view,read_wire)
            row=advice_for_current(x.controller,view,fence,signed_read=read_wire,current_readback=native,
                           checkpoint_dir=root,may_release=lambda:True)
            need(row.status==BOUND)
            advice=row.advice
            tool,problem,action_prefix,(stage,outcomes)=CASES[mode] if rule is None else rule
            need(advice["prochaine_action"].startswith(action_prefix))
            aim=next(r for r in advice["outils"] if r["outil"]==tool)
            need(all(r["usage"]["etat"]=="NON_ETABLI" and r["actualite"]=="NON_VERIFIEE" for r in advice["outils"]))
            need(aim["test"]["etat"]==problem)
            refs=(aim["test"]["sources"] if stage=="TEST" else [aim["exigence"]["source"]])
            if stage=="PLAN":
                need(aim["test"]["sources"]==[])
            facts=[row.resolve(ref["source"],ref["ligne"]) for ref in refs]
            need(all(f["outil"]==tool and f["etape"]==stage for f in facts)
                 and {f["constat"] for f in facts}==outcomes)
            if mode=="project_conflict_and_verify_failed":
                by_tool={p["outil"]:p["test"]["etat"] for p in advice["outils"]}
                need(by_tool["task.verify"]=="ECHEC_CONSIGNE" and "task.verify" not in advice["prochaine_action"])
    markers=re.findall(rb"<dd>(\d+)</dd>",raw)
    need(list(map(int,markers))==[7,19,3,3,3])
    for private in (x.original.task_id,x.original.receipt_sha256,x.original.recipient):
        need(private.encode() not in raw)
    lead,=re.findall(r"<p><strong>Recommandation :</strong>\s*(.*?)</p>",raw.decode(),re.S)
    result=dict(tool=tool,evidence_state=problem,counters=list(map(int,markers)),authorized_claims=facts,
                advice_projection=advice,actual_html_summary=lead,html_sha256=digest(raw),
                source_removed_before_read=True,marks_current_use=False)
    return (result,raw) if capture_html else result


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--view-expectation",choices=("old","corrected"),required=True)
    args=cli.parse_args(argv)
    known=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))
    with tempfile.TemporaryDirectory(prefix="m04-cross-tool-advice-") as p:
        cases={name:scenario(Path(p),name,known["Example"]) for name in CASES}
    old_misdirections=0
    old_facts_only=0
    for name,row in cases.items():
        old_source="Vérifier l’usage de git.source" in row["actual_html_summary"]
        counts_only="avis indisponible" in row["actual_html_summary"]
        if args.view_expectation=="old":
            if name in ("manifest_failed","syntax_missing","verify_failed"):
                need(old_source and not counts_only)
                old_misdirections+=1
            elif name!="nominal":
                need(counts_only)
                old_facts_only+=1
            else:
                need(old_source and not counts_only)
        else:
            need(not counts_only and row["tool"] in row["actual_html_summary"])
            need(name=="nominal" or not old_source)
            if name=="project_conflict_and_verify_failed":
                need("task.verify" not in row["actual_html_summary"])
    print(canonical(dict(schema="JARVIS-M04-CROSS-TOOL-ADVICE-DEV/1",scenarios=cases,signed_wake=True,
                         immutable_store_on_delivery=True,same_counters=True,model_used=False,
                         oracle_used=False,iphone_used=False,original_files_used=False,
                         view_expectation=args.view_expectation,old_misdirections=old_misdirections,
                         old_facts_only=old_facts_only)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
