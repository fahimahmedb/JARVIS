"""Independent M06 fixture: two relevant failures with equal business priority."""
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"dev/m05/lease-readback"))
from dev.m04.bound_tool_advice import CHALLENGE,DELIVERY,LOG,PREFIX,SFD,TOOLS
from dev.m04.l06_representative_fixture import TERMS
from dev.m04.run_dossier import material,PATHS,SIZES,_prepare
from tests import test_m03_authorized_advice_wake as runner
from test_authorized_advice_view import Example,COUNTS,S
from jarvis.authorized_advice_readback import BOUND,advice_for_current
from jarvis.core import canonical,digest

LOCK="d3de93784d2742e9fe3461bfd20c8ff3db578bb2d6f64e26bf23425cefb9c233"


def need(ok):
    if not ok:
        raise AssertionError("independent tied advisory scope check failed")


def materialize(root,*,mode):
    need(mode=="m06_equal_priority")
    data=material()
    wanted={"git.manifest","task.verify"}
    sections={
        SFD:[dict(stage="PLAN",tool=t,value="SPECIFIE") for t in TOOLS],
        DELIVERY:[dict(stage="DELIVERY",tool=t,value="DECLARATION_DU_LOT") for t in TOOLS],
        LOG:[dict(stage="TEST",tool=t,value="FAIL" if t in wanted else "PASS",
                  execution="journal_fixture") for t in TOOLS],
    }
    for path,rows in sections.items():
        new=b"".join(PREFIX+canonical(r).encode()+b"\n" for r in rows)
        n=SIZES[PATHS.index(path)]
        need(len(new)<=n)
        data[path]=new+b" "*(n-len(new))
    repo,commit,rows=_prepare(root,data)
    request=dict(owner="fixture-owner",recipient="fixture-recipient",repository="fixture/l06-advice",commit=commit,
                 task_id=digest(canonical([mode,commit]).encode()),
                 files=[dict(path=x["path"],blob_oid=x["blob_oid"],sha256=x["sha256"],terms=list(terms))
                        for x,terms in zip(rows,TERMS,strict=True)])
    return repo,request,tuple(map(len,data.values()))


def main():
    raw=(ROOT/"m06_equal_priority.synthetic.json").read_bytes()
    need(sha256(raw).hexdigest()==LOCK)
    expected=json.loads(raw)["expected"]
    with tempfile.TemporaryDirectory(prefix="m06-priority-tie-") as p:
        work=Path(p).resolve()
        with patch.object(runner.fixture,"make",materialize):
            db,stock,state=runner.fixture.initial(work,mode="m06_equal_priority")
        wire=(work/"read-wire").read_bytes()
        (work/"read-wire").unlink()
        awake,_=runner.run("wake",work)
        need(awake["wakes"]==awake["verified"]==1 and awake["verified_source_reads"]==7
             and awake["read_wire_absent"] and awake["phase"]=="EXITED" and awake["companion"]==[runner.READY])
        source=Path(state["checkout"]).resolve(strict=True)
        need(source.is_relative_to(work) and source!=work)
        shutil.rmtree(source)
        read=Example(work,(db,stock,state),"m06_equal_priority",signed_wire=wire)
        before=read.snapshot()
        with read.lock() as grant, read.store_class(db,stock) as view, read.store_class(db,stock) as fence, fence.tx():
            live=read.controller.read_result(view,grant.signed_read)
            accepted=advice_for_current(read.controller,view,fence,signed_read=grant.signed_read,
                             current_readback=live,checkpoint_dir=work,may_release=lambda:True)
            need(accepted.status==BOUND and accepted.readback==live)
            need(all(r["usage"]["etat"]=="NON_ETABLI" and r["actualite"]=="NON_VERIFIEE" for r in accepted.advice["outils"]))
            order=expected["recommendation_mentions_exactly"]
            need([x for x in TOOLS if x in accepted.advice["prochaine_action"]]==order)
            recovered=[]
            for required in expected["justifications"]:
                row,=[r for r in accepted.advice["outils"] if r["outil"]==required["tool"]]
                need(row["test"]["etat"]=="ECHEC_CONSIGNE")
                loc,=row["test"]["sources"]
                fact=accepted.resolve(loc["source"],loc["ligne"])
                observed={"tool":fact["outil"],"stage":fact["etape"],"value":fact["constat"],
                          "ref":{"source":loc["source"],"line":loc["ligne"]}}
                need(observed==required)
                recovered.append(observed)
            need(fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
            need(fence.db.execute("SELECT attempts FROM tasks").fetchone()[0]==1)
        calls=[]
        def counted_rule(*args,**kwargs):
            calls.append(1)
            return direct_judgment(*args,**kwargs)
        html=read.serve(decision_rule=counted_rule)
        need(calls==[] and "règle M02".encode() not in html)
        need([int(d) for d in COUNTS.findall(html)]==expected["counts"])
        recommendation,=re.findall(r"<p><strong>Recommandation :</strong>\s*(.*?)</p>",html.decode(),re.S)
        need([x for x in TOOLS if x in recommendation]==order)
        need(expected["must_not_recommend"] not in recommendation)
        anchor_ids=set(re.findall(rb'href="#avis-justification-(\d+)"',html))
        target_ids=set(re.findall(rb'id="avis-justification-(\d+)"',html))
        need(anchor_ids==target_ids and len(anchor_ids)==len(recovered)==2)
        need(not any(x.encode() in html for x in (S,read.original.task_id,read.original.receipt_sha256)))
        need(read.snapshot()==before and not (work/"read-wire").exists())
    print(json.dumps({"scope":"ISOLATED_DEV_TIED_ARCHIVED_FAILURES_NATIVE_WAKE",
        "case_sha256":LOCK,"correct_order_and_same_signed_result":True,"facts":recovered,
        "distinct_authorized_justifications":len(anchor_ids),"html_sha256":sha256(html).hexdigest(),
        "counts":expected["counts"],"one_lease":True,"store_unchanged":True,"m02_confirmation_not_attempted_for_tied_failure":True,
        "model_calls":0,"server_or_iphone":False},sort_keys=True))


if __name__=="__main__":
    main()
