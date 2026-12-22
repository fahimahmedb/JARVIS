"""Run one reserved DEV negative and the ordinary queue on the same Store.

Everything is generated in a new temporary directory. No model, network,
production queue, real source or new access authority.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jarvis.core import Store, Refusal, canonical, digest
from jarvis.document_bundle_fixture import Authorization, POLICY, encoded, oid, verify_description
from jarvis.document_observation_budget import plan_fixture_observations
from jarvis.document_service import (_Attempt, _NEGATIVE_EVENT, _NEGATIVE_REASON,
                                     fixture_order_queue_sha, read_negative_observation)
from jarvis.m03_advisory_preclaim import DECL, for_m02, project, same_controller_context
from jarvis.supervisor import Supervisor
from tools.m03_document_cycle_dev import Scenario, C, SOURCES

TERM="not-present-in-any-fixture-source"


def need(ok, code):
    if not ok:
        raise Refusal("M03_COMPOSITION_"+code)


def ordinary(store, name, priority):
    data=(name+" synthetic").encode()
    (store.fixtures/name).write_bytes(data)
    sha=digest(data)
    return store.submit("beta","sha256",name,sha,sha,
                        label="Pure SHA-256 synthetic fixture",priority=priority)["task_id"]


def one_term_order(case):
    """Produce the controller request for exactly the selected synthetic source."""
    content=SOURCES[C]
    rows=[dict(path=C,blob_oid=oid(content),sha256=digest(content),queries=[TERM])]
    request=encoded(dict(task="D04-v1",objective="Verify the requested literal on one fixture source",manifest=rows))
    envelope=encoded(dict(project="alpha",task_id=case.task,request_origin="fixture-only",objective_version=1,
                          commit=case.head,citation_policy=POLICY,sources=rows,
                          manifest_blob=oid(encoded(rows)),request_digest=digest(request)))
    case.auth=Authorization(request,envelope)
    return replace(case.order(C),require_queued=True,compare_all=False,minimum_contents=None)


def run(*, withhold=False):
    with TemporaryDirectory(prefix="jarvis-d04-unified-") as raw_dir:
        case=Scenario(Path(raw_dir))
        case.store.close()
        bare=one_term_order(case)
        _,grant,specs=verify_description(case.auth,project=bare.project,task_id=bare.task_id)
        allowance=plan_fixture_observations(case.memory, auth=case.auth, order=bare,grant=grant,specs=specs)
        order=replace(bare,observation_allowance=allowance)
        contract=fixture_order_queue_sha(order)
        state=case.db.with_name("unified.sqlite")
        cache=case.cache.with_name("unified-cache");cache.mkdir()
        with Store(state,cache,create=True) as db:
            sup=Supervisor(db,[case.memory])
            accepted=sup.admit_next(_allowed_projects=(order.project,),_available=("local",),
                         _fixture_eligible=frozenset({order.task_id}),
                         _fixture_reservations={order.task_id:contract})
            need(accepted["task_id"]==order.task_id,"D04_RESERVATION")
            # Deliberately seed the exact old shape on a second project. The
            # executable old-to-new migration suite separately proves its origin.
            old=ordinary(db,"legacy-unknown.txt",2)
            fresh=ordinary(db,"never-started.txt",1)
            need(db.claim("old-fixture",allowed_projects=("beta",))["id"]==old,"LEGACY_LEASE")
            with db.tx():
                db.db.execute("UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,"
                              "generation=generation+1,reason='STOP_REVOKED' WHERE id=?",(old,))
                db.event("STOP",project="beta")
                db.event("RESUME",project="beta")
            origin=db.provenance(order.task_id)
            m=dict(schema=DECL,project=order.project,task_id=order.task_id,source_commit=grant.commit,
                   objective_version=order.objective_version,request_digest=order.request_digest,
                   queue_order_sha256=contract,origin_sha256=digest(canonical(origin).encode()),
                   work_budget=allowance.planned+1,verification_reserve=1,
                   basis_task_id=None,basis_report_sha256=None)
            wire=canonical(m).encode("utf-8")
            pin=digest(wire)
            def advisory():
                return project(db,order,wire,expected_manifest_sha256=pin)
            before=advisory()
            need(before["phase"]=="PENDING_PRECLAIM","INITIAL_PRECLAIM")
            with Store(state,cache) as control:
                control.stop()
                need(advisory()["global_stop"],"STOP_NOT_VISIBLE")
                control.stop(value=False)
            resumed=advisory()
            need(for_m02(before)==for_m02(resumed)
                 and not same_controller_context(before,resumed),"TRANSIENT_STOP_GUARD")
            rows={t["id"]:t for t in db.status()["tasks"]}
            need((rows[old]["status"],rows[old]["reason"],rows[old]["attempts"])
                 ==("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",1)
                 and rows[fresh]["attempts"]==0 and rows[order.task_id]["attempts"]==0,
                 "LEGACY_RECONCILIATION")
            completed=db.run_once(owner="ordinary-one")
            need(completed["status"]=="DONE_VERIFIED" and completed["task_id"]==fresh,"ORDINARY_ISOLATION")
            release=_Attempt.check_release
            def stop_before_delivery(attempt,**kwargs):
                with Store(state,cache) as control:
                    control.stop(project=order.project)
                    control.stop(project=order.project,value=False)
                return release(attempt,**kwargs)
            if withhold:
                with patch.object(_Attempt,"check_release",stop_before_delivery):
                    outcome=sup.cycle(fixture_mission=order)
            else:
                outcome=sup.cycle(fixture_mission=order)
            need(outcome["execution"]["reason"]==_NEGATIVE_REASON
                 and "consultation" not in outcome and "brief" not in outcome,"NEGATIVE_NOT_A_CLOSURE")
            view=outcome["document_observation"]
            needed="DEV_NEGATIVE_WITHHELD" if withhold else "DEV_REQUESTED_LITERALS_ABSENT"
            need(view["status"]==needed,"NEGATIVE_STATUS")
            if withhold:
                need("report_sha256" not in view and "matched_lines" not in view,"NEGATIVE_WAS_RELEASED")
            else:
                need(view["matched_lines"]==0 and view["citations"]==0,"NEGATIVE_SCOPE")
            stop_after=advisory()
            need(stop_after["phase"]=="TERMINAL_OR_UNAVAILABLE_NO_ADVICE","ADVICE_AFTER_TERMINAL")
            snapshot=db.status()
            need([e["task_id"] for e in snapshot["receipts"]]==[fresh],"EXTRA_SUCCESS_RECEIPT")
            need(db.run_once()["status"]=="IDLE_NO_ADMISSIBLE_WORK","REQUEUED")
            events=[e["kind"] for e in db.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq",
                                                     (order.task_id,))]
            need(events.count("LEASED")==events.count(_NEGATIVE_EVENT)==events.count("BLOCK")==1
                 and "DONE_VERIFIED" not in events,"D04_EVENTS")
        if not withhold:
            with Store(state,cache) as source:
                need(read_negative_observation(source,order.task_id,
                        expected_report_sha256=view["report_sha256"])==view,"REOPENED_OBSERVATION")
        body=dict(schema="JARVIS-M03-CONTROLLED-DEV-SMOKE/1",scope="SYNTHETIC_ONLY",
                  native_queue=dict(local_success_receipts=1,legacy_ambiguous_retry=False,
                                    d04_leases=1,d04_success_receipts=0),
                  preclaim=dict(transient_stop_expires_old_advice=True,advice_executed=False,
                                planned_observations=allowance.planned),
                  audience_result=outcome, historical_readback_checked=not withhold,
                  real_documents_read=False,model_used=False,production_qualified=False)
        return dict(body,smoke_sha256=digest(canonical(body).encode("utf-8")))


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--interrupt-before-release",action="store_true")
    args=a.parse_args()
    try:
        print(canonical(run(withhold=args.interrupt_before_release)))
    except (Refusal,OSError,ValueError,TypeError,KeyError):
        print('{"status":"COMPOSITION_WITHHELD"}',file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
