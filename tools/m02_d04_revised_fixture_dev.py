"""Reproduce reassessment on a second real local Git revision, never Oracle."""
from dataclasses import replace
import json

from jarvis.core import Store, canonical, digest
from jarvis.document_service import read_fixture_receipt
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id
from tools.m02_d04_information import advise, observe_supplied
from tools.m02_d04_redecision import redecide


def exercise(repo, root, source, terms, existing_report, controls, addendum,
             prior_plan, order_for, require, *, original_sources, A, C, git):
    previous = redecide(existing_report,expected_current_sha256=digest(existing_report),
                        controls=controls,astra_source=source,addendum=addendum)
    require(previous["status"]=="NO_NEW_LITERAL_READ_NEEDED"
            and previous["newly_covered_terms"]==len(terms) and previous["options"]==[],
            "same basis should not repeat a known absence")
    updated = {**original_sources, C: original_sources[C] + b"\nalpha in the revised fixture\n"}
    (repo/C).write_bytes(updated[C])
    fixture = dict(name=C,source_sha=digest(updated[C]),capability="local",op="sha256",
                   expected=digest(updated[C]),priority=1,label="Revised source, fresh held comparison")
    (repo/"jarvis.json").write_text(json.dumps({"project":"alpha","tasks":[fixture]}),encoding="utf-8")
    git(repo,"add","-A")
    git(repo,"commit","-qm","Replace one synthetic source after a recorded absence")
    memory=GitMemory(repo.parent,"alpha","alpha")
    head=memory.head()
    tid=task_id("alpha",fixture)
    require(head!=previous["source_commit"] and tid!=previous["task_id"],"new subject not isolated")
    db=root/"revised.sqlite"
    cache=root/"revised-cache"
    cache.mkdir()
    with Store(db,cache,create=True) as store:
        sup=Supervisor(store,[memory])
        admitted=sup.admit_next()
        require(admitted["status"]=="ADMITTED" and admitted["task_id"]==tid,"revised fixture not admitted")
        order,_=order_for(tid,head,selected=A,queries=prior_plan,sources=updated)
        outcome=sup.cycle(fixture_mission=order)
        require(outcome["execution"]["status"]=="DONE_VERIFIED","revised basis did not complete")
        stamp=outcome["document_observation"]
        events=[row[0] for row in store.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq",(tid,))]
        with Store(db,cache) as reopened:
            readback=read_fixture_receipt(reopened,tid,expected_anchor=stamp["archive_sha256"])
        new=canonical(dict(source_commit=head,events=events,local_check=outcome["execution"],
                           service=stamp,readback=readback,brief=outcome["brief"])).encode("utf-8")
        new_pin=digest(new)
        fresh=dict(controls,basis=new_pin)
        baseline=store.status()
        changed=redecide(new,expected_current_sha256=new_pin,controls=fresh,astra_source=source,addendum=addendum)
        require(changed["context"]=="CHANGED_EXPORT_RECOMPUTED_WITHOUT_OLD_ADDENDUM"
                and changed["status"]=="D04_REDECISION_ADVICE_ONLY"
                and changed["verified_current_addendum_sha256"] is None
                and changed["newly_covered_terms"]==0 and len(changed["options"])==1
                and changed["options"][0]["narrowed_queries"]==terms
                and changed["options"][0]["source_sha256"]==digest(updated[C]),
                "new source was masked by a previously covered absence")
        stale=redecide(new,expected_current_sha256=new_pin,controls=controls,astra_source=source,addendum=addendum)
        require(stale["status"]=="UNKNOWN","old controls could be applied to new source")
        stopped=redecide(new,expected_current_sha256=new_pin,controls=dict(fresh,running=False),
                         astra_source=source,addendum=addendum)
        require(stopped["status"]=="STOP","STOP was not honored")
        plan=advise(new,expected_report_sha256=new_pin,controls=fresh,astra_source=source)
        require(plan["options"]==changed["options"],"revised subject disagrees with fresh planner")
        actual=observe_supplied(new,expected_report_sha256=new_pin,controls=fresh,astra_source=source,
                                expected_advice_sha256=plan["advice_sha256"],selected_offer="read-brief-once",
                                fixture_bytes=updated[C])
        require(actual["status"]=="D04_LOCAL_BUNDLE_OBSERVATION","exact fresh bytes not observed")
        verdicts={x["query"]:x["literal_verdict"] for x in actual["literal_results"]}
        require(verdicts.get("alpha")=="MET" and ("shared" not in terms or verdicts.get("shared")=="BELOW"),
                "the revised exact content did not overturn the old result")
        require(store.status()==baseline and changed["authority_granted"] is False
                and actual["authority_granted"] is False,"advice or replay modified Store")
        return {"old_report_sha256":previous["current_report_sha256"],
                "fresh_report_sha256":new_pin, "old_source_commit":previous["source_commit"],
                "fresh_source_commit":head, "old_basis_status":previous["status"],
                "fresh_basis_status":changed["status"],"fresh_context":changed["context"],
                "old_document_not_carried":changed["verified_current_addendum_sha256"] is None,
                "fresh_terms_offered":len(terms),"old_missed_terms_checked":len(actual["literal_results"]),
                "after_supplied_exact_fixture":list(verdicts.values()),
                "changed_and_unchanged_decisions":sorted(verdicts.values()),
                "old_controls_rejected":True,"stop_honored":True,"task_or_store_mutation":False,
                "real_mission_finished":False,"semantic_claim":"UNKNOWN"}
