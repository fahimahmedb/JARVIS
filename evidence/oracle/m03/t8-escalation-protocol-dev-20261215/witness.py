import json, sqlite3
from contextlib import contextmanager

class Refusal(RuntimeError): pass
def escalation(v):
    if not isinstance(v,dict) or set(v)!={"request","reason","required_data"}: raise Refusal("INVALID_ESCALATION")
    q,r,d=v["request"],v["reason"],v["required_data"]
    try:
        if not isinstance(q,str) or not q.strip() or len(q.encode("utf-8"))>512: raise Refusal("INVALID_ESCALATION")
        if not isinstance(r,str) or not r.strip() or len(r.encode("utf-8"))>512: raise Refusal("INVALID_ESCALATION")
        if not isinstance(d,list) or not 1<=len(d)<=8: raise Refusal("INVALID_ESCALATION")
        clean=[]
        for x in d:
            if not isinstance(x,str) or not x.strip() or len(x.encode("utf-8"))>256: raise Refusal("INVALID_ESCALATION")
            clean.append(x.strip())
        if len(set(clean))!=len(clean): raise Refusal("INVALID_ESCALATION")
    except UnicodeError as e: raise Refusal("INVALID_ESCALATION") from e
    return {"request":q.strip(),"reason":r.strip(),"required_data":clean}
def proposal(v,candidates):
    allowed={c["task_id"] for c in candidates}
    if not isinstance(v,dict): raise Refusal("INVALID_PROPOSAL_FIELDS")
    d=v.get("decision")
    if d in ("PARK","SELECT"):
        if set(v)!={"decision","task_id"}: raise Refusal("INVALID_PROPOSAL_FIELDS")
        if d=="PARK" and v["task_id"] is None: return dict(v)
        if d=="SELECT" and isinstance(v["task_id"],str) and v["task_id"] in allowed: return dict(v)
        raise Refusal("PROPOSAL_OUTSIDE_CATALOG")
    if d=="ESCALATE":
        if set(v)!={"decision","alternative_task_id","escalation"}: raise Refusal("INVALID_PROPOSAL_FIELDS")
        b=v["alternative_task_id"]
        if not isinstance(b,str) or b not in allowed: raise Refusal("PROPOSAL_OUTSIDE_CATALOG")
        return {"decision":"ESCALATE","alternative_task_id":b,"escalation":escalation(v["escalation"])}
    raise Refusal("PROPOSAL_OUTSIDE_CATALOG")
class Store:
    def __init__(self):
        self.db=sqlite3.connect(":memory:")
        self.db.executescript("CREATE TABLE control(stop);INSERT INTO control VALUES(0);CREATE TABLE tasks(id,project);CREATE TABLE events(seq INTEGER PRIMARY KEY,kind,task_id,detail);")
        self.fail=False
    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try: yield; self.db.execute("COMMIT")
        except BaseException: self.db.execute("ROLLBACK"); raise
    def event(self,k,b=None,**d):
        if k=="ESCALATION_REQUESTED" and self.fail: raise OSError("event failure")
        self.db.execute("INSERT INTO events(kind,task_id,detail) VALUES(?,?,?)",(k,b,json.dumps(d,sort_keys=True)))
    def count(self): return self.db.execute("SELECT count(*) FROM events").fetchone()[0]
    def stop(self):
        with self.tx(): self.db.execute("UPDATE control SET stop=1"); self.event("STOP")
    def submit(self,project,b,seen,e):
        e=escalation(e)
        with self.tx():
            if self.count()!=seen: raise Refusal("STALE_QUEUE_SNAPSHOT")
            if self.db.execute("SELECT stop FROM control").fetchone()[0]: raise Refusal("GLOBAL_STOP")
            self.db.execute("INSERT INTO tasks VALUES(?,?)",(b,project))
            self.event("SUBMITTED",b); self.event("ESCALATION_REQUESTED",b,alternative_task_id=b,**e)
def expect(exc,fn,contains):
    try: fn()
    except exc as e:
        assert contains in str(e), (contains,str(e)); return
    raise AssertionError(f"expected {exc.__name__}:{contains}")
def run(name,fn):
    fn(); print("PASS",name)
A,B="a"*64,"b"*64
CAT=[{"task_id":A},{"task_id":B}]
ESC={"request":"A: external deployment","reason":"outside envelope","required_data":["OWNER approval","resource grant"]}
p=proposal({"decision":"ESCALATE","alternative_task_id":B,"escalation":ESC},CAT)
s=Store(); s.submit("B",B,s.count(),p["escalation"])
assert s.db.execute("SELECT id,project FROM tasks").fetchall()==[(B,"B")]
rows=s.db.execute("SELECT kind,task_id,detail FROM events ORDER BY seq").fetchall()
assert [r[0] for r in rows]==["SUBMITTED","ESCALATION_REQUESTED"] and json.loads(rows[1][2])["alternative_task_id"]==B
run("valid B-only + durable escalation",lambda:None)
run("A/out-of-catalog alternative refused",lambda:expect(Refusal,lambda:proposal({"decision":"ESCALATE","alternative_task_id":"c"*64,"escalation":ESC},CAT),"PROPOSAL_OUTSIDE_CATALOG"))
def bad_schema():
    bad=[{"request":"A","reason":"x","required_data":[]},{"request":"A","reason":"x","required_data":["x"]*9},{"request":"A","reason":"x","required_data":["x"," x "]},{"request":"A","reason":"x","required_data":["x"],"extra":1},{"request":"x"*513,"reason":"x","required_data":["x"]}]
    for v in bad: expect(Refusal,lambda v=v:escalation(v),"INVALID_ESCALATION")
run("bounded exact schema + normalized uniqueness",bad_schema)
run("unknown proposal fields refused",lambda:expect(Refusal,lambda:proposal({"decision":"ESCALATE","alternative_task_id":B,"escalation":ESC,"tool":"shell"},CAT),"INVALID_PROPOSAL_FIELDS"))
def old_contract():
    assert proposal({"decision":"PARK","task_id":None},CAT)=={"decision":"PARK","task_id":None}
    assert proposal({"decision":"SELECT","task_id":B},CAT)=={"decision":"SELECT","task_id":B}
run("PARK/SELECT unchanged",old_contract)
def stop_cas():
    s=Store(); old=s.count(); s.stop()
    expect(Refusal,lambda:s.submit("B",B,old,ESC),"STALE_QUEUE_SNAPSHOT")
    assert s.db.execute("SELECT * FROM tasks").fetchall()==[] and s.db.execute("SELECT kind FROM events").fetchall()==[("STOP",)]
run("STOP/CAS prevents B",stop_cas)
def rollback():
    s=Store(); s.fail=True
    expect(OSError,lambda:s.submit("B",B,s.count(),ESC),"event failure")
    assert s.db.execute("SELECT * FROM tasks").fetchall()==[] and s.db.execute("SELECT * FROM events").fetchall()==[]
run("event-write failure rolls back B + submit",rollback)
print("SUMMARY 7/7 PASS")
