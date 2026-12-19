"""A whole renamed/reordered archive is not a second witness (signed DEV)."""
from __future__ import annotations

import argparse
from pathlib import Path
import runpy
import tempfile

from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import ROOT,fixture,need,COUNT_KEYS
from dev.m04.bound_tool_advice import TOOLS
from jarvis.authorized_advice_readback import BOUND,advice_for_current
from jarvis.core import Store,canonical


def check(base,name,example):
    ex,wire=fixture(base,name,example)
    before=ex.snapshot()
    with Store(ex.db,ex.stock) as view,Store(ex.db,ex.stock) as fence:
        need(len(view.status()["receipts"])==1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
        with fence.tx():
            native=ex.controller.read_result(view,wire)
            read=advice_for_current(ex.controller,view,fence,signed_read=wire,current_readback=native,
                                    checkpoint_dir=ex.path,may_release=lambda:True)
            need(read.status==BOUND)
            facts=for_decision(read,native,requested_tools=TOOLS,may_release=lambda:True)
            result=dict(counters=[native["result"][k] for k in COUNT_KEYS],
                        decision=read.advice["decision"],
                        rows={r["outil"]:{
                            "state":r["test"]["etat"],
                            "distinct_documentary_records":r["test"]["preuves_distinctes"],
                            "refs":r["test"]["sources"],
                        } for r in read.advice["outils"]},packet=facts)
    need(ex.snapshot()==before)
    return result


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--expect",choices=("old","corrected"),required=True)
    args=cli.parse_args(argv)
    names=("nominal","full_archive_relabelled")
    if args.expect=="corrected":
        names+=("same_archive_disagrees","separate_failure")
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-archive-identity-") as p:
        reports={x:check(Path(p),x,example) for x in names}
    for r in reports.values():
        need(r["counters"]==[7,19,3,3,3])
    label="distinct_documentary_records"
    need([x[label] for x in reports["nominal"]["rows"].values()]==[1]*5)
    if args.expect=="old":
        need([x[label] for x in reports["full_archive_relabelled"]["rows"].values()]==[2]*5)
    else:
        need(reports["nominal"]==reports["full_archive_relabelled"])
        ambig=reports["same_archive_disagrees"]["rows"]["git.source"]
        conflict=reports["separate_failure"]["rows"]["git.source"]
        need(ambig["state"]=="IDENTITE_CONTRADICTOIRE" and ambig[label] is None)
        need(conflict["state"]=="RESULTATS_CONTRADICTOIRES" and conflict[label]==2)
    print(canonical(dict(schema="JARVIS-M04-TEXT-ARCHIVE-IDENTITY-DEV/1",expect=args.expect,scenarios=reports,
                         body_relabel_equivalence_compares_documentary_claims_not_execution_authorship=True,
                         same_documentary_counts=True,one_native_lease_receipt_per_case=True,
                         source_reopened=False,oracle=False,model=False,real_private_transport=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
