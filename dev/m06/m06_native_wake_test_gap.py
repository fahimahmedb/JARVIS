"""Independent M06 DEV composition for the two new documentary advisory classes."""
from hashlib import sha1,sha256
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"dev/m05/lease-readback"))
from test_authorized_advice_view import Example, S, COUNTS
from tests import test_m03_authorized_advice_wake as runner
from jarvis.authorized_advice_readback import advice_for_current, BOUND
from dev.m02.l06_tool_judgment import direct_judgment


def need(ok):
    if not ok:
        raise AssertionError("independent wake-to-gap view mismatch")


def case(root,mode,expected):
    root.mkdir(mode=0o700)
    db,stock,state=runner.fixture.initial(root,mode=mode)
    wire=(root/"read-wire").read_bytes()
    (root/"read-wire").unlink()
    native,_=runner.run("wake",root)
    need(native["wakes"]==native["verified"]==1 and native["verified_source_reads"]==7
         and native["phase"]=="EXITED" and native["read_wire_absent"]
         and native["companion"]==[runner.READY])
    source=Path(state["checkout"]).resolve(strict=True)
    need(source.is_relative_to(root) and source!=root)
    shutil.rmtree(source)
    need(not (root/"read-wire").exists())
    fixture=Example(root,(db,stock,state),mode,signed_wire=wire)
    before=fixture.snapshot()
    need(len(before["tasks"])==len(before["receipts"])==1)
    with fixture.lock() as grant, fixture.store_class(db,stock) as view, fixture.store_class(db,stock) as fence, fence.tx():
        same=fixture.controller.read_result(view,grant.signed_read)
        advice=advice_for_current(fixture.controller,view,fence,signed_read=grant.signed_read,
                                  current_readback=same,checkpoint_dir=root,may_release=lambda:True)
        need(advice.status==BOUND and advice.readback==same)
        tool,=[r for r in advice.advice["outils"] if r["outil"]=="git.source"]
        if mode=="one_archived_failure":
            loc,=tool["test"]["sources"]
        else:
            need(tool["test"]["etat"]=="NON_ETABLI" and not tool["test"]["sources"])
            loc=tool["exigence"]["source"]
        ref=advice.resolve(loc["source"],loc["ligne"])
        need(ref["outil"]=="git.source" and ref["etape"]==expected["reference_type"] and ref["constat"]==expected["observed"])
        def current():
            return advice.resolve(loc["source"],loc["ligne"])==ref
        prior_rule=direct_judgment(advice.advice,current,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
        need(prior_rule["decision_route"]=="RULE_NOT_DETERMINATE" and prior_rule["public_action"] is None
             and prior_rule["wire_calls"]==0 and prior_rule["new_execution_authority"] is False)
        leases=fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        attempts=fence.db.execute("SELECT attempts FROM tasks").fetchone()[0]
        need(leases==attempts==1)
    page=fixture.serve()
    blob=sha1(f"blob {len(page)}\0".encode()+page).hexdigest()
    need(blob==expected["body_git_blob"] and sha256(page).hexdigest()==expected["body_sha256"])
    need([int(n) for n in COUNTS.findall(page)]==expected["counters"])
    need(not any(x.encode() in page for x in (S,fixture.original.task_id,fixture.original.receipt_sha256)))
    need(fixture.snapshot()==before and not (root/"read-wire").exists())
    return {"body_git_blob":blob,"reference_type":ref["etape"],"observation":ref["constat"],"one_lease":True,
            "one_attempt":True,"sources_removed_before_read":True,"native_wake":"EXITED",
            "m02_prior_rule":"RULE_NOT_DETERMINATE","m02_wire_calls":0,"store_unchanged":True}


def main():
    attested=json.loads((ROOT/"dev/m05/lease-readback/documentary-test-gap-view-receipt.json").read_bytes())
    with tempfile.TemporaryDirectory(prefix="m06-native-wake-documentary-class-") as work:
        base=Path(work).resolve()
        result={mode:case(base/mode,mode,expected) for mode,expected in attested["results"].items()}
    need(result["one_archived_failure"]["body_git_blob"]!=result["one_archived_test_missing"]["body_git_blob"])
    print(json.dumps({"scope":"ISOLATED_DEV_TRUE_WAKE_SIGNED_READBACK_AND_TWO_NEW_VIEW_CLASSES",
                     "both_7_19_3_3_3":True,"matched_m05_bytes":True,"cases":result,
                     "model_calls":0,"real_gateway_or_device":False,"service_deployed":False},sort_keys=True))


if __name__=="__main__":
    main()
