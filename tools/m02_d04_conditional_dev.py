"""Replay the exact M02 conditional policy on synthetic Git/SQLite, no Qwen."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile

from jarvis.core import Store, canonical, digest
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid, verify_description
from jarvis.document_observation_budget import plan_fixture_observations
from jarvis.document_service import FixtureMission, fixture_order_queue_sha, read_fixture_receipt, read_negative_observation
from jarvis.m03_advisory_preclaim import DECL
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id
from tools.m02_d04_redecision import CoveredAbsence, certify_current, redecide
from tools.m03_document_cycle_dev import SOURCES, A, B as NESTED_B, C, git

B = "conditional-alt.txt"


def order_for(tid, head, *, selected, queries, reserved=False, sources):
    rows = [dict(path=p, blob_oid=oid(sources[p]), sha256=digest(sources[p]), queries=q)
            for p,q in queries.items()]
    request=encoded(dict(task="D04-v1",objective="Synthetic observations only",manifest=rows))
    auth=Authorization(request,encoded(dict(project="alpha",task_id=tid,request_origin="fixture-only",
        objective_version=1,commit=head,citation_policy=POLICY,sources=rows,
        manifest_blob=oid(encoded(rows)),request_digest=digest(request))))
    def resolver(project_id, task):
        return auth if project_id=="alpha" and task==tid else None
    return FixtureMission("alpha",tid,selected,1,digest(auth.request),digest(auth.envelope),resolver,
                          minimum_contents=2 if not reserved else None,compare_all=not reserved,
                          require_queued=reserved),auth


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def run(root, strategy, information, *, complete_branch=False):
    sources = {path:raw for path,raw in SOURCES.items() if path!=NESTED_B}
    sources[B] = b"alpha proof alternate\n"+b"z"*16975
    repo=root/"repos"/"alpha"
    repo.mkdir(parents=True)
    git(repo,"init","-q","-b","main")
    for path,raw in sources.items():
        dest=repo/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(raw)
    def spec(path, op, expected, priority):
        return dict(name=path,source_sha=digest(sources[path]),capability="local",op=op,
                    expected=expected,priority=priority,label="One branch of a synthetic conditional")
    # Each reserved observation can prove it includes its own root source.
    tasks=[spec(C,"sha256",digest(sources[C]),3),spec(C,"line_count",len(sources[C].splitlines()),2),
           spec(B,"sha256",digest(sources[B]),1)]
    (repo/"jarvis.json").write_text(json.dumps({"project":"alpha","tasks":tasks}),encoding="utf-8")
    git(repo,"add","-A")
    git(repo,"commit","-qm","Three genuinely distinct local synthetic documents")
    memory=GitMemory(repo.parent,"alpha","alpha")
    head=memory.head()
    basetid,ctid,btid=[task_id("alpha",t) for t in tasks]
    basis_order,_=order_for(basetid,head,selected=A,sources=sources,
                            queries={A:["alpha","proof"],B:["proof"],C:["proof"]})
    olddb=root/"basis.sqlite"
    basis_cache=root/"basis-cache"
    basis_cache.mkdir()
    with Store(olddb,basis_cache,create=True) as store:
        sup=Supervisor(store,[memory])
        admitted=sup.admit_next()
        require(admitted["status"]=="ADMITTED" and admitted["task_id"]==basetid, "wrong initial task: "+json.dumps(admitted,sort_keys=True))
        result=sup.cycle(fixture_mission=basis_order)
        require(result["execution"]["status"]=="DONE_VERIFIED","historical fixture failed")
        value=result["document_observation"]
        events=[r[0] for r in store.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq",(basetid,))]
        with Store(olddb,basis_cache) as opened:
            readback=read_fixture_receipt(opened,basetid,expected_anchor=value["archive_sha256"])
    basis=canonical(dict(source_commit=head,events=events,local_check=result["execution"],
                         service=value,readback=readback,brief=result["brief"])).encode("utf-8")
    basis_sha=digest(basis)

    def candidate(tid,p):
        order,auth=order_for(tid,head,selected=p,queries={p:["alpha"]},reserved=True,sources=sources)
        if p==B:
            order=replace(order,minimum_contents=1,compare_all=True)
        _,grant,specs=verify_description(auth,project="alpha",task_id=tid)
        plan=plan_fixture_observations(memory,auth=auth,order=order,grant=grant,specs=specs)
        return replace(order,observation_allowance=plan),auth,plan.planned
    co,ca,cp=candidate(ctid,C)
    bo,_,bp=candidate(btid,B)
    require(0<cp<bp,"not actually testing two different measured reading costs")
    control=dict(scope="synthetic_d04",basis=basis_sha,running=True,
                 work_budget=cp+bp+1,verification_reserve=1,
                 offers=[dict(id="cheap-c",path=C,literals=["alpha"],work=cp),
                         dict(id="next-b",path=B,literals=["alpha"],work=bp)])
    def evaluate(c, add=None):
        fresh=redecide(basis,expected_current_sha256=basis_sha,controls=c,astra_source=strategy,addendum=add)
        return certify_current(basis,expected_current_sha256=basis_sha,controls=c,astra_source=strategy,
                               addendum=add,expected_redecision_sha256=fresh.get("redecision_sha256"),
                               query="alpha",astra_information=information)
    before=evaluate(control)
    require(before["status"]=="D04_ADAPTIVE_CERTIFICATE_ONLY" and before["least_first_offers"]==["cheap-c"]
            and before["worst_case_work_units"]==cp+bp,"optimal short branch wasn't certified")
    low=evaluate(dict(control,work_budget=bp+1))
    require(low["status"]=="D04_NO_GUARANTEE_IN_TWO_READS",
            "reserved work or an unresolved world was silently ignored")
    firsts={x["equivalent_offers"][0]["offer_id"]:x for x in before["choices"]["possible_reads"]}
    branches=firsts["cheap-c"]["outcomes"]
    require(branches["MATCH"]["possible_verdicts"]==["MET"] and branches["MATCH"]["possible_reads"]==[]
            and branches["ABSENT"]["possible_reads"][0]["equivalent_offers"][0]["offer_id"]=="next-b",
            "unexpected policy after cheapest observation")

    db=root/"reserved.sqlite"
    cache=root/"reserved-cache"
    cache.mkdir()
    with Store(db,cache,create=True) as store:
        sup=Supervisor(store,[memory])
        reserved=sup.admit_next(_allowed_projects=("alpha",),_available=("local",),
                                _fixture_eligible=frozenset({ctid}),
                                _fixture_reservations={ctid:fixture_order_queue_sha(co)})
        require(reserved["status"]=="ADMITTED" and reserved["task_id"]==ctid,"wrong synthetic admission")
        origin_sha=digest(canonical(store.provenance(ctid)).encode("utf-8"))
        queue_sha=fixture_order_queue_sha(co)
        manifest=canonical(dict(schema=DECL,project="alpha",task_id=ctid,source_commit=head,
            objective_version=1,request_digest=co.request_digest,queue_order_sha256=queue_sha,
            origin_sha256=origin_sha,work_budget=control["work_budget"],verification_reserve=1,
            basis_task_id=basetid,basis_report_sha256=basis_sha)).encode("utf-8")
        outcome=sup.cycle(fixture_mission=co)
        require(outcome["execution"]["status"]=="BLOCK" and not store.status()["receipts"],
                "the local negative was promoted")
        rows=store.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                              (ctid,"D04_FIXTURE_ATTEMPT")).fetchall()
        require(len(rows)==1,"one observed attempt expected")
        actual=json.loads(rows[0][0])
        witness_pin=outcome["document_observation"]["report_sha256"]
        with Store(db,cache) as reopened:
            witness=read_negative_observation(reopened,ctid,expected_report_sha256=witness_pin)
        expect=dict(task_id=ctid,project="alpha",source_commit=head,attempt_id=actual["attempt_id"],
                    generation=actual["generation"],request_digest=co.request_digest,
                    objective_version=1,envelope_sha256=co.envelope_sha256,origin_sha256=origin_sha,
                    queue_contract_sha256=queue_sha)
        a=CoveredAbsence(manifest,digest(manifest),canonical(witness).encode("utf-8"),witness_pin,expect,ca.request)
        previous=store.status()
        after=evaluate(dict(control,work_budget=bp+1),a)
        require(after["status"]=="D04_ADAPTIVE_CERTIFICATE_ONLY" and after["least_first_offers"]==["next-b"]
                and after["worst_case_work_units"]==bp and after["verified_current_addendum_sha256"]==witness_pin,
                "after verified negative it should use only the genuinely unresolved observation")
        require(store.status()==previous and all(r["id"]!=btid for r in previous["tasks"]),
                "conditional recommendation changed the real fixture Store")
        completed = None
        if complete_branch:
            # One independently prepared B-only controller order holds all
            # authority. The advisory merely agrees with its content and cost.
            first_only,=after["choices"]["possible_reads"]
            require(first_only["equivalent_offers"]==[dict(offer_id="next-b",path=B)]
                    and first_only["source_sha256"]==digest(sources[B])
                    and first_only["work_units"]==bo.observation_allowance.planned
                    and after["execution_authorized"] is False,
                    "the result does not match the already independent second fixture order")
            admitted=sup.admit_next(_allowed_projects=("alpha",),_available=("local",),
                                    _fixture_eligible=frozenset({btid}),
                                    _fixture_reservations={btid:fixture_order_queue_sha(bo)})
            require(admitted["status"]=="ADMITTED" and admitted["task_id"]==btid,
                    "the independent second fixture was not admitted")
            executed=sup.cycle(fixture_mission=bo)
            require(executed["execution"]["status"]=="DONE_VERIFIED"
                    and executed["execution"]["task_id"]==btid and executed["brief"]["task_finish"]=="NOT_EXECUTED",
                    "the second synthetic observation was not independently verified")
            expected=executed["document_observation"]["archive_sha256"]
            with Store(db,cache) as reopened:
                reread=read_fixture_receipt(reopened,btid,expected_anchor=expected)
            require(reread["status"]=="DEV_ARCHIVE_MATCH_ONLY" and reread["archive_sha256"]==expected,
                    "readback failed")
            row,=executed["brief"]["findings"]
            require(row["query"]=="alpha" and row["matching_paths"]==[B]
                    and len(row["references"])==1 and row["references"][0]["source_sha256"]==digest(sources[B]),
                    "positive observation disagrees with that exact admitted source")
            state=store.status()
            byid={r["id"]:r for r in state["tasks"]}
            require(byid[ctid]["status"]=="BLOCK" and byid[ctid]["attempts"]==1
                    and byid[btid]["status"]=="DONE_VERIFIED" and byid[btid]["attempts"]==1,
                    "expected one attempt on each exact request, no repeat")
            require(len(state["receipts"])==1 and executed["document_observation"]["observations"]==bp,
                    "unexpected receipt/work budget")
            lower, upper = after["bounds_before"]
            minimum = executed["brief"]["minimum_distinct_contents"]
            require(lower+1==upper==2 and minimum==1,"unexpected current bounds or second local scope")
            completed=dict(final_literal_verdict="MET_ON_SYNTHETIC_CONTENTS",
                           final_bounds=[lower+1,upper],second_observed_work=bp,total_work=cp+bp,
                           both_attempts=1,second_archive_reopened=True,reserve_not_spent=1,
                           same_old_task_remained_blocked=True,historical_report_unchanged=True,
                           archive_sha256=expected,real_mission_finished=False)
    return dict(scope="three synthetic documents on true local Git/SQLite only",
                initial_bounds=before["bounds_before"],worst_case_before=before["worst_case_work_units"],
                cheap_first=before["least_first_work_units"],match_skips_second=True,
                raw_remaining_budget_without_negative=low["status"],
                known_negative_narrows_bounds=after["bounds_before"],one_remaining_work_cost=bp,
                proof_reopened=True,second_is_only_advice=not complete_branch,verification_reserve=1,
                observed_negative_task="BLOCK",successful_receipts_before_followup=0,no_authority=True,
                basis_sha256=basis_sha,negative_sha256=witness_pin,completed_controlled_branch=completed)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy",type=Path)
    parser.add_argument("information",type=Path)
    parser.add_argument("--execute-local-follow-up",action="store_true")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-private-conditional-") as work:
        result=run(Path(work),args.strategy.read_bytes(),args.information.read_bytes(),
                   complete_branch=args.execute_local_follow_up)
        print(json.dumps(result,sort_keys=True))
