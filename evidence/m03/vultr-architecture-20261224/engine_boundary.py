"""Candidate-only strong-model boundary for the existing native chat queue.

No provider implementation, credentials, network imports, background loop or
activation CLI. The explicit test runtime is injected by the consumer. Persist
only metadata in control.db -- Hermes still owns conversation messages.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from decimal import Decimal
from dataclasses import dataclass
from datetime import datetime, timezone

VULTR = "vultr/claude-code/deepseek-v4.1-flash-1214:free"
CANONICAL = "deepseek-v4.1-flash-1214:free"
ROUTE = "https://api.vultrinference.com/v1/messages"
ABI = "jarvis.native.engine.v1"
CAP = 120_000
MAX_CALLS = 6
SHA = re.compile(r"^[0-9a-f]{64}$")
KEY = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
DENY = re.compile(r"(?is)-----BEGIN[^\n]*PRIVATE KEY|\b(?:sk-[a-zA-Z0-9]{12,}|AKIA[A-Z0-9]{16}|Bearer\s+[a-zA-Z0-9._~+/-]{12,})\b")
SCHEMA = """
CREATE TABLE IF NOT EXISTS engine_grants(
 tid TEXT PRIMARY KEY, cid TEXT NOT NULL, epoch INTEGER NOT NULL,
 question_sha TEXT NOT NULL, docs_sha TEXT NOT NULL, commit_sha TEXT,
 manifest TEXT NOT NULL, expires INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS engine_turns(
 tid TEXT PRIMARY KEY REFERENCES turns(tid), cid TEXT NOT NULL, epoch INTEGER NOT NULL,
 route TEXT NOT NULL, manifest_sha TEXT NOT NULL, state TEXT NOT NULL, reason TEXT
);
CREATE TABLE IF NOT EXISTS engine_accounts(
 scope TEXT PRIMARY KEY, usage_sha TEXT NOT NULL, quarantined INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS engine_effects(
 tid TEXT NOT NULL REFERENCES engine_turns(tid), ordinal INTEGER NOT NULL,
 attempt_id TEXT NOT NULL UNIQUE, day TEXT NOT NULL, cap INTEGER NOT NULL,
 request_sha TEXT NOT NULL, wire_sha TEXT, lease_generation INTEGER NOT NULL,
 account_scope TEXT NOT NULL, preflight TEXT, dispatch_at REAL, state TEXT NOT NULL,
 evidence TEXT, actual INTEGER, reason TEXT,
 PRIMARY KEY(tid,ordinal)
);
CREATE UNIQUE INDEX IF NOT EXISTS engine_provider_request
 ON engine_effects(json_extract(evidence,'$.provider_request_id'))
 WHERE evidence IS NOT NULL AND state='RECEIVED';
"""
class EngineRefusal(ValueError):
    pass
def need(test, code):
    if not test:
        raise EngineRefusal(code)
def canon(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def digest(obj):
    return hashlib.sha256(canon(obj).encode()).hexdigest()
def int_n(v):
    return type(v) is int and v >= 0
def strict_data(text):
    def pairs(xs):
        d={}
        for k,v in xs:
            need(k not in d,"DUPLICATE_JSON");d[k]=v
        return d
    def bad(_):raise EngineRefusal("NONFINITE_JSON")
    return json.loads(text,object_pairs_hook=pairs,parse_float=Decimal,parse_constant=bad)
def same_value(x,y):
    # Formatting-only canonicalization; no new fact/key/type or narrative output.
    if type(x) is bool or type(y) is bool:return type(x) is type(y) and x==y
    if type(x) in (int,Decimal) and type(y) in (int,Decimal):return x==y
    if type(x) is not type(y):return False
    if type(x) is dict:return x.keys()==y.keys() and all(same_value(x[k],y[k]) for k in x)
    if type(x) is list:return len(x)==len(y) and all(same_value(a,b) for a,b in zip(x,y))
    return x==y
def validate_projection(raw,derived,schema):
    need(type(raw) is str and type(derived) is str and derived.strip(),"EMPTY_VALIDATED_OUTPUT")
    need(raw==derived if schema is None else same_value(strict_data(raw),strict_data(derived)),"VALIDATOR_CONTENT_CHANGED")
    return {"raw_sha256":hashlib.sha256(raw.encode()).hexdigest(),
            "derived_sha256":hashlib.sha256(derived.encode()).hexdigest(),
            "response_schema_sha256":digest(schema),"transformation":"IDENTICAL_OR_JSON_CANONICAL_ONLY"}
def rowdict(row):
    return dict(row) if row is not None else None
def init(db):
    # Avoid executescript implicit commit inside the caller's native transaction.
    for stmt in SCHEMA.split(";"):
        if stmt.strip(): db.execute(stmt)
def selected(data):
    value=data.get("engine","light")
    need(value in ("light","strong") and type(value) is str,"ENGINE_CHOICE")
    return value
def route(db, tid):
    r=db.execute("SELECT * FROM engine_turns WHERE tid=?",(tid,)).fetchone()
    return rowdict(r)
def mode(db,tid):
    native=db.execute("SELECT engine_mode FROM turns WHERE tid=?",(tid,)).fetchone()
    b=route(db,tid)
    need(native is not None and native["engine_mode"] in ("light","strong"),"NATIVE_MODE_MISSING")
    need((native["engine_mode"]=="strong")==bool(b),"ROUTE_BINDING_LOST")
    return native["engine_mode"]
def manifest(messages, response_schema, max_tokens):
    need(type(messages) is list and 0<len(messages)<=64,"MESSAGES_SHAPE")
    for m in messages:
        # Native chat/P0 uses these exact role/content objects. No opaque
        # provider tools, images, thinking signatures or extra fields leave.
        need(type(m) is dict and set(m)=={"role","content"} and m["role"] in
             ("system","user","assistant") and type(m["content"]) is str,"DLP_MESSAGE_SHAPE")
        need(not DENY.search(m["content"]),"DLP_SECRET")
    need(int_n(max_tokens) and 1<=max_tokens<=900,"NATIVE_CAP")
    need(response_schema is None or type(response_schema) is dict,"SCHEMA_SHAPE")
    obj={"messages":messages,"response_schema":response_schema,"max_tokens":max_tokens}
    need(len(canon(obj).encode())<=64_000,"DLP_SIZE")
    return digest(obj)
def attest_initial_account(db,scope,usage_sha):
    # Fixture-only externally verified baseline insertion; never overwrite/rebase
    # a previous scope or unknown charge.
    need(type(scope) is str and SHA.fullmatch(scope) and type(usage_sha) is str and SHA.fullmatch(usage_sha),"ACCOUNT_BASELINE")
    db.execute("INSERT INTO engine_accounts VALUES (?,?,0)",(scope,usage_sha))
def approve(db, *, tid,cid,epoch,question_sha,docs_sha,commit_sha,request_shas,expires,account_scope):
    # No public HTTP endpoint calls this. The synthetic grant fixture names the
    # entire wire payload per call; owner provenance is an external prerequisite.
    need(KEY.fullmatch(tid) and KEY.fullmatch(cid) and int_n(epoch),"GRANT_ID")
    need(SHA.fullmatch(question_sha) and SHA.fullmatch(docs_sha),"GRANT_DIGEST")
    need(commit_sha is None or re.fullmatch(r"[0-9a-f]{40}",commit_sha),"GRANT_COMMIT")
    need(type(request_shas) is list and 1<=len(request_shas)<=MAX_CALLS and
         all(type(x) is str and SHA.fullmatch(x) for x in request_shas),"MANIFEST")
    need(type(expires) is int and expires>int(time.time()),"GRANT_EXPIRY")
    need(type(account_scope) is str and SHA.fullmatch(account_scope),"ACCOUNT_SCOPE")
    m={"abi":ABI,"route":ROUTE,"class":"SYNTHETIC_EXACT_ONLY","calls":request_shas,"account_scope":account_scope}
    db.execute("INSERT INTO engine_grants(tid,cid,epoch,question_sha,docs_sha,commit_sha,manifest,expires) VALUES (?,?,?,?,?,?,?,?)",
               (tid,cid,epoch,question_sha,docs_sha,commit_sha,canon(m),expires))
def grant(db, row):
    g=db.execute("SELECT * FROM engine_grants WHERE tid=?",(row["tid"],)).fetchone()
    need(g is not None and not g["revoked"] and g["expires"]>int(time.time()),"GRANT_MISSING_OR_EXPIRED")
    need((g["cid"],g["epoch"],g["question_sha"],g["docs_sha"],g["commit_sha"])==
         (row["cid"],row["epoch"],digest(row["question"]),digest(json.loads(row["docs"])),row["mission_commit"]),"GRANT_SCOPE_CHANGED")
    m=json.loads(g["manifest"])
    need(m["abi"]==ABI and m["class"]=="SYNTHETIC_EXACT_ONLY" and m["route"]==ROUTE,"GRANT_ROUTE")
    return m
def bind(db,tid):
    row=db.execute("SELECT * FROM turns WHERE tid=?",(tid,)).fetchone()
    m=grant(db,row)
    db.execute("INSERT INTO engine_turns VALUES (?,?,?,?,?,'QUEUED',NULL)",(tid,row["cid"],row["epoch"],ROUTE,digest(m)))
def available(db,row,runtime):
    if mode(db,row["tid"])=="light":return True
    if runtime is None:return False
    try:
        g=grant(db,row)
        b=route(db,row["tid"])
        need(b["state"]=="QUEUED" and b["manifest_sha"]==digest(g),"ROUTE_CHANGED")
        need(db.execute("SELECT 1 FROM engine_effects WHERE state IN ('SENT','UNKNOWN') LIMIT 1").fetchone() is None,"UNRECONCILED_EFFECT")
        need(g.get("account_scope")==runtime.account_scope,"ACCOUNT_SCOPE")
        a=db.execute("SELECT * FROM engine_accounts WHERE scope=?",(runtime.account_scope,)).fetchone()
        need(a is not None and not a["quarantined"],"ACCOUNT_BASELINE")
        return runtime.ready()
    except (EngineRefusal,ValueError,TypeError):
        return False

class Authority:
    """One native effect authority, injected into the isolated transport."""
    def __init__(self,chat,row,lease,*,native_sha,cap,deadline,account_scope,input_bound):
        self.chat,self.row,self.lease=chat,row,lease
        self.tid=row["tid"]
        self.generation=0 if lease is None else lease["generation"]
        self.native_sha,self.cap,self.deadline=native_sha,cap,deadline
        self.account_scope,self.input_bound=account_scope,input_bound
        self.project=row["mission_project"] or "local-conversation"
        with chat.tx() as db:
            prior=db.execute("SELECT * FROM engine_effects WHERE tid=? ORDER BY ordinal",(self.tid,)).fetchall()
            need(all(r["state"]=="RECEIVED" for r in prior),"NO_REPLAY")
            self.ordinal=len(prior)+1
        self.attempt_id=digest([ABI,self.tid,row["epoch"],self.generation,self.ordinal,native_sha])
        self.claim=None
        self.expected_wire_sha=None
    def _active(self,db):
        self.chat.active(db,self.row)
        p=self.chat.policy(db)
        self.chat.require_question_read(db,p,self.row["question"])
        self.chat.need(self.chat.thread_readable(db,p,self.row["cid"]))
        m=grant(db,self.row)
        b=route(db,self.tid)
        need(b and b["manifest_sha"]==digest(m) and b["state"] in ("QUEUED","RUNNING"),"ROUTE_NOT_ACTIVE")
        need(m.get("account_scope")==self.account_scope,"ACCOUNT_SCOPE")
        a=db.execute("SELECT * FROM engine_accounts WHERE scope=?",(self.account_scope,)).fetchone()
        need(a is not None and not a["quarantined"],"ACCOUNT_BASELINE")
        return m
    def _fence(self):
        need(time.monotonic()<self.deadline,"ENGINE_DEADLINE")
        if self.lease is not None:
            self.chat.p0_missions.assert_commit_window(self.lease)
            with self.chat.p0_missions.open_store(self.chat.HOME) as store:
                need(store._active(self.lease,time.time()),"NATIVE_LEASE_EXPIRED")
    def _effect(self,db,claim,states):
        need(type(claim) is dict and claim==self.claim,"CLAIM_FENCED")
        r=db.execute("SELECT * FROM engine_effects WHERE tid=? AND ordinal=?",(self.tid,self.ordinal)).fetchone()
        need(r and r["attempt_id"]==self.attempt_id and r["request_sha"]==self.native_sha
             and r["wire_sha"]==claim["payload_sha256"] and r["lease_generation"]==self.generation
             and r["state"] in states,"CLAIM_FENCED")
        return r
    def _live(self,db,claim,states):
        m=self._active(db)
        self._fence()
        r=self._effect(db,claim,states)
        need(m["calls"][self.ordinal-1]==self.native_sha,"DLP_MANIFEST_CHANGED")
        return r
    def begin(self,meta):
        need(type(meta) is dict and self.claim is None,"DUPLICATE_BEGIN")
        h=meta.get("payload_sha256")
        need(type(h) is str and SHA.fullmatch(h) and h==self.expected_wire_sha,"WIRE_DIGEST")
        need(meta.get("attempt_id")==self.attempt_id and meta.get("project")==self.project and
             meta.get("lease_generation")==self.generation and type(meta.get("lease_generation")) is int and
             meta.get("deadline_monotonic")==self.deadline and meta.get("route")==ROUTE and
             meta.get("model_request")==VULTR and meta.get("output_cap")==self.cap and
             meta.get("input_bound")==self.input_bound and type(meta.get("money_micros")) is int and
             meta.get("money_micros")==0 and meta.get("egress_class")=="SYNTHETIC" and
             meta.get("provider_account_scope")==self.account_scope and
             meta.get("tool_schemas_sha256")==hashlib.sha256(b"{}").hexdigest(),"TRANSPORT_SCOPE_MISMATCH")
        with self.chat.tx() as db:
            m=self._active(db)
            self._fence()
            need(db.execute("SELECT 1 FROM engine_effects WHERE state IN ('RESERVED','SENT','UNKNOWN') LIMIT 1").fetchone() is None,"UNRECONCILED_EFFECT")
            prior=db.execute("SELECT * FROM engine_effects WHERE tid=? ORDER BY ordinal",(self.tid,)).fetchall()
            n=self.ordinal
            need(len(prior)+1==n and all(r["state"]=="RECEIVED" for r in prior),"NO_REPLAY")
            need(n<=len(m["calls"]) and n<=MAX_CALLS and m["calls"][n-1]==self.native_sha,"DLP_NOT_APPROVED")
            day=datetime.now(timezone.utc).date().isoformat()
            reserved=db.execute("""SELECT coalesce(sum(CASE WHEN state='RECEIVED' THEN actual
                     ELSE cap END),0) FROM engine_effects WHERE day=? AND state!='ABORTED'""",(day,)).fetchone()[0]
            need(reserved+self.cap<=CAP,"OUTPUT_DAILY_CAP")
            db.execute("INSERT INTO engine_effects VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL,'RESERVED',NULL,NULL,NULL)",
                       (self.tid,n,self.attempt_id,day,self.cap,self.native_sha,h,self.generation,self.account_scope))
            db.execute("UPDATE engine_turns SET state='RUNNING' WHERE tid=?",(self.tid,))
        self.claim={"claim_id":digest([self.attempt_id,h]),"attempt_id":self.attempt_id,"payload_sha256":h}
        return dict(self.claim)
    def bind_preflight(self,claim,facts):
        try:
            need(type(facts) is dict and facts.get("canonical_model")=="deepseek-v4.1-flash-1214:free"
                 and facts.get("expected_cost_usd")=="0","PREFLIGHT_SKU")
            for f in ("catalog_sha256","usage_pre_sha256"):
                need(type(facts.get(f)) is str and SHA.fullmatch(facts[f]),"PREFLIGHT_DIGEST")
            with self.chat.tx() as db:
                z=self._live(db,claim,("RESERVED",))
                a=db.execute("SELECT * FROM engine_accounts WHERE scope=?",(self.account_scope,)).fetchone()
                need(z["preflight"] is None,"PREFLIGHT_ALREADY_BOUND")
                if a["usage_sha"]!=facts["usage_pre_sha256"]:
                    db.execute("UPDATE engine_accounts SET quarantined=1 WHERE scope=?",(self.account_scope,))
                    return False
                db.execute("UPDATE engine_effects SET preflight=? WHERE tid=? AND ordinal=?",(canon(facts),self.tid,self.ordinal))
            return True
        except Exception:return False
    def history_permitted(self,claim,history_sha256):
        return False  # no provider tools or history handles in this native lane
    def live_permitted(self,meta):
        return False  # this candidate never grants real external access
    def mark_dispatch(self,claim,payload_sha256):
        need(payload_sha256==claim.get("payload_sha256"),"WIRE_CHANGED")
        with self.chat.tx() as db:
            z=self._live(db,claim,("RESERVED",))
            need(z["preflight"] is not None,"PREFLIGHT_NOT_BOUND")
            wall=time.time()
            times=db.execute("SELECT dispatch_at FROM engine_effects WHERE account_scope=? AND dispatch_at IS NOT NULL AND dispatch_at>=?",(self.account_scope,wall-60)).fetchall()
            need(all(v[0]<=wall for v in times) and len(times)<30,"REQUEST_RATE_LIMIT")
            db.execute("UPDATE engine_effects SET state='SENT',dispatch_at=? WHERE tid=? AND ordinal=?",(wall,self.tid,self.ordinal))
    def check(self,claim):
        try:
            with self.chat.tx() as db:self._live(db,claim,("RESERVED","SENT"))
            return True
        except Exception:return False
    def cancelled(self):
        try:
            with self.chat.tx() as db:
                if self.claim is None: self._active(db);self._fence()
                else: self._live(db,self.claim,("RESERVED","SENT"))
            return False
        except Exception:return True
    def settle(self,claim,proof):
        need(type(proof) is dict and proof.get("status") in ("RECEIVED","TRUNCATED","TOOL_REQUEST"),"TRANSPORT_UNCERTAIN")
        need(proof.get("model_returned") in (VULTR,CANONICAL) and proof.get("route")==ROUTE and
             proof.get("model_evidence")=="fixture_only" and
             type(proof.get("provider_request_id")) is str and KEY.fullmatch(proof["provider_request_id"]),"WRONG_IDENTITY")
        for field in ("catalog_sha256","response_sha256","usage_pre_sha256","usage_post_sha256","content_sha256"):
            need(type(proof.get(field)) is str and SHA.fullmatch(proof[field]),"PROOF_DIGEST")
        usage=proof.get("usage")
        need(type(usage) is dict,"MISSING_RECEIPT")
        p,o,t,h=(usage.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens","cached_input_tokens"))
        need(all(int_n(x) for x in (p,o,t,h)) and p<=self.input_bound and 0<o<=self.cap and t==p+o and h<=p,"USAGE_MISMATCH")
        need(proof.get("schema")=="jarvis.vultr.receipt.v1" and proof.get("project")==self.project and
             type(proof.get("lease_generation")) is int and proof["lease_generation"]==self.generation and
             proof.get("billing_status")=="CONTRACT_PRICE_ZERO_ACTUAL_INVOICE_PENDING" and
             proof.get("attempt_id")==self.attempt_id and proof.get("request_sha256")==claim.get("payload_sha256")
             and proof.get("reconciled") is True and proof.get("expected_cost_usd")=="0"
             and "actual_cost_usd" in proof and proof["actual_cost_usd"] in (None,"0"),"ZERO_ROUTE_NOT_PROVEN")
        # No raw prompt, response body, thinking/secret persisted here.
        e={k:proof[k] for k in ("model_returned","route","model_evidence","provider_request_id","catalog_sha256",
                                "response_sha256","usage_pre_sha256","usage_post_sha256","content_sha256","expected_cost_usd",
                                "actual_cost_usd","status","attempt_id","request_sha256")}
        e["usage"]={k:usage[k] for k in ("prompt_tokens","completion_tokens","total_tokens","cached_input_tokens")}
        with self.chat.tx() as db:
            # Reconcile a verified provider receipt even if STOP/deadline occurred;
            # never authorize publication on its basis. Caller rechecks active.
            z=self._effect(db,claim,("SENT",))
            pre=json.loads(z["preflight"])
            need(pre["catalog_sha256"]==proof["catalog_sha256"] and pre["usage_pre_sha256"]==proof["usage_pre_sha256"],"PREFLIGHT_RECEIPT_MISMATCH")
            a=db.execute("SELECT * FROM engine_accounts WHERE scope=?",(self.account_scope,)).fetchone()
            need(a and a["usage_sha"]==proof["usage_pre_sha256"],"ACCOUNT_RECONCILIATION")
            db.execute("UPDATE engine_effects SET state='RECEIVED',actual=?,evidence=? WHERE tid=? AND ordinal=?",(o,canon(e),self.tid,self.ordinal))
            db.execute("UPDATE engine_accounts SET usage_sha=? WHERE scope=?",(proof["usage_post_sha256"],self.account_scope))
    def _close(self,claim,reason,from_state,to_state):
        with self.chat.tx() as db:
            self._effect(db,claim,(from_state,))
            db.execute("UPDATE engine_effects SET state=?,reason=? WHERE tid=? AND ordinal=?",(to_state,"ENGINE_REFUSAL",self.tid,self.ordinal))
            if to_state=="UNKNOWN":db.execute("UPDATE engine_accounts SET quarantined=1 WHERE scope=?",(self.account_scope,))
    def abort(self,claim,reason):
        self._close(claim,reason,"RESERVED","ABORTED")
    def unknown(self,claim,reason):
        self._close(claim,reason,"SENT","UNKNOWN")
    def fail(self):
        # Idempotent preservation of the earliest known provider effect.
        with self.chat.tx() as db:
            if self.claim is not None:
                db.execute("UPDATE engine_accounts SET quarantined=1 WHERE scope=? AND EXISTS(SELECT 1 FROM engine_effects WHERE tid=? AND ordinal=? AND state IN ('SENT','UNKNOWN'))",(self.account_scope,self.tid,self.ordinal))
                db.execute("UPDATE engine_effects SET state=CASE state WHEN 'RESERVED' THEN 'ABORTED' ELSE 'UNKNOWN' END,reason='ENGINE_REFUSAL' WHERE tid=? AND ordinal=? AND state IN ('RESERVED','SENT')",(self.tid,self.ordinal))
            db.execute("UPDATE engine_turns SET state='REFUSED',reason='ENGINE_REFUSAL' WHERE tid=? AND state!='COMPLETE'",(self.tid,))
    def validated(self,projection):
        with self.chat.tx() as db:
            self._active(db)
            self._fence()
            r=self._effect(db,self.claim,("RECEIVED",))
            e=json.loads(r["evidence"])
            need("validation" not in e and e["content_sha256"]==projection["raw_sha256"],"VALIDATION_RECEIPT_BINDING")
            e["validation"]=projection
            db.execute("UPDATE engine_effects SET evidence=? WHERE tid=? AND ordinal=?",(canon(e),self.tid,self.ordinal))
    def received(self):
        with self.chat.tx() as db:
            self._active(db)
            self._fence()
            e=self._effect(db,self.claim,("RECEIVED",))
            return json.loads(e["evidence"])
class Runtime:
    """Injection-only architecture boundary; sender and schema validator are injected."""
    def __init__(self,sender_factory,validator,account_scope,wire_preparer,readiness=lambda:True):
        need(type(account_scope) is str and SHA.fullmatch(account_scope),"ACCOUNT_SCOPE")
        self.sender_factory,self.validator,self.account_scope,self.readiness,self.wire_preparer=sender_factory,validator,account_scope,readiness,wire_preparer
    def ready(self):
        return self.readiness() is True
    def generator(self,chat,row,lease):
        deadline=time.monotonic()+300.
        def generate(messages,*,response_schema=None,max_tokens=None):
            cap=max_tokens if max_tokens is not None else (160 if response_schema else 900)
            bound=deadline
            if lease is not None:
                d=chat.p0_missions.REQUEST_DEADLINE.get()
                need(type(d) in (float,int),"P0_DEADLINE_UNAVAILABLE")
                bound=min(bound,d)
            native_sha=manifest(messages,response_schema,cap)
            # Bound on byte-counted payload plus schema/protocol overhead; the
            # transport supplies its own stricter validation before dispatch.
            input_bound=len(canon({"messages":messages,"response_schema":response_schema}).encode())+2048
            auth=Authority(chat,row,lease,native_sha=native_sha,cap=cap,deadline=bound,
                           account_scope=self.account_scope,input_bound=input_bound)
            try:
                req={"attempt_id":auth.attempt_id,"project":auth.project,"lease_generation":auth.generation,
                     "messages":messages,"max_tokens":cap,"effort":"high","input_bound":input_bound,
                     "egress_class":"SYNTHETIC","provider_account_scope":self.account_scope}
                # Schema is part of the native DLP hash; no unsupported provider
                # structured format or tool authority is enabled. Native P0
                # already embeds the schema expectations in its messages.
                with chat.tx() as db:
                    m=auth._active(db)
                    need(auth.ordinal<=len(m["calls"]) and m["calls"][auth.ordinal-1]==native_sha,"DLP_NOT_APPROVED")
                # Reuse the exact deterministic transport preparation, without
                # wire calls, to freeze the material body SHA before begin().
                prepared=self.wire_preparer(req,bound)
                h=prepared.meta["payload_sha256"]
                need(type(h) is str and SHA.fullmatch(h),"WIRE_PREPARE_DIGEST")
                auth.expected_wire_sha=h
                sender=self.sender_factory(auth)
                result=sender(req,deadline_monotonic=bound,cancelled=auth.cancelled)
                e=auth.received()
                need(type(result) is dict and result.get("status")=="RECEIVED" and e["status"]=="RECEIVED","INCOMPLETE_OUTPUT")
                answer=result.get("content")
                ident=result.get("identity")
                need(type(answer) is str and answer.strip() and type(ident) is dict and
                     ident.get("model")==e["model_returned"] and ident.get("provider")=="vultr" and ident.get("model_evidence")=="fixture_only" and
                     hashlib.sha256(answer.encode()).hexdigest()==e["content_sha256"],"EMPTY_OR_UNVERIFIED_OUTPUT")
                validated=self.validator(answer,response_schema)
                validation=validate_projection(answer,validated,response_schema)
                auth.validated(validation)
                return validated,dict(e["usage"]),{"model":e["model_returned"],"model_evidence":e["model_evidence"],
                        "provider":"vultr","route":ROUTE,"provider_request_id":e["provider_request_id"]}
            except BaseException:
                # A crash leaves RESERVED/SENT evidence if the process cannot run
                # this handler; native recover() quarantines it without replay.
                auth.fail()
                raise
        return generate
def recover(db):
    db.execute("""UPDATE engine_accounts SET quarantined=1 WHERE scope IN
      (SELECT account_scope FROM engine_effects WHERE state IN ('SENT','UNKNOWN') AND tid IN
      (SELECT tid FROM turns WHERE status IN ('unknown','stopped','running')))""")
    db.execute("""UPDATE engine_effects SET state=CASE state WHEN 'RESERVED' THEN 'ABORTED' ELSE 'UNKNOWN' END,
      reason='RECOVER_NO_REPLAY' WHERE state IN ('RESERVED','SENT') AND tid IN
      (SELECT tid FROM turns WHERE status IN ('unknown','stopped','running'))""")
    db.execute("""UPDATE engine_turns SET state='REFUSED',reason=coalesce(reason,'RECOVER_NO_REPLAY') WHERE
      state IN ('RUNNING','QUEUED','COMPLETE') AND tid IN (SELECT tid FROM turns WHERE status IN ('unknown','stopped','running'))""")
def projection(db,tid):
    b=route(db,tid)
    if not b:return None
    effects=[]
    for r in db.execute("SELECT * FROM engine_effects WHERE tid=? ORDER BY ordinal",(tid,)):
        effects.append({"ordinal":r["ordinal"],"attempt_id":r["attempt_id"],"request_sha256":r["request_sha"],"wire_sha256":r["wire_sha"],
                        "generation":r["lease_generation"],"cap":r["cap"],"state":r["state"],
                        "evidence":json.loads(r["evidence"]) if r["evidence"] else None})
    return {"abi":ABI,"route":b["route"],"manifest_sha256":b["manifest_sha"],"state":b["state"],
            "effects":effects,"reason":b["reason"],"fallback":False}
def complete(db,tid,identity,usage):
    p=projection(db,tid)
    if p is None:return None
    effects=p["effects"]
    need(all(x["state"]=="RECEIVED" and x["evidence"] and x["evidence"]["status"]=="RECEIVED" and x["evidence"].get("validation") for x in effects),"ENGINE_EFFECT_NOT_RECONCILED")
    n=identity.get("model_calls",0)
    need(type(n) is int and n==len(effects),"MODEL_CALL_COUNT")
    need(p["state"]==("RUNNING" if n else "QUEUED"),"ENGINE_FINAL_STATE")
    if n:
        need(identity.get("model") in (VULTR,CANONICAL) and
             identity.get("model")==effects[-1]["evidence"]["model_returned"],"MODEL_IDENTITY_ON_FINAL")
        for key in ("prompt_tokens","completion_tokens","total_tokens"):
            need(usage.get(key)==sum(x["evidence"]["usage"][key] for x in effects),"AGGREGATE_USAGE_MISMATCH")
    db.execute("UPDATE engine_turns SET state='COMPLETE',reason=NULL WHERE tid=?",(tid,))
    return projection(db,tid)
def verify(db,tid,receipt):
    m=mode(db,tid)
    p=projection(db,tid)
    if p is None:
        need(m=="light" and "engine" not in receipt,"ENGINE_RECEIPT_WITHOUT_BINDING")
        return
    need(p["state"]=="COMPLETE" and p==receipt.get("engine"),"ENGINE_RECEIPT_MISMATCH")

