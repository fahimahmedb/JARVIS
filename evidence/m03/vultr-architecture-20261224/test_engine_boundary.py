"""Hermes native queue + candidate boundary, synthetic network-free bridge."""
import contextlib, io, json, secrets, tempfile, time, unittest, sqlite3, hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import chat
import engine_boundary as e
import p0_missions as pm
import test_p0_missions as pf

class Crash(BaseException): pass

class MockWire:
    def __init__(self): self.calls=[]; self.usage=e.digest("initial"); self.mode="ok"; self.hook=None
    def factory(self,auth):
        def send(req,*,deadline_monotonic,cancelled):
            self.calls.append(("PRE",req["attempt_id"]))
            assert not auth.live_permitted({})
            assert not auth.history_permitted({},e.digest("h"))
            h=e.digest(req["messages"])
            meta=dict(attempt_id=req["attempt_id"],project=req["project"],
                lease_generation=req["lease_generation"],deadline_monotonic=deadline_monotonic,
                payload_sha256=h,route=e.ROUTE,model_request=e.VULTR,input_bound=req["input_bound"],
                output_cap=req["max_tokens"],money_micros=0,egress_class=req["egress_class"],
                provider_account_scope=req["provider_account_scope"],tool_schemas_sha256=e.digest({}))
            if self.mode=="wrong-route":meta["model_request"]="paid"
            c=auth.begin(meta)
            if self.mode=="fail-before":raise RuntimeError("before")
            pre=self.usage
            cat=e.digest("exact-free")
            facts=dict(canonical_model="deepseek-v4.1-flash-1214:free",expected_cost_usd="0",
                       catalog_sha256=cat,usage_pre_sha256=e.digest("changed") if self.mode=="usage-before" else pre)
            if not auth.bind_preflight(c,facts):
                auth.abort(c,"preflight refused"); raise RuntimeError("preflight refused")
            if self.mode=="bad-hash":auth.mark_dispatch(c,e.digest("wrong"))
            if self.mode=="stop-before": chat.admin("revoke")
            if cancelled():auth.abort(c,"cancelled");raise RuntimeError("cancelled")
            auth.mark_dispatch(c,h)
            self.calls.append(("POST",req["attempt_id"]))
            if self.mode=="timeout":raise TimeoutError("synthetic transport cut")
            if self.hook:self.hook()
            idx=sum(x[0]=="POST" for x in self.calls)
            post=e.digest([pre,idx])
            content="Réponse synthétique"
            if self.mode=="schema-fail":content="INVALID"
            if self.mode=="mission-abstain":
                content=pf._step_json("abstain",reason="Aucune pièce décisive")
            proof=dict(schema="jarvis.vultr.receipt.v1",project=req["project"],lease_generation=req["lease_generation"],billing_status="CONTRACT_PRICE_ZERO_ACTUAL_INVOICE_PENDING",attempt_id=req["attempt_id"],request_sha256=h,model_returned=e.VULTR,
                       model_evidence="fixture_only",provider_request_id="fake"+str(idx),route=e.ROUTE,
                       catalog_sha256=cat,response_sha256=e.digest(content),content_sha256=hashlib.sha256(content.encode()).hexdigest(),usage_pre_sha256=pre,
                       usage_post_sha256=post,usage=dict(prompt_tokens=21,completion_tokens=13,total_tokens=34,
                           cached_input_tokens=0,reasoning_tokens=None),
                       reconciled=True,expected_cost_usd="0",actual_cost_usd=None,status="RECEIVED",finish="end_turn")
            if self.mode=="unknown-cost":proof["expected_cost_usd"]="0.01"
            if self.mode=="changed-id":proof["model_returned"]="paid"
            if self.mode=="duplicate-id":proof["provider_request_id"]="fake1"
            if self.mode=="truncate":proof["status"]="TRUNCATED"
            auth.settle(c,proof);self.usage=post
            return dict(content=content,identity=dict(model=e.VULTR,provider="vultr",model_evidence="fixture_only"),usage=proof["usage"],
                        receipt=proof,status=proof["status"],tool_calls=[])
        return send

class Native(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old=(chat.HOME,chat.ENGINE_RUNTIME,chat.generate)
        self.oldstore=getattr(chat,"STORE",None)
        chat.HOME=Path(self.tmp.name)
        chat.admin("init")
        self.ctx=chat.open_persistence(chat.profile_scope(home=chat.HOME),eager=True)
        chat.STORE=self.ctx.__enter__()
        self.addCleanup(self.cleanup)
        self.mock=MockWire()
        self.local=[]
        self.scope=e.digest("synthetic-account")
        def lightweight(messages,**kwargs):
            self.local.append(messages)
            return "LOCAL",{"prompt_tokens":4,"completion_tokens":2,"total_tokens":6},chat.model_record(True,chat.MODEL)
        chat.generate=lightweight
        def validate(content,schema):
            if content=="INVALID":raise ValueError("schema fixture")
            if schema is not None:json.loads(content)
            return content
        chat.ENGINE_RUNTIME=e.Runtime(self.mock.factory,validate,self.scope,lambda req,deadline:SimpleNamespace(meta={"payload_sha256":e.digest(req["messages"])}))
        with chat.tx() as db:e.attest_initial_account(db,self.scope,self.mock.usage)
    def cleanup(self):
        self.ctx.__exit__(None,None,None)
        chat.HOME,chat.ENGINE_RUNTIME,chat.generate=self.old
        if self.oldstore is not None:chat.STORE=self.oldstore
    def token(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):chat.admin("pair")
        with chat.tx() as db:return chat.login(db,buf.getvalue().strip())
    def data(self,**kw):
        return dict(cid=secrets.token_hex(16),tid=secrets.token_hex(16),question="Fixture synthétique 2+2",docs=[],engine="strong",**kw)
    def approve(self,d,*,payload=None,extra=False):
        with chat.tx() as db:
            p=chat.policy(db)
            row=dict(d,epoch=p["epoch"],docs=chat.canonical([]),mission_commit=None)
            msgs=chat.build(row)
            h=e.manifest(msgs,None,900) if payload is None else payload
            e.approve(db,tid=d["tid"],cid=d["cid"],epoch=p["epoch"],question_sha=e.digest(d["question"]),
                      docs_sha=e.digest([]),commit_sha=None,request_shas=[h],expires=int(time.time())+600,account_scope=self.scope)
    def admit(self,d,approved=True):
        if approved:self.approve(d)
        tok=self.token()
        with chat.tx() as db:
            chat.submit(db,chat.authorize(db,tok),d)
            db.execute("DELETE FROM clients WHERE hash=?",(chat.sha(tok),))
        return d
    def read(self,d):
        tok=self.token()
        with chat.tx() as db:
            return chat.display(db,chat.authorize(db,tok),d["cid"])["turns"][-1]
    def row(self,d):
        with chat.tx() as db:return dict(db.execute("SELECT * FROM turns WHERE tid=?",(d["tid"],)).fetchone())
    def effects(self,d):
        with chat.tx() as db:return [dict(r) for r in db.execute("SELECT * FROM engine_effects WHERE tid=? ORDER BY ordinal",(d["tid"],))]
    def post_count(self):return sum(x[0]=="POST" for x in self.mock.calls)
    def test_strong_original_two_clients_no_replay(self):
        d=self.admit(self.data())
        with patch.object(chat,"ready",return_value=False):
            self.assertTrue(chat.process(check_model=True))
        before=self.read(d)
        self.assertEqual(before["answer"],"Réponse synthétique")
        self.assertEqual(before["receipt"]["model"],e.VULTR)
        self.assertEqual(before["receipt"]["engine"]["effects"][0]["evidence"]["actual_cost_usd"],None)
        self.assertEqual(before["receipt"]["usage"]["total_tokens"],34)
        chat.recover();self.admit(d,approved=False)
        self.assertFalse(chat.process())
        self.assertEqual(self.read(d),before)
        self.assertEqual(self.post_count(),1)
        self.assertEqual(self.local,[])
        self.assertEqual(self.effects(d)[0]["state"],"RECEIVED")
    def test_light_untouched(self):
        d=self.data();d["engine"]="light";self.admit(d,approved=False)
        self.assertTrue(chat.process());self.assertEqual(self.read(d)["answer"],"LOCAL")
        self.assertEqual(self.local.__len__(),1);self.assertEqual(self.post_count(),0)
    def test_no_grant_rollback(self):
        d=self.data()
        with self.assertRaises(chat.Reject):self.admit(d,approved=False)
        with chat.tx() as db:self.assertIsNone(db.execute("SELECT 1 FROM turns WHERE tid=?",(d["tid"],)).fetchone())
    def test_no_runtime_reject_and_park_existing(self):
        d=self.admit(self.data());chat.ENGINE_RUNTIME=None
        self.assertFalse(chat.process());self.assertEqual(self.row(d)["status"],"queued")
        d2=self.data();self.approve(d2)
        with self.assertRaises(chat.Reject):self.admit(d2,approved=False)
        self.assertEqual(self.post_count(),0);self.assertEqual(self.local,[])
    def test_manifest_mismatch_zero_dispatch(self):
        d=self.data();self.approve(d,payload=e.digest("wrong"));self.admit(d,approved=False)
        self.assertTrue(chat.process());self.assertEqual(self.row(d)["status"],"unknown")
        self.assertEqual(self.post_count(),0);self.assertEqual(self.effects(d),[])
    def test_revoked_grant_queues_no_dispatch(self):
        d=self.admit(self.data())
        with chat.tx() as db:db.execute("UPDATE engine_grants SET revoked=1")
        self.assertFalse(chat.process());self.assertEqual(self.row(d)["status"],"queued");self.assertEqual(self.post_count(),0)
    def test_route_switch_same_tid_rejected(self):
        d=self.admit(self.data());d["engine"]="light"
        with self.assertRaises(chat.Reject):self.admit(d,approved=False)
        self.assertEqual(self.row(d)["status"],"queued")
    def test_wrong_route_before_post(self):
        self.mock.mode="wrong-route";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.post_count(),0);self.assertEqual(self.row(d)["status"],"unknown")
        self.assertEqual(self.effects(d),[])
    def test_failure_before_post_consumes_no_tokens(self):
        self.mock.mode="fail-before";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"ABORTED");self.assertEqual(self.post_count(),0)
        chat.recover();self.assertFalse(chat.process())
    def test_external_usage_change_no_post(self):
        self.mock.mode="usage-before";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"ABORTED");self.assertEqual(self.post_count(),0)
    def test_daily_output_reservation_not_counter_only(self):
        d=self.admit(self.data())
        with patch.object(e,"CAP",910):
            self.assertTrue(chat.process())
            d2=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.row(d2)["status"],"unknown")
        self.assertEqual(self.post_count(),1)
        self.assertEqual(self.effects(d2),[])
    def test_account_drift_quarantines_only_strong(self):
        self.mock.mode="usage-before";d=self.admit(self.data());self.assertTrue(chat.process())
        with chat.tx() as db:self.assertEqual(db.execute("SELECT quarantined FROM engine_accounts").fetchone()[0],1)
        d2=self.admit(self.data());self.assertFalse(chat.process())
        self.assertEqual(self.read(d2)["engine"]["reason"],"WAIT_CANDIDATE_OR_GRANT")
        self.assertEqual(self.post_count(),0)
    def test_missing_route_binding_never_falls_back(self):
        d=self.admit(self.data())
        with chat.tx() as db:db.execute("DELETE FROM engine_turns WHERE tid=?",(d["tid"],))
        self.assertTrue(chat.process())
        self.assertEqual(self.row(d)["status"],"unknown")
        self.assertEqual(self.post_count(),0);self.assertEqual(self.local,[])
        with self.assertRaises(chat.Reject):self.read(d)
    def test_wrong_prepared_body_no_dispatch(self):
        chat.ENGINE_RUNTIME.wire_preparer=lambda req,deadline:SimpleNamespace(meta={"payload_sha256":e.digest("wrong")})
        d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.post_count(),0);self.assertEqual(self.effects(d),[])
    def test_validator_cannot_replace_text(self):
        chat.ENGINE_RUNTIME.validator=lambda txt,s:"unrelated"
        d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.row(d)["status"],"unknown")
        ef=self.effects(d)[0]
        self.assertEqual(ef["state"],"RECEIVED")
        self.assertNotIn("validation",json.loads(ef["evidence"]))
        self.assertEqual(self.post_count(),1)
    def test_canonical_json_only_no_new_facts(self):
        self.assertIn("derived_sha256",e.validate_projection('{"b": 2,"a":1}','{"a":1,"b":2}',{}))
        for raw,derived in [('{"x":3}','{"x":4}'),('{"x":false}','{"x":0}'),('{"x":1,"x":1}','{"x":1}'),('{"x":3}','{"x":3,"y":0}')]:
            with self.assertRaises((e.EngineRefusal,ValueError)):e.validate_projection(raw,derived,{})
    def test_request_rate_hard_guard(self):
        requests=[self.admit(self.data())]
        for j in range(31):
            d=requests[-1];self.assertTrue(chat.process())
            self.assertEqual(self.row(d)["status"],"done" if j<30 else "unknown")
            if j<30:requests.append(self.admit(self.data()))
        self.assertEqual(self.post_count(),30)
        self.assertEqual(self.effects(requests[-1])[0]["state"],"ABORTED")
    def test_bad_wire_before_post(self):
        self.mock.mode="bad-hash";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"ABORTED");self.assertEqual(self.post_count(),0)
    def test_stop_before_dispatch(self):
        self.mock.mode="stop-before";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.post_count(),0);self.assertEqual(self.row(d)["status"],"stopped")
        self.assertEqual(self.effects(d)[0]["state"],"ABORTED")
    def test_stop_after_dispatch_receipt_held(self):
        self.mock.hook=lambda:chat.admin("revoke")
        d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.post_count(),1);self.assertEqual(self.row(d)["status"],"stopped")
        self.assertEqual(self.effects(d)[0]["state"],"RECEIVED");chat.recover()
    def test_timeout_unknown_freeze_strong_but_local_progress(self):
        self.mock.mode="timeout";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"UNKNOWN")
        self.assertEqual(self.row(d)["status"],"unknown")
        with chat.tx() as db:self.assertEqual(db.execute("SELECT quarantined FROM engine_accounts").fetchone()[0],1)
        chat.recover();self.admit(d,approved=False)
        d2=self.admit(self.data());self.assertFalse(chat.process())
        d3=self.data();d3["engine"]="light";self.admit(d3,approved=False)
        self.assertTrue(chat.process());self.assertEqual(self.read(d3)["answer"],"LOCAL")
        self.assertEqual(self.row(d2)["status"],"queued");self.assertEqual(self.post_count(),1)
    def test_changed_model_unknown(self):
        self.mock.mode="changed-id";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"UNKNOWN");self.assertEqual(self.post_count(),1)
    def test_cost_mismatch_unknown(self):
        self.mock.mode="unknown-cost";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"UNKNOWN");self.assertEqual(self.post_count(),1)
    def test_invalid_schema_known_usage_no_publish(self):
        self.mock.mode="schema-fail";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"RECEIVED")
        self.assertEqual(self.row(d)["status"],"unknown");self.assertEqual(self.post_count(),1)
    def test_truncation_known_usage_no_publish(self):
        self.mock.mode="truncate";d=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d)[0]["state"],"RECEIVED");self.assertEqual(self.row(d)["status"],"unknown")
    def test_duplicate_provider_id_quarantine(self):
        d=self.admit(self.data());self.assertTrue(chat.process())
        self.mock.mode="duplicate-id";d2=self.admit(self.data());self.assertTrue(chat.process())
        self.assertEqual(self.effects(d2)[0]["state"],"UNKNOWN");self.assertEqual(self.post_count(),2)
    def test_no_recompute_after_hermes_append_cut(self):
        d=self.admit(self.data());typ=type(chat.STORE.messages);orig=typ.append
        def cut(repo,sid,msg,*args,**kw):
            x=orig(repo,sid,msg,*args,**kw)
            if msg.message_uid=="a"+d["tid"]:raise Crash()
            return x
        with patch.object(typ,"append",cut),self.assertRaises(Crash):chat.process()
        self.assertEqual(self.row(d)["status"],"running");chat.recover()
        self.assertEqual(self.read(d)["answer"],"Réponse synthétique")
        self.assertEqual(self.post_count(),1);self.assertFalse(chat.process())
    def test_cut_before_hermes_append_is_unknown(self):
        d=self.admit(self.data());typ=type(chat.STORE.messages);orig=typ.append
        def cut(repo,sid,msg,*args,**kw):
            if msg.message_uid=="a"+d["tid"]:raise Crash()
            return orig(repo,sid,msg,*args,**kw)
        with patch.object(typ,"append",cut),self.assertRaises(Crash):chat.process()
        chat.recover();self.assertEqual(self.row(d)["status"],"unknown")
        self.assertFalse(chat.process());self.assertEqual(self.post_count(),1)
        self.assertEqual(self.read(d)["engine"]["state"],"REFUSED")
    def test_tampered_receipt_refused_on_readback(self):
        d=self.admit(self.data());self.assertTrue(chat.process())
        with chat.tx() as db:
            r=json.loads(db.execute("SELECT receipt FROM turns WHERE tid=?",(d["tid"],)).fetchone()[0])
            r["engine"]["effects"][0]["evidence"]["usage"]["completion_tokens"]=99
            db.execute("UPDATE turns SET receipt=? WHERE tid=?",(chat.canonical(r),d["tid"]))
        with self.assertRaises(chat.Reject):self.read(d)
        self.assertEqual(self.post_count(),1)
    def test_queue_four_existing_lane(self):
        reqs=[self.admit(self.data()) for _ in range(4)]
        d=self.data();self.approve(d)
        with self.assertRaises(chat.Reject):self.admit(d,approved=False)
        self.assertEqual(self.post_count(),0)
        for d in reqs:self.assertTrue(chat.process());self.assertEqual(self.row(d)["status"],"done")
        self.assertEqual(self.post_count(),4)
    def test_deterministic_plan_reject_remote(self):
        d=self.data();d["question"]="/plan {}"
        self.approve(d)
        with self.assertRaises(chat.Reject):self.admit(d,approved=False)
        self.assertEqual(self.post_count(),0)

if __name__=="__main__":unittest.main(verbosity=2)

