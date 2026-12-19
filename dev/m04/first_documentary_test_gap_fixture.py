"""M04 business acceptance: do not skip a failed or undocumented recipe."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

from dev.m02.l06_tool_judgment import direct_judgment
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical
from jarvis.model import strict_json
from tests.test_m03_authorized_advice_readback import setup, context, need


CASES={
    "nominal":("POSITIF_CONSIGNE","Vérifier l’usage","PASS","VERIFIED_RULE_NO_MODEL"),
    "one_archived_failure":("ECHEC_CONSIGNE","Expliquer l’échec de test consigné","FAIL","RULE_NOT_DETERMINATE"),
    "one_archived_test_missing":("NON_ETABLI","Retrouver une preuve de test",None,"RULE_NOT_DETERMINATE"),
}


def consume(root,mode):
    status,prefix,value,route=CASES[mode]
    reader,db,cache,wire=context(root)
    before=db.read_bytes()
    with Store(db,cache) as view,Store(db,cache) as fence:
        with fence.tx():
            literal=reader.read_result(view,wire)
            result=advice_for_current(reader,view,fence,signed_read=wire,current_readback=literal,
                                      checkpoint_dir=root,may_release=lambda:True)
            need(result.status==BOUND)
            public=result.advice
            row=next(x for x in public["outils"] if x["outil"]=="git.source")
            need(row["usage"]["etat"]=="NON_ETABLI" and row["actualite"]=="NON_VERIFIEE")
            need(row["test"]["etat"]==status and public["prochaine_action"].startswith(prefix))
            refs=row["test"]["sources"]
            cited=None
            if value is not None:
                loc,=refs
                cited=result.resolve(loc["source"],loc["ligne"])
                need(cited["outil"]=="git.source" and cited["etape"]=="TEST" and cited["constat"]==value)
            else:
                need(refs==[] and result.resolve("E03",2)["outil"]!="git.source")
                # The honest justification is the requirement, not a fictional run.
                loc=row["exigence"]["source"]
                cited=result.resolve(loc["source"],loc["ligne"])
                need(cited["outil"]=="git.source" and cited["etape"]=="PLAN" and cited["constat"]=="SPECIFIE")
            def available():
                return result.resolve(loc["source"],loc["ligne"])["outil"]=="git.source"
            optional_rule=direct_judgment(public,available,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
            need(optional_rule["decision_route"]==route and not optional_rule["new_execution_authority"] and
                 optional_rule["wire_calls"]==0)
            if route=="RULE_NOT_DETERMINATE":
                need(optional_rule["public_action"] is None)
            counts=literal["result"]
            report=dict(counters=[counts[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")],
                        next_action=public["prochaine_action"],test_status=status,cited_fact=cited,
                        use_status=row["usage"]["etat"],current_status=row["actualite"],
                        direct_rule_route=route,advice_projection=public)
        need(len(view.status()["receipts"])==1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
    need(db.read_bytes()==before)
    return report


def main():
    if len(sys.argv)==3:
        print(canonical(consume(Path(sys.argv[1]),sys.argv[2])))
        return 0
    with tempfile.TemporaryDirectory(prefix="m04-first-documentary-test-gap-") as directory:
        result={}
        for case in CASES:
            path=Path(directory)/case
            path.mkdir(mode=0o700)
            setup(path,case)
            child=subprocess.run([sys.executable,"-B","-m","dev.m04.first_documentary_test_gap_fixture",str(path),case],
                                 check=True,capture_output=True,timeout=22)
            result[case]=strict_json(child.stdout)
    need(all(x["counters"]==[7,19,3,3,3] for x in result.values()))
    print(canonical(dict(schema="JARVIS-M04-FIRST-TEST-GAP-DEV/1",scenarios=result,
                         process_recovered=True,m03_signed_readback=True,new_effects=False,
                         original_files_used=False,model_used=False,oracle_used=False,iphone_used=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
