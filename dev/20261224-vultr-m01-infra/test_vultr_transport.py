#!/usr/bin/env python3
"""Offline test fixture of native Authority + exact wire parser. No live calls."""
import unittest, copy, json, sqlite3, tempfile, pathlib, os, sys, threading, time
import bounded_worker
from decimal import Decimal
from unittest.mock import patch
import vultr_transport as T
import vultr_protocol as P

def usage(i=100,o=40):
    return {"usage":{"current_month":{"chat":0,"chat_input":0,"chat_usage":[{"model":P.CANON,"input_tokens":i,"output_tokens":o}],"image":Decimal("0.0"),"image_sm":Decimal("0.0"),"tts":0,"tts_sm":0}}}
def catalog(path,price="0"):
    if path==P.ALIASLIST:return {"has_more":False,"data":[{"id":P.ALIAS}]}
    if path==P.MODELGET:return {"id":P.ALIAS}
    if path==P.DETAIL:return {"id":P.CANON,"quantization":"mxfp4","datacenters":[{"country_code":"US","region":"atl"}],"hugging_face_id":"deepseek-ai/DeepSeek-V4.1-Flash-1214","input_modalities":[{"type":"text","supported_inputs":{"max_context_length":{"value":P.CTX}}}],"output_modalities":[{"type":"text","streaming":True,"max_length":{"value":P.CTX},"supported_parameters":{"reasoning_effort":{"values":["high"]}}}]}
    if path==P.CATALOG:return {"data":[{"id":P.CANON,"pricing":{"prompt":"0","completion":price},"context_length":P.CTX,"top_provider":{"context_length":P.CTX,"max_completion_tokens":P.CTX},"requires_funding":False,"hugging_face_id":"deepseek-ai/DeepSeek-V4.1-Flash-1214","reasoning":{"supported_efforts":["high"],"supports_max_tokens":True},"rate_limits":{"text":{"requests_per_minute":30,"concurrent_requests":4}}}]}
    raise AssertionError(path)
def lines(case="ok"):
    d=[{"type":"message_start","message":{"role":"assistant","model":P.CANON if case!="wrong_model" else "paid","id":"fixture-id","content":[],"usage":{"input_tokens":10,"cache_read_input_tokens":3,"cache_creation_input_tokens":0}}},
       {"type":"content_block_start","index":0,"content_block":{"type":"thinking","thinking":"","signature":""}},
       {"type":"content_block_delta","index":0,"delta":{"type":"thinking_delta","thinking":"synthetic private trace"}},
       {"type":"content_block_delta","index":0,"delta":{"type":"signature_delta","signature":"fixture-signature"}},
       {"type":"content_block_stop","index":0}]
    if case=="tool":
        d += [{"type":"content_block_start","index":1,"content_block":{"type":"tool_use","id":"call-1","name":"read_fixture","input":{}}},
              {"type":"content_block_delta","index":1,"delta":{"type":"input_json_delta","partial_json":'{"id":"A"}'}},
              {"type":"content_block_stop","index":1}]
        finish="tool_use"
    else:
        d += [{"type":"content_block_start","index":1,"content_block":{"type":"text","text":""}},
              {"type":"content_block_delta","index":1,"delta":{"type":"text_delta","text":'{"resultat":300}'}},
              {"type":"content_block_stop","index":1}]
        finish="max_tokens" if case=="truncate" else "end_turn"
    d += [{"type":"message_delta","delta":{"stop_reason":finish},"usage":{"output_tokens":40}}]
    if case!="eof":d += [{"type":"message_stop"}]
    if case=="late":d += [{"type":"content_block_start","index":4,"content_block":{"type":"text","text":"late"}}]
    if case=="missing_cache":del d[0]["message"]["usage"]["cache_read_input_tokens"]
    if case=="null_creation":d[0]["message"]["usage"]["cache_creation_input_tokens"]=None
    if case=="bool_index":d[2]["index"]=False
    if case=="cache_bool":d[0]["message"]["usage"]["cache_creation_input_tokens"]=False
    arr=[]
    for e in d:
        val=P.canon(e)
        if case=="duplicate" and e["type"]=="message_start":val=val.replace('"model":"'+P.CANON+'"','"model":"paid","model":"'+P.CANON+'"')
        arr.extend([("event: "+e["type"]).encode(),("data: "+val).encode(),b""])
    return arr

class FixtureWire:
    kind="fixture"
    def __init__(self,fault=None):
        self.fault=fault;self.gets=0;self.posts=0;self.i=100;self.o=40;self.case="ok"
    def get(self,path,*,deadline,cancelled):
        if cancelled():raise P.Stop("STOPPED")
        self.gets+=1
        if path==P.USAGE:
            return usage(self.i+(1 if self.fault=="drift" and self.posts else 0),self.o)
        return catalog(path,".01" if self.fault=="price" else "0")
    def stream(self,payload,*,deadline,cancelled):
        assert payload["model"]==P.ALIAS and payload["stream"] is True
        self.posts+=1
        if self.fault=="timeout":raise TimeoutError
        r=P.parse_sse(lines(self.fault if self.fault in {"wrong_model","eof","late","missing_cache","cache_bool","null_creation","bool_index","duplicate","truncate","tool"} else "ok"),payload["max_tokens"])
        r["id"]="fixture-"+str(self.posts);self.i+=r["input_tokens"];self.o+=r["output_tokens"]
        if self.fault=="forbidden":r["content"]=[{"type":"tool_use","id":"bad","name":"publish","input":{}}];r["finish"]="tool_use"
        if self.fault=="output_over":r["output_tokens"]=payload["max_tokens"]+1
        return r
class FixtureAuthority:
    """Actual SQLite transactions, isolated. Models required native control.db behavior,
    not installed product table/second queue. Clock injected for deterministic tests."""
    def __init__(self,path,wire,cap=120000):
        self.path=path;self.lock=threading.RLock();self.cap=cap;self.now=1.0;self.stop=False;self.lost=False;self.mark_fail=False;self.settle_fail=False;self.history=None
        self.db=sqlite3.connect(path,check_same_thread=False,isolation_level=None);self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("CREATE TABLE a(id TEXT PRIMARY KEY,state TEXT,request_sha TEXT,cap INTEGER,receipt TEXT,at REAL); CREATE TABLE state(id INTEGER PRIMARY KEY,baseline TEXT,spent INTEGER,quarantine INTEGER);")
        start=P.get_usage(type("M",(),{"get":lambda _,p:T.normalize_usage(usage())})())
        self.db.execute("INSERT INTO state VALUES(1,?,0,0)",(P.sha(start),))
    def tx(self):return self.lock
    def begin(self,m):
        with self.tx():
            self.db.execute("BEGIN IMMEDIATE")
            try:
                base,spent,q=self.db.execute("SELECT baseline,spent,quarantine FROM state WHERE id=1").fetchone()
                if self.stop or q or m["money_micros"]!=0 or m["egress_class"] not in T.ALLOWED_EGRESS or spent+m["output_cap"]>self.cap or self.db.execute("SELECT count(*) FROM a WHERE state IN ('HELD','SENT','UNKNOWN')").fetchone()[0] or self.db.execute("SELECT count(*) FROM a WHERE at>? AND state!='ABORTED'",(self.now-60,)).fetchone()[0]>=30:raise P.Stop("AUTHORITY_DENIED")
                self.db.execute("INSERT INTO a VALUES(?,?,?,?,NULL,?)",(m["attempt_id"],"HELD",m["payload_sha256"],m["output_cap"],self.now));self.db.commit()
            except Exception:
                self.db.rollback();raise
        return {"claim_id":m["attempt_id"],"attempt_id":m["attempt_id"],"payload_sha256":m["payload_sha256"]}
    def check(self,c):
        if self.stop:return False
        return self.db.execute("SELECT state FROM a WHERE id=?",(c["attempt_id"],)).fetchone()[0] in ("HELD","SENT")
    def bind_preflight(self,c,f):
        base=self.db.execute("SELECT baseline FROM state WHERE id=1").fetchone()[0]
        return self.check(c) and f.get("usage_pre_sha256")==base and f.get("expected_cost_usd")=="0" and f.get("canonical_model")==P.CANON
    def mark_dispatch(self,c,h):
        with self.tx():
            row=self.db.execute("UPDATE a SET state='SENT' WHERE id=? AND state='HELD' AND request_sha=?",(c["attempt_id"],h))
            assert row.rowcount==1
            if self.mark_fail:raise OSError("uncertain durable marker")
    def settle(self,c,r):
        with self.tx():
            if self.settle_fail:raise OSError("failure storing terminal")
            self.db.execute("BEGIN IMMEDIATE")
            try:
                x=self.db.execute("UPDATE a SET state='SETTLED',receipt=? WHERE id=? AND state='SENT'",(P.canon(r),c["attempt_id"]));assert x.rowcount==1
                self.db.execute("UPDATE state SET baseline=?,spent=spent+? WHERE id=1",(r["usage_post_sha256"],r["usage"]["completion_tokens"]));self.db.commit()
            except Exception:self.db.rollback();raise
    def abort(self,c,reason):self.db.execute("UPDATE a SET state='ABORTED' WHERE id=? AND state='HELD'",(c["attempt_id"],))
    def unknown(self,c,reason):
        with self.tx():
            self.db.execute("BEGIN IMMEDIATE")
            try:self.db.execute("UPDATE a SET state='UNKNOWN' WHERE id=?",(c["attempt_id"],));self.db.execute("UPDATE state SET quarantine=1 WHERE id=1");self.db.commit()
            except Exception:self.db.rollback();raise
    def live_permitted(self,m):return False
    def history_permitted(self,c,h):return self.history==h

def request(i="case-1"):
    return {"attempt_id":i,"project":"synthetic","lease_generation":1,"messages":[{"role":"system","content":"Only fictitious test."},{"role":"user","content":"17*19-23"}],"max_tokens":1024,"input_bound":2048,"effort":"high","egress_class":"SYNTHETIC","provider_account_scope":"fixture-account"}
def tool_request(i="case-1"):
    r=request(i);r["tools"]=[{"name":"read_fixture","description":"immutable synthetic fixture","input_schema":{"type":"object","properties":{"id":{"type":"string","enum":["A"]}},"required":["id"],"additionalProperties":False}}]
    return r
class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.w=FixtureWire();self.a=FixtureAuthority(pathlib.Path(self.tmp.name)/"native-fixture.db",self.w);self.t=T.Transport(self.a,self.w,clock=lambda:1.,sleep=lambda _:None)
    def tearDown(self):self.a.db.close();self.tmp.cleanup()
    def send(self,r=None):
        return self.t.send(r or request(),deadline_monotonic=200.,cancelled=lambda:False)
    def fail(self,code,effect,r=None):
        with self.assertRaises(T.TransportError) as a:self.send(r)
        self.assertEqual(a.exception.code,code);self.assertEqual(a.exception.effect,effect)
    def test_nominal(self):
        r=self.send();self.assertEqual(r["status"],"RECEIVED");self.assertEqual(r["content"],'{"resultat":300}')
        self.assertEqual(r["usage"],{"prompt_tokens":13,"completion_tokens":40,"total_tokens":53,"cached_input_tokens":3,"reasoning_tokens":None})
        self.assertIsNone(r["receipt"]["actual_cost_usd"]);self.assertEqual(r["identity"]["model"],P.CANON);self.assertEqual(r["identity"]["model_evidence"],"fixture_only")
        self.assertEqual(self.w.posts,1);self.assertNotIn("synthetic private trace",P.canon(r["receipt"]))
    def test_duplicate(self):
        self.send();get=self.w.gets
        with self.assertRaises(T.TransportError):self.send()
        self.assertEqual(self.w.posts,1);self.assertEqual(self.w.gets,get)
    def test_second_new_attempt_baseline(self):
        self.send();self.send(request("case-2"));self.assertEqual(self.w.posts,2)
    def test_external_activity_before(self):
        self.w.i+=1;self.fail("BASELINE_OR_PREFLIGHT_DENIED","PRE_DISPATCH_REFUSED");self.assertEqual(self.w.posts,0)
    def test_price(self):
        self.w.fault="price";self.fail("NONZERO_PRICE","PRE_DISPATCH_REFUSED");self.assertEqual(self.w.posts,0)
    def test_wrong_model(self):
        self.w.fault="wrong_model";self.fail("MODEL_MISMATCH","UNKNOWN");self.assertEqual(self.w.posts,1)
    def test_timeout_unknown(self):
        self.w.fault="timeout";self.fail("INTERNAL_FAILURE","UNKNOWN");self.assertEqual(self.w.posts,1)
        self.fail("AUTHORITY_DENIED","PRE_DISPATCH_REFUSED",request("next"));self.assertEqual(self.w.posts,1)
    def test_usage_drift(self):
        self.w.fault="drift";self.fail("UNRECONCILED_USAGE","UNKNOWN");self.assertEqual(self.w.posts,1)
    def test_eof(self):
        self.w.fault="eof";self.fail("INCOMPLETE","UNKNOWN")
    def test_duplicate_json(self):
        self.w.fault="duplicate";self.fail("DUP_JSON","UNKNOWN")
    def test_stream_after_finish(self):
        self.w.fault="late";self.fail("AFTER_MESSAGE_STOP","UNKNOWN")
    def test_missing_cache(self):
        self.w.fault="missing_cache";self.fail("TOKEN_BOUNDS","UNKNOWN")
    def test_cache_bool(self):
        self.w.fault="cache_bool";self.fail("TOKEN_BOUNDS","UNKNOWN")
    def test_truncate_known(self):
        self.w.fault="truncate";self.assertEqual(self.send()["status"],"TRUNCATED");self.assertEqual(self.w.posts,1)
    def test_output_over(self):
        self.w.fault="output_over";self.fail("ACTUAL_TOKEN_BOUNDS","UNKNOWN")
    def test_egress_denied(self):
        q=request();q["egress_class"]="PRIVATE";self.fail("EGRESS_DENIED","PRE_DISPATCH_REFUSED",q);self.assertEqual(self.w.gets,0)
    def test_paid_option_denied(self):
        q=request();q["model"]="paid";self.fail("REQUEST_FIELDS","PRE_DISPATCH_REFUSED",q)
    def test_effort_unqualified(self):
        q=request();q["effort"]="low";self.fail("EFFORT_NOT_QUALIFIED","PRE_DISPATCH_REFUSED",q)
    def test_stop(self):
        self.a.stop=True;self.fail("AUTHORITY_DENIED","PRE_DISPATCH_REFUSED")
    def test_live_disabled(self):
        self.w.kind="live";self.fail("LIVE_NOT_ADMITTED","PRE_DISPATCH_REFUSED");self.assertEqual(self.w.gets,0)
    def test_quota(self):
        self.a.cap=1000;self.fail("AUTHORITY_DENIED","PRE_DISPATCH_REFUSED")
    def test_mark_error_unknown(self):
        self.a.mark_fail=True;self.fail("INTERNAL_FAILURE","UNKNOWN");self.assertEqual(self.w.posts,0)
    def test_settle_error_unknown(self):
        self.a.settle_fail=True;self.fail("INTERNAL_FAILURE","UNKNOWN");self.assertEqual(self.w.posts,1)
    def test_tool_history(self):
        self.w.fault="tool";r=self.send(tool_request());self.assertEqual(r["status"],"TOOL_REQUEST")
        h=r["private_tool_history"];self.assertNotIn("trace",repr(h))
        with self.assertRaises(TypeError):json.dumps(h)
        q=tool_request("case-2");q["messages"] += [h.message_for_trusted_consumer(),{"role":"user","content":[{"type":"tool_result","tool_use_id":"call-1","content":"fixture"}]}]
        q["input_bound"]=8192;q["history_sha256"]=P.sha(q["messages"][1:]);self.a.history=q["history_sha256"];self.w.fault=None
        self.assertEqual(self.send(q)["status"],"RECEIVED")
    def test_history_forged(self):
        q=tool_request();q["messages"] += [{"role":"assistant","content":[{"type":"thinking","thinking":"fabricated","signature":"fake-signature"}]},{"role":"user","content":[{"type":"tool_result","tool_use_id":"fake","content":"fixture"}]}];q["input_bound"]=8192;q["history_sha256"]=P.sha(q["messages"][1:]);self.fail("HISTORY_NOT_ADMITTED","PRE_DISPATCH_REFUSED",q);self.assertEqual(self.w.posts,0)
    def test_forbidden_tool(self):
        self.w.fault="forbidden";self.fail("PROVIDER_TOOL_DENIED","UNKNOWN",tool_request())
    def test_input_bound(self):
        q=request();q["input_bound"]=100;self.fail("LOCAL_INPUT_ESTIMATE_BOUND_NOT_PROVIDER_CAP","PRE_DISPATCH_REFUSED",q)
    def test_lease(self):
        with self.assertRaises(T.TransportError) as a:self.t.send(request(),deadline_monotonic=302.,cancelled=lambda:False)
        self.assertEqual(a.exception.code,"NATIVE_LEASE_LIMIT")
    def test_cancel_before(self):
        with self.assertRaises(T.TransportError) as a:self.t.send(request(),deadline_monotonic=200.,cancelled=lambda:True)
        self.assertEqual(a.exception.effect,"PRE_DISPATCH_REFUSED")
    def test_key_fd(self):
        p=pathlib.Path(self.tmp.name)/"mock-key";p.write_text("fixture-key-not-real");p.chmod(0o600)
        fd=os.open(p,os.O_RDONLY)
        try:
            self.assertEqual(T.key_from_fd(fd,T.hashlib.sha256(b"fixture-key-not-real").hexdigest()),"fixture-key-not-real")
            p.chmod(0o644)
            with self.assertRaises(P.Stop):T.key_from_fd(fd,T.hashlib.sha256(b"fixture-key-not-real").hexdigest())
        finally:os.close(fd)
    def test_native_concurrency(self):
        p=T.prepare(request("a"),200.);c=self.a.begin(p.meta)
        with self.assertRaises(P.Stop):self.a.begin(T.prepare(request("b"),200.).meta)
        self.a.abort(c,"fixture")
    def test_usage_missing_aux_strict(self):
        u=T.normalize_usage(usage())["usage"]["current_month"];del u["tts_sm"]
        with self.assertRaises(P.Stop):P.validate_usage(u)
        with self.assertRaises(P.Stop):P.reconcile({"month":"X","usage":u},{"month":"X","usage":u},{"input_tokens":13,"output_tokens":40})
    def test_cache_null_strict(self):
        self.w.fault="null_creation";self.fail("TOKEN_BOUNDS","UNKNOWN")
    def test_bool_index_strict(self):
        self.w.fault="bool_index";self.fail("DELTA_ORDER","UNKNOWN")
    def test_worker_deadline_and_nominal(self):
        p=pathlib.Path(self.tmp.name)/"mock_worker.py";p.write_text("import json,sys,time\nx=json.loads(sys.stdin.read())\nif x.get('slow'):time.sleep(2)\nprint(json.dumps({'ok':True,'value':{'mock':1}}))\n")
        h=T.hashlib.sha256(p.read_bytes()).hexdigest()
        self.assertEqual(bounded_worker.run_child(p,h,{},fds=(),deadline=time.monotonic()+2.,cancelled=lambda:False),{"mock":1})
        start=time.monotonic()
        with self.assertRaises(P.Stop) as a:bounded_worker.run_child(p,h,{"slow":True},fds=(),deadline=start+.15,cancelled=lambda:False)
        self.assertEqual(str(a.exception),"WORKER_WALL_OR_STOP");self.assertLess(time.monotonic()-start,1.)
        with self.assertRaises(P.Stop):bounded_worker.run_child(p,"0"*64,{},fds=(),deadline=time.monotonic()+2.,cancelled=lambda:False)
    def test_normalize_synthetic_canonical(self):
        d=P.get_usage(type("M",(),{"get":lambda _,p:T.normalize_usage(usage())})())
        self.assertEqual(d["usage"]["image"],"0.0");self.assertEqual(d["usage"]["chat_usage"][0]["input_tokens"],100);self.assertEqual(P.canon(d),P.canon(T.normalize_usage(d)))
if __name__=="__main__":unittest.main(verbosity=2)
