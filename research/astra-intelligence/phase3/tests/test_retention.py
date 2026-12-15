from dataclasses import replace
import json
import unittest
from astra3.retention import Witness, retained, encode, pin, preamble
from skill_inputs import r08, m01, candidate, SKILL


MODEL = "fixture"
PROMPT = "contrôler le reçu"
TOOLS = [{"type":"function", "function":{"name":"skill_view","parameters":{"type":"object"}}}]
PACKAGE = pin(b"synthetic-root-manifest")
INITIAL = dict(model=MODEL, stream=False, tools=TOOLS, max_tokens=384, reasoning_effort="none",
               messages=[dict(role="system",content="test"), dict(role="user",content=PROMPT)])


def late(payload, raw, *, altered=None, count=(64011,64612)):
    call = dict(type="function",id="one",function=dict(name="skill_view",
                                                        arguments=encode({"name":SKILL}).decode()))
    assistant = dict(role="assistant",content="",tool_calls=[call])
    receipt = dict(role="tool",tool_call_id="one",name="skill_view",content=raw)
    first = json.loads(encode(INITIAL))
    if altered:
        altered(first, assistant, receipt)
    follow = dict(first, max_tokens=192, messages=first["messages"]+[assistant,receipt])
    a, b, c, d = encode(first),encode(assistant),raw.encode(),encode(follow)
    witness = Witness("session","one",SKILL,PACKAGE,pin(payload),pin(a),pin(b),pin(c),pin(d))
    return dict(expected=witness, observed=witness, first=a, assistant=b, tool=c, next_body=d,
                model=MODEL, prompt=first["messages"][-1]["content"], tools=TOOLS,
                initial_budget=384, final_budget=192, current=lambda p: p==witness, pristine=True,
                replaced=False, dispatched=1, counts=((pin(a),count[0]),(pin(d),count[1])),
                slot=65536,guard=128)


def early(payload, more="", alias=384, copies=1):
    section = "BEGIN\n"+payload.decode().strip()*copies+"\nEND"
    frames = []
    for i in range(3):
        active = i==1
        body = dict(INITIAL,max_completion_tokens=alias, messages=[
            dict(role="system",content="test"+(section if active else "")),
            dict(role="user",content=PROMPT+more)])
        frames.append((str(i),"invariant",(PACKAGE,) if active else (),True,encode(body)))
    return dict(frames=tuple(frames), expected_body=tuple(pin(row[-1]) for row in frames),
                tools=TOOLS,prefix="test",suffix="",section=section,payload=payload,
                payload_pin=pin(payload),section_pin=pin(section.encode()),package=PACKAGE,
                prompt=PROMPT+more,model=MODEL,output_budget=384)


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = candidate()
        cls.r08 = r08()
        cls.m01 = m01()
        cls.raw = encode(dict(success=True,name=SKILL,setup_needed=False,
                              content=cls.payload.decode())).decode()

    def before(self, **kw):
        opts = early(self.payload, **kw)
        return preamble(**opts,m01=self.m01,r08=self.r08)["status"]

    def after(self, raw=None, altered=None, **kw):
        args = late(self.payload, self.raw if raw is None else raw, altered=altered)
        out = retained(**(args|kw),m01=self.m01)
        self.assertFalse(out["promotion"] or out["execution_authorized"])
        self.assertEqual((out["learned"],out["used"]),("UNKNOWN","UNKNOWN"))
        return out

    def test_combine_exact_package_section_payload_alias(self):
        self.assertEqual(self.before(),"EXPOSURE_ONLY")
        self.assertEqual(self.before(alias=4096),"INCOMPARABLE")
        self.assertEqual(self.before(copies=2),"INCOMPARABLE")
        self.assertEqual(self.before(more=self.payload.decode().replace("\n","\r\n")),"INCOMPARABLE")

    def test_two_nested_escapes_pass_one_layer_only(self):
        more=self.payload.decode().strip()
        for _ in range(2):
            more=json.dumps(more,ensure_ascii=True)[1:-1]
        a=early(self.payload,more=more)
        bind, evaluate=self.r08
        args={k:a[k] for k in ("tools","prefix","suffix","section","expected_body")}
        old=bind(a["frames"],package_sha256=PACKAGE,section_sha256=a["section_pin"],
                 evaluate=evaluate,residual_payload=self.payload.decode().strip(),**args)
        self.assertEqual(old["status"],"EXPOSURE_ONLY")
        self.assertEqual(self.before(more=more),"INCOMPARABLE")

    def test_only_retained_no_promotion(self):
        self.assertEqual(self.after()["status"],"RETAINED_ONLY")
        self.assertEqual(self.after()["budget"],"TWO_TURN_BUDGET_FITS_UNQUALIFIED")
        self.assertEqual(self.after(slot=64800)["budget"],"BLOCK_TOOL_TURN_CONTEXT_BUDGET")

    def test_wrong_recipient_or_history(self):
        args=late(self.payload,self.raw)
        w=args["observed"]
        for key,value in (("session","else"),("package","0"*64),("call","two"),("payload","f"*64)):
            self.assertEqual(self.after(observed=replace(w,**{key:value}))["status"],"UNCONFIRMED")
        for extra in [dict(dispatched=True),dict(dispatched=2),dict(pristine=False),
                      dict(replaced=True),dict(counts=args["counts"][::-1]),
                      dict(current=None)]:
            if "current" in extra:
                it=iter((True,False))
                extra["current"]=lambda w:next(it)
            self.assertEqual(self.after(**extra)["status"],"UNCONFIRMED")

    def test_coherent_but_incorrect_tool_history(self):
        def wrong(first,a,r):
            a["tool_calls"][0]["function"]["arguments"]='{"name":"other"}'
        def twice(first,a,r):
            a["tool_calls"][0]["function"]["arguments"]='{"name":"other","name":"'+SKILL+'"}'
        def leaked(first,a,r):
            first["messages"][-1]["content"]+=self.payload.decode().strip()
        def missing(first,a,r):
            r["content"]=r["content"][:120]
        for alter in (wrong, twice, leaked, missing):
            self.assertEqual(self.after(altered=alter)["status"],"UNCONFIRMED")
        self.assertEqual(self.after(raw=self.raw.replace("receipt","receptX"))["status"],"UNCONFIRMED")
