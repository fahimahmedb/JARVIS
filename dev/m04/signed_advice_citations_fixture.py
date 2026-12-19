"""Use the existing M03 signed restart fixture to exercise a recovered renvoi."""
from __future__ import annotations

from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from dev.m04.bound_advice_checkpoint import recover_session
from dev.m04.signed_advice_restart_fixture import checkpoint_access,fork,initial,need
from jarvis.core import Store,Refusal,canonical,digest
from jarvis.model import strict_json
from tests import test_m03_authorized_documents as signed


VARIANTS=("nominal","copy","contradiction")


def refuses(call,*args,**kwargs):
    try:
        call(*args,**kwargs)
    except Refusal:
        return True
    return False


def inspect(root,mode):
    raw,access,_=checkpoint_access(root)
    view,resolve=recover_session(raw,**access)
    need(digest(canonical(view).encode()).encode()==(root/"expected-public-shape").read_bytes())
    literal=access["read_current_result"]()["result"]
    plan=resolve("E01",2)
    delivery=resolve("E02",2)
    test=resolve("E03",2)
    need(all(x["outil"]=="git.source" and x["perimetre"]=="FIXTURE_SYNTHETIQUE_DEV"
             for x in (plan,delivery,test)))
    need((plan["etape"],plan["constat"])==("PLAN","SPECIFIE"))
    need((delivery["etape"],delivery["constat"])==("DELIVERY","DECLARATION_DU_LOT"))
    need((test["etape"],test["constat"])==("TEST","PASS"))
    counter=None
    if mode=="contradiction":
        counter=resolve("E04",1)
        need((counter["outil"],counter["etape"],counter["constat"])==("git.source","TEST","FAIL"))
    else:
        need(refuses(resolve,"E04",1))
    need(refuses(resolve,"E03",99))
    row=next(x for x in view["outils"] if x["outil"]=="git.source")
    need(row["usage"]["etat"]=="NON_ETABLI" and row["actualite"]=="NON_VERIFIEE")
    result=dict(counts=literal,view=view,allowed_facts=[plan,delivery,test]+([counter] if counter else []),
                uncited_refused=True,adverse_ref_visible=counter is not None,verified_exact_pre_exit_view=True)
    public=canonical(result)
    need(not any(secret in public for secret in ("observed_at","archive_fixture","journal_fixture",
             "reprise_autre","task_id","lease_id","receipt_sha256","repository","audit","JARVIS_FIXTURE_EVIDENCE",
             "evidence/lot","ETAT.md",access["trusted_receipt_sha256"],access["trusted_companion_sha256"])))
    print(public)


def child_reader(root,mode):
    return subprocess.run([sys.executable,"-B","-m","dev.m04.signed_advice_citations_fixture",str(root),mode],
                          capture_output=True,timeout=22,check=False)


def exercise(base):
    results={}
    sessions={}
    for mode in VARIANTS:
        root=base/mode
        root.mkdir(mode=0o700)
        db,cache,state=initial(root,mode=mode)
        need(fork("after",root).returncode==-signal.SIGKILL)
        shutil.rmtree(state["checkout"])  # only this disposable synthetic Git fixture
        with Store(db,cache) as store:
            status=store.status()
            need(len(status["receipts"])==1)
            need(store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
        second=child_reader(root,mode)
        need(second.returncode==0)
        summary=strict_json(second.stdout)
        raw,access,_=checkpoint_access(root)
        verified,resolver=recover_session(raw,**access)
        need(verified==summary["view"])
        with Store(db,cache) as store:
            need(store.status()==status)
        sessions[mode]=root,db,cache,raw,access,resolver
        results[mode]=summary
    n,c,k=(results[key] for key in VARIANTS)
    need(n["counts"]==c["counts"]==k["counts"])
    need(n["view"]==c["view"] and n["allowed_facts"]==c["allowed_facts"])
    need(n["view"]["decision"]=="USAGE_REEL_NON_ETABLI" and
         k["view"]["decision"]=="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES")
    normal_rows=n["view"]["outils"]
    conflict_rows=k["view"]["outils"]
    need([a["outil"] for a,b in zip(normal_rows,conflict_rows,strict=True) if a!=b]==["git.source"])
    # A previous checkpoint is not the ground for the currently authorized
    # view, even when both genuine readbacks report the same counters.
    need(refuses(recover_session,sessions["nominal"][3],**sessions["contradiction"][4]))
    need(refuses(recover_session,sessions["contradiction"][3],**sessions["nominal"][4]))
    for mode,(root,db,cache,raw,access,resolver) in sessions.items():
        with Store(db,cache) as store:
            store.stop(project=signed.PROJECT)
        need(refuses(resolver,"E03",2) and refuses(recover_session,raw,**access))
        stopped=child_reader(root,mode)
        need(stopped.returncode==2 and not stopped.stdout)
    return dict(schema="JARVIS-M04-SIGNED-CITATION-RESTART-DEV/1",scenarios=results,
                exactly_one_lease_and_receipt_per_case=True,same_counts_all_cases=True,
                exact_duplicate_keeps_full_view_and_facts=True,distinct_conflict_changes_git_source_only=True,
                previous_companion_refused_both_directions=True,stop_masks_retained_citation_and_reopened_view=True,
                sources_removed_before_fresh_reader=True,m03_signed_readback=True,
                original_files_used=False,oracle_used=False,model_used=False,app_or_channel_used=False)


def main():
    if len(sys.argv)==3:
        root,mode=Path(sys.argv[1]),sys.argv[2]
        try:
            need(mode in VARIANTS)
            inspect(root,mode)
        except (Refusal,OSError,ValueError,TypeError):
            return 2
        return 0
    need(len(sys.argv)==1)
    with tempfile.TemporaryDirectory(prefix="m04-signed-advice-citations-") as root:
        result=exercise(Path(root))
    print(canonical(result))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
