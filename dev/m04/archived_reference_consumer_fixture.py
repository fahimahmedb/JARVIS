"""Receive a current advice only with the references this signed archive can support."""
from pathlib import Path
import runpy
import tempfile

from dev.m02.authorized_closed_advice import after_authorized_readback
from dev.m04.authorized_decision_facts_fixture import COUNT_KEYS, ROOT, fixture, need
from jarvis.authorized_advice_readback import advice_for_current
from jarvis.core import Store, canonical


def main():
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-only-current-archive-reference-") as p:
        demo,wire=fixture(Path(p),"full_archive_relabelled",example)
        original=demo.snapshot()
        with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
            with fence.tx():
                live=demo.controller.read_result(view,wire)
                release=advice_for_current(demo.controller,view,fence,signed_read=wire,current_readback=live,
                                           checkpoint_dir=demo.path,may_release=lambda:True)
                kept={"source":"E03","ligne":4}
                retired={"source":"E04","ligne":6}  # valid only in the previous overcount's view
                args=dict(tool="git.source",may_release=lambda:True)
                proposal={"action":"VERIFY_REAL_PILOT_USE","tool":"git.source","evidence":[kept],"usage":"NON_ETABLI"}
                valid=after_authorized_readback(release,live,proposal=canonical(proposal),**args)
                former=after_authorized_readback(release,live,proposal=canonical({**proposal,"evidence":[retired,kept]}),
                                                 **args)
                borrowed=after_authorized_readback(release,live,proposal=canonical({**proposal,"evidence":[retired]}),
                                                    **args)
                need(valid["advice"]==proposal and valid["origin"]=="CHECKED_PROPOSAL" and not valid["authority_granted"])
                need(all(r=={"status":"PROPOSAL_CONTRADICTS_VERIFIED_FACTS","advice":None,"authority_granted":False}
                         for r in (former,borrowed)))
        need(original==demo.snapshot())
        counts=[live["result"][k] for k in COUNT_KEYS]
        need(counts==[7,19,3,3,3])
    print(canonical(dict(schema="JARVIS-M04-ARCHIVE-REFERENCE-CONSUMER-DEV/1",counters=counts,
                         permitted_reference=kept,withdrawn_duplicate_reference=retired,
                         correct_proposal_is_checked=True,obsolete_full_proposal_refused=True,
                         duplicate_alone_refused=True,no_substitution=True,sqlite_unchanged=True,
                         newly_executed_task=False,source_reopened=False,model=False,oracle=False,iphone=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
