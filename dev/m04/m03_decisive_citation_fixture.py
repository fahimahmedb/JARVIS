"""M04 business acceptance on the exact native M03 server readback (DEV only)."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

from dev.m02.l06_tool_judgment import direct_judgment
from dev.m04.signed_advice_citations_fixture import refuses
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical
from jarvis.model import strict_json
from tests.test_m03_authorized_advice_readback import setup, context, need


def consume(root,mode):
    reader,db,cache,wire=context(root)
    unchanged=db.read_bytes()
    current=[True]
    with Store(db,cache) as view,Store(db,cache) as fence:
        with fence.tx():
            live=reader.read_result(view,wire)
            release=advice_for_current(reader,view,fence,signed_read=wire,current_readback=live,
                                       checkpoint_dir=root,may_release=lambda:current[0])
            need(release.status==BOUND and release.readback==live)
            pick=release.resolve
            row=next(x for x in release.advice["outils"] if x["outil"]=="git.source")
            positive=pick("E03",2)
            negative=pick("E04",1) if mode=="contradiction" else None
            need(positive=={"perimetre":"FIXTURE_SYNTHETIQUE_DEV","outil":"git.source",
                            "repere":{"source":"E03","ligne":2},"etape":"TEST","constat":"PASS"})
            if negative is not None:
                need(negative=={**positive,"repere":{"source":"E04","ligne":1},"constat":"FAIL"})
            else:
                need(refuses(pick,"E04",1))
            need(row["usage"]["etat"]=="NON_ETABLI" and row["actualite"]=="NON_VERIFIEE")
            def proof_open():
                return all(pick(r["source"],r["ligne"])["repere"]==r for r in row["test"]["sources"])
            decision=direct_judgment(release.advice,proof_open,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
            appropriate="RECONCILE_SOURCE_TEST" if negative else "VERIFY_REAL_PILOT_USE"
            need(decision["public_action"]==appropriate and not decision["new_execution_authority"] and
                 not decision["inferred_live_usage"] and decision["wire_calls"]==0 and
                 decision["synthetic_reviewed_evidence"]==row["test"]["sources"])
            current[0]=False
            need(refuses(pick,"E03",2))
            if negative:
                need(refuses(pick,"E04",1))
        current[0]=True
        with fence.tx():
            need(refuses(pick,"E03",2))  # even under a freshly authorized fence
            if negative:
                need(refuses(pick,"E04",1))
        need(len(view.status()["receipts"])==1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
    need(db.read_bytes()==unchanged)
    counts=live["result"]
    return dict(counts=[counts[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")],
                action=decision["public_action"],claimed_test_facts=[positive]+([negative] if negative else []),
                non_applicable_fact_hidden=negative is None,same_lease_and_receipt_no_new_effect=True,
                revoked_and_expired_fence_hide_citation=True)


def main():
    if len(sys.argv)==3:
        print(canonical(consume(Path(sys.argv[1]),sys.argv[2])))
        return 0
    with tempfile.TemporaryDirectory(prefix="m04-decisive-claim-fenced-") as directory:
        result={}
        for case in ("nominal","copy","contradiction"):
            path=Path(directory)/case
            path.mkdir(mode=0o700)
            setup(path,case)
            child=subprocess.run([sys.executable,"-B","-m","dev.m04.m03_decisive_citation_fixture",str(path),case],
                                 check=True,capture_output=True,timeout=22)
            result[case]=strict_json(child.stdout)
    need(result["nominal"]==result["copy"])
    need(all(x["counts"]==[7,19,3,3,3] for x in result.values()))
    print(canonical(dict(schema="JARVIS-M04-M03-DECISIVE-CITATION-DEV/1",scenarios=result,
                         process_recovered=True,artificial_git_only=True,signed_m03=True,
                         corpus_reopened=False,model_used=False,oracle_used=False,iphone_used=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
