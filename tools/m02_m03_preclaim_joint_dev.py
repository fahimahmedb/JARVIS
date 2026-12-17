"""Cross-role DEV harness: a real local Store queues two synthetic tasks from one commit."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile

from jarvis.core import Store, canonical, digest
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid, verify_description
from jarvis.document_observation_budget import plan_fixture_observations
from jarvis.document_service import FixtureMission, fixture_order_queue_sha, read_fixture_receipt
from jarvis.m03_advisory_preclaim import DECL, for_m02, project, same_controller_context
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, task_id
from tools.m02_d04_preclaim_consumer import advise_preclaim, still_same_preclaim
from tools.m03_document_cycle_dev import SOURCES, A, B, C, git


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def order_for(tid, head, *, selected, queries, reserved=False, sources=SOURCES):
    rows = [dict(path=p, blob_oid=oid(sources[p]), sha256=digest(sources[p]), queries=q)
            for p, q in queries.items()]
    request = encoded(dict(task="D04-v1", objective="Synthetic observations only", manifest=rows))
    auth = Authorization(request, encoded(dict(project="alpha", task_id=tid, request_origin="fixture-only",
        objective_version=1, commit=head, citation_policy=POLICY, sources=rows,
        manifest_blob=oid(encoded(rows)), request_digest=digest(request))))
    def resolver(project_id, task):
        return auth if project_id == "alpha" and task == tid else None
    return (FixtureMission("alpha", tid, selected, 1, digest(auth.request), digest(auth.envelope), resolver,
                           minimum_contents=2 if not reserved else None, compare_all=not reserved,
                           require_queued=reserved), auth)


def exercise(root, astra_source, *, consume=False, pure_negative=False, grouped=False):
    repo = root/"repos"/"alpha"
    repo.mkdir(parents=True)
    cache = root/"cache"
    cache.mkdir()
    git(repo, "init", "-q", "-b", "main")
    for path, data in SOURCES.items():
        local = repo/path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
    blocks = dict(name=C, source_sha=digest(SOURCES[C]), capability="local")
    first = dict(**blocks, op="sha256", expected=digest(SOURCES[C]), priority=2, label="Prior reviewed comparison")
    second = dict(**blocks, op="line_count", expected=len(SOURCES[C].splitlines()), priority=1, label="Pending follow-up")
    (repo/"jarvis.json").write_text(json.dumps({"project":"alpha","tasks":[first,second]}), encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "One synthetic project, two distinct D04 tasks")
    memory = GitMemory(repo.parent, "alpha", "alpha")
    head = memory.head()
    old_tid, next_tid = task_id("alpha",first), task_id("alpha",second)
    require(old_tid != next_tid, "distinct tasks required")
    database = root/"state.sqlite"
    with Store(database, cache, create=True) as store:
        sup = Supervisor(store, [memory])
        admitted = sup.admit_next()
        require(admitted["status"] == "ADMITTED" and admitted["task_id"] == old_tid, "prior not admitted")
        original_plan=({A:["proof","alpha","shared","gamma"],B:["proof","alpha","shared"],C:["proof","gamma"]}
                       if grouped else
                       {A:["proof","alpha","gamma","delta"],B:["proof","alpha"],C:["proof","gamma","delta"]})
        prior, _ = order_for(old_tid, head, selected=A, queries=original_plan)
        outcome = sup.cycle(fixture_mission=prior)
        require(outcome["execution"]["status"] == "DONE_VERIFIED", "prior D04 not completed: " + json.dumps(outcome["execution"],sort_keys=True))
        proof = outcome["document_observation"]
        events = [row[0] for row in store.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq", (old_tid,))]
        with Store(database, cache) as reviewed:
            readback = read_fixture_receipt(reviewed, old_tid, expected_anchor=proof["archive_sha256"])
        report = canonical(dict(source_commit=head, events=events, local_check=outcome["execution"],
                                service=proof, readback=readback, brief=outcome["brief"])).encode("utf-8")
    # The current preclaim uses a fresh dedicated catalogue. Never reclassify
    # a previously admitted ordinary task or inherit the historical Store.
    database = root/"dedicated.sqlite"
    cache = root/"followup-cache"
    cache.mkdir()
    with Store(database, cache, create=True) as store:
        sup = Supervisor(store, [memory])
        terms=["alpha","shared"] if grouped else ["alpha"] if pure_negative else ["alpha","proof"]
        next_order, next_auth = order_for(next_tid, head, selected=C, queries={C:terms}, reserved=True)
        _, grant, specs = verify_description(next_auth, project="alpha", task_id=next_tid)
        allowance = plan_fixture_observations(memory, auth=next_auth, order=next_order, grant=grant, specs=specs)
        next_order = replace(next_order, observation_allowance=allowance)
        reserved = sup.admit_next(_allowed_projects=("alpha",), _available=("local",),
                                  _fixture_eligible=frozenset({next_tid}),
                                  _fixture_reservations={next_tid:fixture_order_queue_sha(next_order)})
        require(reserved["status"]=="ADMITTED" and reserved["task_id"]==next_tid, "follow-up not reserved: " + json.dumps(reserved,sort_keys=True))
        origin_sha = digest(canonical(store.provenance(next_tid)).encode("utf-8"))
        budget, reserve = allowance.planned + 1, 1
        manifest = canonical(dict(schema=DECL, project="alpha", task_id=next_tid, source_commit=head,
            objective_version=1, request_digest=next_order.request_digest,
            queue_order_sha256=fixture_order_queue_sha(next_order), origin_sha256=origin_sha,
            work_budget=budget, verification_reserve=reserve, basis_task_id=old_tid,
            basis_report_sha256=digest(report))).encode("utf-8")
        pin = digest(manifest)
        controls = dict(scope="synthetic_d04", basis=digest(report), running=True,
                        work_budget=budget, verification_reserve=reserve,
                        offers=[dict(id="read-brief-once",path=C,literals=terms,work=allowance.planned),
                                dict(id="repeat-copy",path=B,literals=["gamma"] if grouped else ["gamma","delta"],work=1)])
        prior_view = project(store, next_order, manifest, expected_manifest_sha256=pin)
        snapshot = for_m02(prior_view)
        before_state = store.status()
        choice = advise_preclaim(report, snapshot=snapshot, expected_manifest_sha256=pin,
                                 controls=controls, astra_source=astra_source)
        require(choice["status"]=="D04_PRECLAIM_OBSERVATION_ADVICE", choice.get("reason",choice["status"]))
        require([option["offer_id"] for option in choice["options"]] == ["read-brief-once"], "wrong next observation")
        require(choice["authority_granted"] is choice["execution_authorized"] is False
                and choice["task_finish"]=="NOT_EXECUTED", "advice looks like authority")
        require(same_controller_context(prior_view,project(store,next_order,manifest,expected_manifest_sha256=pin)),
                "failed unchanged snapshot")
        require(store.status()==before_state, "advice modified the Store")
        with Store(database,cache) as other_session:
            other_session.stop()
            paused = project(store,next_order,manifest,expected_manifest_sha256=pin)
            require(advise_preclaim(report,snapshot=for_m02(paused),expected_manifest_sha256=pin,
                                    controls=controls,astra_source=astra_source)["status"]=="STOP",
                    "STOP failed")
            other_session.stop(value=False)
        after = project(store,next_order,manifest,expected_manifest_sha256=pin)
        require(for_m02(after)==snapshot and not same_controller_context(prior_view,after),
                "transient STOP replay not rejected")
        fresh_only = still_same_preclaim(choice,report=report,fresh_snapshot=for_m02(after),
                                         expected_manifest_sha256=pin,controls=controls,astra_source=astra_source)
        require(fresh_only, "test didn't isolate the outer STOP/resume fence")
        require(after["attempts"]==0 and after["phase"]=="PENDING_PRECLAIM", "follow-up unexpectedly ran")
        with Store(database,cache) as reopened:
            require(not same_controller_context(after,project(reopened,next_order,manifest,expected_manifest_sha256=pin)),
                    "reopen should require fresh advice")
        report_out = {"source_commit":head,"prior_task_id":old_tid,"followup_task_id":next_tid,
                "prior_received":"DONE_VERIFIED","followup_phase":after["phase"],"followup_attempts":after["attempts"],
                "choice":[x["offer_id"] for x in choice["options"]],"planned_work":allowance.planned,
                "reserved_for_verification":reserve,"stale_stop_resume_rejected":True,
                "same_15_fields_after_resume":True,"effect":"NONE","synthetic_fixture":True}
        if not consume and not pure_negative:
            return report_out
        # The operator explicitly elects the fixture action. Never claim from
        # the adviser. The fresh, already reserved controller order chose the
        # *only* permitted document; compare rather than infer one.
        # The grouped request includes an already-known positive literal 'proof'
        # on that same file as a citation control. It does not answer 'alpha'.
        trusted = project(store,next_order,manifest,expected_manifest_sha256=pin)
        fresh = advise_preclaim(report,snapshot=for_m02(trusted),expected_manifest_sha256=pin,
                               controls=controls,astra_source=astra_source)
        require(fresh.get("status") == "D04_PRECLAIM_OBSERVATION_ADVICE" and len(fresh["options"]) == 1,
                "no unique pending candidate in the fresh snapshot")
        option=fresh["options"][0]
        require(option["offer_id"] == "read-brief-once" and option["path"] == C
                and option["narrowed_queries"] == (["alpha","shared"] if grouped else ["alpha"]) and option["cost_work_units"] == allowance.planned
                and option["prior_positive_terms_on_same_path"] == ([] if pure_negative else ["proof"])
                and option["negative_delivery_guaranteed"] is False,
                "candidate differs from the preselected synthetic order")
        reread=project(store,next_order,manifest,expected_manifest_sha256=pin)
        require(same_controller_context(trusted,reread) and
                still_same_preclaim(fresh,report=report,fresh_snapshot=for_m02(reread),
                    expected_manifest_sha256=pin,controls=controls,astra_source=astra_source),
                "advice changed before the controller fixture call")
        result=sup.cycle(fixture_mission=next_order)
        if pure_negative:
            from jarvis.document_service import read_negative_observation
            from tools.m02_d04_negative_addendum import narrow_absence, narrow_grouped_absence
            consume_negative=narrow_grouped_absence if grouped else narrow_absence
            require(result["execution"]["status"]=="BLOCK" and
                    result["execution"]["reason"]=="D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH",
                    "expected an explicitly verified negative BLOCK: " +
                    json.dumps({k:v for k,v in result.items() if k in ("execution","document_observation")},sort_keys=True))
            require(not store.status()["receipts"] and "consultation" not in result and "brief" not in result,
                    "negative was improperly promoted to a success")
            # Trusted synthetic controller obtains the attempt context from its
            # own event and previously fixed order, never from the proof body.
            matches=store.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                                      (next_tid,"D04_FIXTURE_ATTEMPT")).fetchall()
            require(len(matches)==1, "attempt cardinality changed")
            intent=json.loads(matches[0][0])
            expect=dict(task_id=next_tid, project="alpha",source_commit=head,
                        attempt_id=intent["attempt_id"],generation=intent["generation"],
                        request_digest=next_order.request_digest,objective_version=next_order.objective_version,
                        envelope_sha256=next_order.envelope_sha256,origin_sha256=origin_sha,
                        queue_contract_sha256=fixture_order_queue_sha(next_order))
            pin_from_current_controller=result["document_observation"]["report_sha256"]
            with Store(database,cache) as reopened:
                evidence=read_negative_observation(reopened,next_tid,expected_report_sha256=pin_from_current_controller)
            negative_bytes=canonical(evidence).encode("utf-8")
            narrowed=consume_negative(report,expected_basis_sha256=digest(report),negative=negative_bytes,
                                    expected_negative_sha256=pin_from_current_controller,controller_binding=expect,
                                    requested_bytes=next_auth.request)
            if grouped:
                details=narrowed.get("outcomes", [])
                completed=(narrowed["status"]=="GROUPED_LITERAL_BOUNDS_NARROWED"
                           and narrowed["distinct_documents_observed"]==1 and narrowed["updated_questions"]==2
                           and len(details)==2
                           and all(v["observed"]==[1,1] and v["previous"]==[1,2]
                                   and v["literal_verdict"]=="BELOW" for v in details))
            else:
                details=[narrowed]
                completed=(narrowed["status"]=="LITERAL_BOUNDS_NARROWED" and narrowed["observed"]==[1,1]
                           and narrowed["previous"]==[1,2] and narrowed["literal_verdict"]=="BELOW")
            require(completed and narrowed["task_finish"]=="NOT_EXECUTED"
                    and narrowed["automatic_followup"] is False,
                    "M02 did not consume the covered absence: "+json.dumps(narrowed,sort_keys=True))
            changed=consume_negative(report,expected_basis_sha256=digest(report),negative=negative_bytes,
                                   expected_negative_sha256=pin_from_current_controller,
                                   controller_binding={**expect,"attempt_id":"0"*64},requested_bytes=next_auth.request)
            require(changed["status"]=="UNKNOWN" and changed["reason"]=="NEGATIVE_WRONG_CONTROLLER_ATTEMPT",
                    "replacement attempt was accepted")
            from tools.m02_d04_post_absence import assess_followup
            recheck=assess_followup(report,expected_basis_sha256=digest(report),controls=controls,
                                    astra_source=astra_source,expected_advice_sha256=fresh["advice_sha256"],
                                    offer_id="read-brief-once",negative=negative_bytes,
                                    expected_negative_sha256=pin_from_current_controller,controller_binding=expect,
                                    requested_bytes=next_auth.request)
            require(recheck["status"]=="NO_RECHECK_NEEDED" and
                    recheck["covered_original_literals"]==len(terms)
                    and recheck["remaining_original_literals"]==0
                    and recheck["recommend_repeating_same_offer"] is False
                    and recheck["authority_granted"] is False,"old advice could be repeated")
            after_task = next(row for row in store.status()["tasks"] if row["id"] == next_tid)
            require(after_task["status"]=="BLOCK" and after_task["attempts"]==1 and not store.status()["receipts"],
                    "negative changed task closure")
            if grouped:
                from tools.m02_d04_redecision import CoveredAbsence
                from tools.m02_d04_revised_fixture_dev import exercise as revised
                covered=CoveredAbsence(manifest,pin,negative_bytes,pin_from_current_controller,expect,next_auth.request)
                report_out["revised_fixture"]=revised(repo,root,astra_source,terms,report,controls,covered,
                    original_plan,order_for,require,original_sources=SOURCES,A=A,C=C,git=git)
            report_out["preclaim_phase"]=report_out.pop("followup_phase")
            report_out["preclaim_attempts"]=report_out.pop("followup_attempts")
            return dict(report_out,fixture_effect="LOCAL_NEGATIVE_OBSERVATION_ONLY", task_status_observed=after_task["status"],
                        followup_attempts=after_task["attempts"], store_success_receipts=0,
                        path_count=evidence["paths"], literals_checked=evidence["literals_checked"],
                        wrong_attempt_refused=True, evidence_read_back=True,
                        old_offer_reassessment=recheck["status"],
                        original_questions_already_answered=recheck["covered_original_literals"],
                        basis_sha256=digest(report), negative_sha256=pin_from_current_controller,
                        previous=details[0]["previous"],observed=details[0]["observed"],threshold=details[0]["threshold"],
                        literal_verdict=details[0]["literal_verdict"],business_claim=narrowed["semantic_claim"],
                        **({"literal_outcomes":details,"distinct_documents_observed":1,
                            "updated_questions":narrowed["updated_questions"]} if grouped else {}))
        require(result["execution"]["status"]=="DONE_VERIFIED", "follow-up fixture not verified: "+json.dumps({k:v for k,v in result.items() if k in ("execution","document_observation")},sort_keys=True))
        receipt=result["document_observation"]
        require(receipt["task_id"]==next_tid and receipt["selected_path"]==C
                and receipt["observations"]==allowance.planned and receipt["path_count"]==1,
                "the follow-up did not use only the authorized file")
        with Store(database,cache) as reopened:
            after_receipt=read_fixture_receipt(reopened,next_tid,expected_anchor=receipt["archive_sha256"])
        require(after_receipt["attempt_id"]==receipt["attempt_id"], "follow-up archive differs")
        from tools.m02_d04_information import observe_supplied
        local=observe_supplied(report,expected_report_sha256=digest(report),controls=controls,astra_source=astra_source,
                              expected_advice_sha256=fresh["advice_sha256"],selected_offer="read-brief-once",
                              fixture_bytes=SOURCES[C])
        require(local["status"]=="D04_LOCAL_BUNDLE_OBSERVATION" and local["literal_results"]==[
            dict(query="alpha",literal_lines=0,previous_min=1,previous_max=2,new_min=1,new_max=1,
                 threshold=2,literal_verdict="BELOW")], "M02 didn't narrow the old report to one distinct literal match")
        after_task = next(row for row in store.status()["tasks"] if row["id"] == next_tid)
        require(after_task["status"]=="DONE_VERIFIED" and after_task["attempts"]==1,
                "follow-up was not completed in exactly one attempt")
        report_out["preclaim_phase"] = report_out.pop("followup_phase")
        report_out["preclaim_attempts"] = report_out.pop("followup_attempts")
        return dict(report_out,executed_only_in_fixture=True,followup_archive=receipt["archive_sha256"],
                    followup_completed=after_task["status"],followup_attempts=after_task["attempts"],
                    followup_fixture_observations=receipt["observations"],
                    old_alpha_bounds=[1,2],updated_alpha_bounds=[1,1],threshold=2,literal_only=True,
                    independent_business_claim="UNKNOWN",citation_control="proof",
                    fixture_effect="LOCAL_SYNTHETIC_PROOF_ONLY")


def run(astra_bytes, *, consume=False, pure_negative=False, grouped=False):
    with tempfile.TemporaryDirectory(prefix="jarvis-d04-m02-m03-") as directory:
        return exercise(Path(directory), astra_bytes,consume=consume,pure_negative=pure_negative or grouped,grouped=grouped)


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy",type=Path,help="local copy of the exact pinned Astra strategy")
    actions=parser.add_mutually_exclusive_group()
    actions.add_argument("--execute-fixture",action="store_true",help="exercise the one explicitly reserved mixed-evidence order")
    actions.add_argument("--negative-only-fixture",action="store_true",help="exercise only the reserved synthetic negative")
    actions.add_argument("--negative-bundle-fixture",action="store_true",help="exercise two requested terms on the same negative file")
    args=parser.parse_args()
    print(json.dumps(run(args.strategy.read_bytes(),consume=args.execute_fixture,pure_negative=args.negative_only_fixture,
                         grouped=args.negative_bundle_fixture),sort_keys=True))
