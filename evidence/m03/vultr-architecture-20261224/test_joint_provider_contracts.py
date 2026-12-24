"""Cross-component recipe: actual isolated M01 protocol and M02 validator,
native M03 chat/Store/Hermes, all response bytes synthetic (FixtureWire only).
"""
import contextlib, io, json, secrets, time, unittest
from unittest.mock import patch
import chat
import engine_boundary as e
import p0_missions as pm
import test_p0_missions as pf
import quality_contracts as qc
import vultr_transport as vt
import vultr_protocol as vp
import test_vultr_transport as vf

def baseline(w):
    return vp.sha(vp.get_usage(type("Meta",(),{"get":lambda _,p:vt.normalize_usage(vf.usage(w.i,w.o))})()))

class StepWire(vf.FixtureWire):
    def __init__(self, content):
        super().__init__()
        self.content=content
    def stream(self,payload,*,deadline,cancelled):
        assert self.kind=="fixture" and payload["model"]==vp.ALIAS
        assert not cancelled()
        self.posts+=1
        data=vf.lines()
        modified=[]
        for x in data:
            if x.startswith(b"data: "):
                obj=json.loads(x[6:])
                if obj.get("type")=="content_block_delta" and obj["delta"].get("type")=="text_delta":
                    obj["delta"]["text"]=self.content
                    x=("data: "+vp.canon(obj)).encode()
            modified.append(x)
        r=vp.parse_sse(modified,payload["max_tokens"])
        r["id"]="step-fixture-"+str(self.posts);self.i+=r["input_tokens"];self.o+=r["output_tokens"]
        return r

class Joint(unittest.TestCase):
    setUp=pf.P0MissionsTests.setUp
    _cleanup_chat=pf.P0MissionsTests._cleanup_chat
    def token(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):chat.admin("pair")
        with chat.tx() as db:return chat.login(db,buf.getvalue().strip())
    def start(self,w):
        old=chat.ENGINE_RUNTIME
        self.addCleanup(setattr,chat,"ENGINE_RUNTIME",old)
        self.wire=w;self.scope=e.digest("joint-fixture-account")
        chat.ENGINE_RUNTIME=e.Runtime(lambda auth:vt.Transport(auth,w).send,qc.validate,self.scope,vt.prepare)
        with chat.tx() as db:e.attest_initial_account(db,self.scope,baseline(w))
    def data(self,q,engine):
        return dict(cid=secrets.token_hex(16),tid=secrets.token_hex(16),question=q,docs=[],engine=engine)
    def admit(self,d,*,payload_shas=None,commit=None):
        token=self.token()
        with chat.tx() as db:
            p=chat.authorize(db,token)
            if payload_shas is not None:
                e.approve(db,tid=d["tid"],cid=d["cid"],epoch=p["epoch"],question_sha=e.digest(d["question"]),
                    docs_sha=e.digest([]),commit_sha=commit,request_shas=payload_shas,expires=int(time.time())+600,
                    account_scope=self.scope)
            chat.submit(db,p,d)
            db.execute("DELETE FROM clients WHERE hash=?",(chat.sha(token),))
    def read(self,d):
        token=self.token()
        with chat.tx() as db:return chat.display(db,chat.authorize(db,token),d["cid"])["turns"][-1]
    def manifest(self,d):
        with chat.tx() as db:
            row=dict(d,epoch=chat.policy(db)["epoch"],docs=chat.canonical([]),mission_commit=None)
            return e.manifest(chat.build(row),None,900)
    def test_exact_native_ordinary_wire_schema_and_readback(self):
        self.start(vf.FixtureWire());d=self.data("Fixture de calcul seulement","strong")
        self.admit(d,payload_shas=[self.manifest(d)])
        self.assertTrue(chat.process(check_model=True));first=self.read(d)
        self.assertEqual(first["status"],"done");self.assertEqual(first["answer"],'{"resultat":300}')
        self.assertEqual(first["receipt"]["model"],vp.CANON)
        self.assertEqual(first["receipt"]["model_evidence"],"fixture_only")
        self.assertEqual(first["receipt"]["usage"]["prompt_tokens"],13)
        self.assertEqual(first["receipt"]["usage"]["completion_tokens"],40)
        self.assertEqual(self.wire.posts,1);self.assertEqual(self.wire.gets,6)
        chat.recover();self.admit(d);self.assertFalse(chat.process())
        self.assertEqual(self.read(d),first);self.assertEqual(self.wire.posts,1)
    def test_price_anomaly_never_posts_and_qwen_not_substituted(self):
        self.start(vf.FixtureWire("price"));d=self.data("Fixture de prix seulement","strong")
        self.admit(d,payload_shas=[self.manifest(d)])
        with patch.object(chat,"generate",side_effect=AssertionError("no substitution")):
            self.assertTrue(chat.process())
        self.assertEqual(self.read(d)["status"],"unknown")
        self.assertEqual(self.wire.posts,0)
    def test_native_p0_lease_receipt_and_model_validator(self):
        # Obtain exact synthetic P0 prompt without external effect; same commit
        # and question, different tid. Real P0 runs against synthetic Git only.
        q="/mission jarvis Quel est le constat ?"
        captures=[]
        reply=pf._step_json("abstain",reason="Aucune pièce décisive")
        def local(messages,**kwargs):
            captures.append(e.manifest(messages,kwargs.get("response_schema"),kwargs.get("max_tokens") or 160))
            return reply,{"prompt_tokens":12,"completion_tokens":9,"total_tokens":21},chat.model_record(True,chat.MODEL)
        chat.generate=local
        light=self.data(q,"light");self.admit(light);self.assertTrue(chat.process())
        self.assertEqual(self.read(light)["status"],"done")
        self.assertEqual(len(captures),1)
        self.start(StepWire(reply));strong=self.data(q,"strong")
        self.admit(strong,payload_shas=captures,commit=self.commit_a)
        with patch.object(chat,"generate",side_effect=AssertionError("no substitution")):
            self.assertTrue(chat.process(check_model=True))
        ans=self.read(strong)
        self.assertEqual(ans["status"],"done");r=ans["receipt"]
        self.assertEqual(r["model"],vp.CANON);self.assertEqual(r["model_calls"],1)
        self.assertEqual(r["mission_commit"],self.commit_a);self.assertEqual(r["engine"]["effects"][0]["generation"],1)
        self.assertEqual(r["engine"]["effects"][0]["evidence"]["usage"]["completion_tokens"],40)
        self.assertEqual(self.wire.posts,1)
        chat.recover();self.admit(strong);self.assertFalse(chat.process());self.assertEqual(self.read(strong),ans)
    def test_native_p0_formal_refusal_preserves_provider_usage(self):
        q="/mission jarvis Quel est le constat ?";capt=[]
        def local(messages,**kwargs):
            capt.append(e.manifest(messages,kwargs.get("response_schema"),kwargs.get("max_tokens") or 160))
            return pf._step_json("abstain",reason="Aucune pièce"),{},chat.model_record(True,chat.MODEL)
        chat.generate=local
        light=self.data(q,"light");self.admit(light);self.assertTrue(chat.process())
        self.start(vf.FixtureWire());strong=self.data(q,"strong")
        self.admit(strong,payload_shas=capt,commit=self.commit_a);self.assertTrue(chat.process())
        self.assertEqual(self.read(strong)["status"],"unknown");self.assertEqual(self.wire.posts,1)
        with chat.tx() as db:
            effect=db.execute("SELECT state,actual FROM engine_effects WHERE tid=?",(strong["tid"],)).fetchone()
            self.assertEqual(tuple(effect),("RECEIVED",40))
        chat.recover();self.assertFalse(chat.process());self.assertEqual(self.wire.posts,1)
if __name__=="__main__":unittest.main(verbosity=2)

