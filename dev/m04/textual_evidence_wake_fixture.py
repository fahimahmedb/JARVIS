"""M04: actual DEV wake/readback on marker-free specification, delivery, and CI documents."""
from __future__ import annotations

from contextlib import nullcontext
from functools import partial
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from dev.m02.l06_tool_judgment import direct_judgment
from dev.m04.bound_tool_advice import CHALLENGE,DELIVERY,LOG,SFD,PREFIX
from dev.m04.cross_tool_advice_fixture import ROOT,need
from dev.m04.l06_representative_fixture import TERMS
from dev.m04.l06_tool_advice import TOOLS as REQUIREMENTS
from dev.m04.run_dossier import material,PATHS,SIZES,_prepare
from dev.m04.signed_advice_restart_fixture import initial
from dev.m04.textual_evidence_cards import HEADINGS,TABLE,PROFILE
from jarvis import authorized_advice_wake as module
from jarvis.authorized_advice_readback import BOUND,COUNT_ONLY,advice_for_current
from jarvis.core import Store, canonical,digest
from jarvis.model import strict_json
from tests.test_m03_authorized_advice_wake import child_wake


CASES=("nominal","archived_copy","separate_failure","quoted_not_tested","legacy_no_profile")
ARCHIVE_IDENTITY_CASES=("full_archive_relabelled","same_archive_disagrees")
COUNT_KEYS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")


def build(root, *, mode):
    need(mode in (*CASES,*ARCHIVE_IDENTITY_CASES))
    raw=material()
    def line(tool,result):
        return "tests/test_l06_doc.py::test_"+tool.replace(".","_")+" "+result
    plan=[HEADINGS["PLAN"],*TABLE,*[f"| `{k}` | {v[0]} |" for k,v in REQUIREMENTS.items()]]
    delivery=[HEADINGS["DELIVERY"],*[f"- `{k}` : déclaré livré dans le lot." for k in REQUIREMENTS]]
    log=[HEADINGS["TEST"],"Run: journal_20261217"]
    log += [line(tool,"PASSED") for tool in REQUIREMENTS
            if not (mode=="quoted_not_tested" and tool=="git.source")]
    if mode=="quoted_not_tested":
        log+=["","Exemple de sortie (jamais exécuté) :",line("git.source","PASSED")]
    context=["# Contexte de recette"]
    if mode in ("archived_copy","separate_failure"):
        run="journal_20261217" if mode=="archived_copy" else "nouvelle_verification"
        context=[HEADINGS["TEST"],"Run: "+run,line("git.source","PASSED" if mode=="archived_copy" else "FAILED")]
    elif mode=="full_archive_relabelled":
        context=[HEADINGS["TEST"],"Run: label_change_seulement",
                 *[line(tool,"PASSED") for tool in reversed(tuple(REQUIREMENTS))]]
    elif mode=="same_archive_disagrees":
        context=[HEADINGS["TEST"],"Run: journal_20261217",line("git.source","FAILED")]
    context+=["","L06 : note documentaire sans preuve d’usage."]
    for path,rows in ((SFD,plan),(DELIVERY,delivery),(LOG,log),(CHALLENGE,context)):
        text=("\n".join(rows)+"\n\n").encode()
        n=SIZES[PATHS.index(path)]
        need(len(text)<=n)
        raw[path]=text+b" "*(n-len(text))
    need(all(PREFIX not in v for v in raw.values()) and sum(map(len,raw.values()))==696062)
    repo,commit,rows=_prepare(root,raw)
    request=dict(owner="fixture-owner",recipient="fixture-recipient",repository="fixture/l06-advice",commit=commit,
                 task_id=digest(canonical([mode,commit]).encode()),
                 files=[dict(path=x["path"],blob_oid=x["blob_oid"],sha256=x["sha256"],terms=list(terms))
                        for x,terms in zip(rows,TERMS,strict=True)])
    return repo,request,tuple(map(len,raw.values()))


def produce(root,mode):
    # Test-only selection of one predeclared producer profile. The native
    # daemon, Store, scope, checkout and receipt are unchanged.
    gate=(nullcontext() if mode=="legacy_no_profile" else patch.object(
          module,"prepare_with_summary",partial(module.prepare_with_summary,evidence_profile=PROFILE)))
    with gate:
        child_wake(root)


def case(base,mode,example):
    root=base/mode
    root.mkdir(mode=0o700)
    # Keep admission and same request binding from the existing fixture helper.
    with patch("dev.m04.signed_advice_restart_fixture.make",build):
        db,stock,state=initial(root,mode=mode)
    wire=(root/"read-wire").read_bytes()
    (root/"read-wire").unlink()
    wake=subprocess.run([sys.executable,"-B","-m","dev.m04.textual_evidence_wake_fixture",
                         "produce",str(root),mode],stdin=subprocess.DEVNULL,
                        capture_output=True,timeout=22,check=True)
    result=strict_json(wake.stdout)
    need(result["wakes"]==1 and result["verified_source_reads"]==7 and result["read_wire_absent"])
    expected=module.FACTS if mode=="legacy_no_profile" else module.READY
    need(result["companion"]==[expected])
    path=Path(state["checkout"]).resolve(strict=True)
    need(path.is_relative_to(root) and path!=root)
    shutil.rmtree(path)
    ex=example(root,(db,stock,state),mode,signed_wire=wire)
    start=ex.snapshot()
    frame=ex.serve(decision_rule=direct_judgment)
    m02_check="confirmé par la règle M02 sans modèle".encode() in frame
    need(m02_check==(mode in ("nominal","archived_copy","separate_failure")))
    need(start==ex.snapshot())
    with Store(db,stock) as view,Store(db,stock) as fence:
        need(len(view.status()["receipts"])==1)
        need(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
        with fence.tx():
            native=ex.controller.read_result(view,wire)
            reply=advice_for_current(ex.controller,view,fence,signed_read=wire,current_readback=native,
                           checkpoint_dir=root,may_release=lambda:True)
            markers=list(map(int,re.findall(rb"<dd>(\d+)</dd>",frame)))
            need(markers==[native["result"][x] for x in COUNT_KEYS])
            if expected==module.FACTS:
                need(reply.status==COUNT_ONLY and reply.advice is None and reply.resolve is None)
                need("avis indisponible".encode() in frame)
                return dict(verified_counters=markers,status=COUNT_ONLY,advice=None,citations=[],
                            confirmed_by_m02_rule=False)
            need(reply.status==BOUND)
            row=next(x for x in reply.advice["outils"] if x["outil"]=="git.source")
            refs=row["test"]["sources"] or [row["exigence"]["source"]]
            facts=[reply.resolve(cite["source"],cite["ligne"]) for cite in refs]
            need(all(v["outil"]=="git.source" for v in facts))
            if mode=="quoted_not_tested":
                need(row["test"]["etat"]=="NON_ETABLI" and "Retrouver une preuve de test de git.source".encode() in frame)
                need([v["constat"] for v in facts]==["SPECIFIE"])
            elif mode=="separate_failure":
                need(row["test"]["etat"]=="RESULTATS_CONTRADICTOIRES" and b"project.status" not in frame)
                need("Ne pas conclure sur git.source".encode() in frame and {v["constat"] for v in facts}=={"PASS","FAIL"})
            else:
                need(row["test"]["etat"]=="POSITIF_CONSIGNE" and row["test"]["preuves_distinctes"]==1)
                need("Vérifier l’usage de git.source".encode() in frame and [v["constat"] for v in facts]==["PASS"])
            need(all(r["usage"]["etat"]=="NON_ETABLI" and r["actualite"]=="NON_VERIFIEE" for r in reply.advice["outils"]))
            need(all(x not in frame for x in (wire,native["receipt_sha256"].encode(),native["task_id"].encode())))
    return dict(verified_counters=markers,status=reply.status,advice=reply.advice,citations=facts,
                confirmed_by_m02_rule=m02_check)


def main():
    if len(sys.argv)==4 and sys.argv[1]=="produce":
        produce(Path(sys.argv[2]),sys.argv[3])
        return 0
    need(len(sys.argv)==1)
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-office-docs-wake-") as directory:
        root=Path(directory)
        reports={mode:case(root,mode,example) for mode in CASES}
    n=reports["nominal"]
    need(all(v["verified_counters"]==n["verified_counters"] for v in reports.values()))
    need(n==reports["archived_copy"])
    print(canonical(dict(schema="JARVIS-M04-TEXTUAL-SOURCES-DEV/1",scenarios=reports,
                         one_native_attempt_per_case=True,seven_reads_in_verification=True,
                         explicit_producer_profile=PROFILE,no_structured_fixture_markers=True,
                         original_files_read=False,source_removed_before_readback=True,model_used=False,
                         oracle_used=False,iphone_used=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
