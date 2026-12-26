"""M06 independent local refusal of an authentic alternative context carried across Stores."""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import sys

PINS={
    "jarvis/authorized_documents.py": "af2cb1c4c285cd7ffd3d5659173fecc6153264cb",
    "jarvis/core.py": "b61ec5e8df9a3189d8d0209a041268cc4aa8511e",
    "tests/test_m03_authorized_schedule.py": "fb3b10102e7d040e00905f8492ae5744825d9a84"
}

def oid(blob):
    return hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()

def verify(root):
    root=root.resolve(strict=True)
    for name,pin in PINS.items():
        p=(root/name).resolve(strict=True)
        assert p.is_relative_to(root) and oid(p.read_bytes())==pin,name
    sys.path.insert(0,str(root))
    from jarvis.authorized_documents import LEASE_OWNER,_ALTERNATIVE_EVENT,admit_document_alternative,capture_document_alternative_basis
    from jarvis.core import Store,Refusal
    from tests.test_m03_authorized_schedule import A,B,AuthorizedDocumentScheduleTest,controller,lease_ids,row
    a,b=AuthorizedDocumentScheduleTest(),AuthorizedDocumentScheduleTest()
    a.setUp();b.setUp()
    try:
        def make(case,store):
            item,req,wire=case.submit(store,A,"m06-the-same-blocked-request")
            lease=store.claim(LEASE_OWNER,allowed_projects=(A,),_authorized_documents=item)
            assert lease["id"]==item.task_id
            store.stop(A)
            def unexpected(*_):
                raise AssertionError("Blocked documents must not open")
            item._reader_factory=unexpected
            return item,capture_document_alternative_basis(store,item),req
        def links(store):
            return store.db.execute("SELECT task_id,detail FROM events WHERE kind=? ORDER BY seq",(_ALTERNATIVE_EVENT,)).fetchall()
        def counts(store):
            return {k:store.db.execute(f"SELECT count(*) FROM {k}").fetchone()[0] for k in ("tasks","events","receipts")}
        with Store(a.path,a.fixtures) as left,Store(b.path,b.fixtures) as right:
            ar,aa,aq=make(a,left)
            br,bb,bq=make(b,right)
            assert ar.task_id==br.task_id and ar.request_sha256==br.request_sha256 and aq==bq
            assert aa.origin_sha256!=bb.origin_sha256
            assert aa.reason==bb.reason=="STOP_EFFECT_OUTCOME_UNKNOWN"
            assert left._scope_identity!=right._scope_identity
            blocked_id=br.task_id
            right_before,left_before=counts(right),counts(left)
            initial_left,initial_right=row(left,blocked_id),row(right,blocked_id)
            req=b.request(B,"m06-separate-admission")
            next_b=controller(b.root,B,req)
            signed=b.wire("admit",B,req)
            results=[]
            for basis,expected,cause in (
                  (aa,"DOCUMENT_STORE_IDENTITY_MISMATCH","AUTHENTIC_CONTEXT_FROM_ANOTHER_STORE"),
                  (dataclasses.replace(aa,runtime=br),"DOCUMENT_ALTERNATIVE_BASIS_CHANGED","RIGHT_RUNTIME_WRONG_SIGNED_ORIGIN")):
                try: admit_document_alternative(right,next_b,signed,basis)
                except Refusal as exc: assert str(exc)==expected,(exc,expected)
                else: raise AssertionError(cause)
                assert counts(right)==right_before and counts(left)==left_before
                assert not links(right) and row(right,next_b.task_id) is None
                assert lease_ids(right)==[blocked_id]
                results.append({"case":cause,"refusal":expected,"no_new_task_link_or_lease":True})
            assert admit_document_alternative(right,next_b,signed,bb)["status"]=="PENDING"
            assert admit_document_alternative(right,next_b,signed,bb)["status"]=="NO_CHANGE_REQUIRED"
            assert len(links(right))==1 and not links(left)
            assert json.loads(links(right)[0]["detail"])["blocked_origin_sha256"]==bb.origin_sha256
            assert b.walk(right,br,next_b)["task_id"]==next_b.task_id
            read=next_b.read_result(right,b.wire("read",B,req))
            assert read["task_id"]==next_b.task_id
            assert counts(left)==left_before and row(left,blocked_id)==initial_left
            assert row(right,blocked_id)==initial_right and row(right,next_b.task_id)["attempts"]==1
            assert [r["task_id"] for r in right.status()["receipts"]]==[next_b.task_id]
            assert lease_ids(right)==[blocked_id,next_b.task_id]
        print(json.dumps({"schema":"JARVIS-M06-ALTERNATIVE-STORE-BASIS-REVIEW/1",
            "source_pins_validated":len(PINS),"genuinely_separate_stores":2,
            "same_a_task_and_request_with_distinct_origins":True,
            "invalid_cases":results,"valid_b_links":1,"valid_b_receipts":1,
            "blocked_a_unchanged_in_both_stores":True,"no_route_model_or_oracle":True},sort_keys=True))
    finally:
        b.doCleanups();a.doCleanups()

if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0 and len(sys.argv)==2
    verify(Path(sys.argv[1]))
