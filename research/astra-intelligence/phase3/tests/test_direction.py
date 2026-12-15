from dataclasses import replace
import unittest

from astra2 import board as native
from astra2.strategy import impact, premortem
from astra3.direction import revise, delayed, Read, Outcome
from opportunity import m03, M03
from board_trial import case, board, change, A, B, D
from pins import MAIN, module, source


def consumer():
    graph,ddl=m03()
    g=module("m03_graph_projection",source(MAIN,M03+"late-dependency-dev/m03_graph_projection.py",
                                          "839c9cec298bece06bfb1636105ae2ca9c245239"))
    s8=module("keyed_prefs",source(MAIN,M03+"s08-keyed-alternatives-dev/m03_keyed_alternatives.py",
                                   "8b33a2ffe2098a7bbe78df85dac8576445711db9"))
    s9=module("risk_handoff",source(MAIN,M03+"s09-risk-handoff-dev/m03_risk_handoff.py",
                                    "8ddc97904780cf6a3fbf59ab754713c2a443b08a"))
    return g.project_graph,ddl,s8.compare_alternatives,s9.project_risks


def facts():
    w=("short","long")
    values={"continue":(1,1),"reduce":(6,5),"wait":(3,3),"drop":(1,2)}
    return dict(worlds=w,utilities={k:dict(zip(w,v)) for k,v in values.items()},unit="milestones",
                reversible=dict.fromkeys(values,True),confirmed=True,current=True,running=True)


def t9(old,new,**overrides):
    graph,ddl,compare,_=consumer()
    def read(conn,f):
        report=native.review(conn,graph,f,expected=native.fingerprint(f),
                             attest=lambda x:x,evidence={})
        if report["status"]!="DEV_ADVICE":
            raise ValueError(report)
        return f,report
    with board(old,ddl) as (conn,_):
        before=read(conn,old)
    with board(new,ddl) as (conn,_):
        after=read(conn,new)
    return revise(before,after,compare=compare,**(facts()|overrides))


RISKS={"real":(A,"slow","late","inspect",4,True),
       "false":(B,"doubt","loss","consult",4,False),
       "miss":(D,"missing","drift","confirm",5,False)}
TRUTH={"real":Outcome(True,4,8,False,False,0),
       "false":Outcome(False,None,8,False,True,500),
       "miss":Outcome(True,3,9,True,False,None)}


def history():
    _,ddl,_,project=consumer()
    f=case()
    readings=[]
    with board(f,ddl) as (conn,_):
        for t,signals in [(1,{}),(2,{"slow":True,"doubt":True}),
                          (3,{"slow":True,"missing":True}),(6,{"missing":True})]:
            conn.execute("BEGIN")
            try:
                obs=project(conn,project_id=f.project,tenant=f.tenant,scope_attested=True,
                            snapshot_current=True,changed=(),impact_fn=impact,risks=RISKS,
                            observed=signals,now=t,risk_attested=True,running=True,premortem_fn=premortem)
            finally:
                conn.execute("ROLLBACK")
            readings.append(Read(t,f"s{t}",obs))
    return tuple(readings)


def measure(reads,refs=TRUTH,at=10):
    return delayed(reads,RISKS,refs,as_of=at,frozen=True,independent=True)


def pair():
    old=replace(case(),budget=5)
    new=replace(change(old,D,utility=0),snapshot="s2",objective="v2:units/slots")
    return old,new


class Direction(unittest.TestCase):
    def test_goal_withdrawal(self):
        r=t9(*pair())
        self.assertEqual((r["retained"],r["obsolete_proposals"],r["reversible_candidates"]),
                         ([A],[D],["reduce"]))
        self.assertFalse(r["execution_authorized"])

    def test_ambiguity_and_irreversibility(self):
        vals=facts()["utilities"]
        vals["wait"]={"short":12,"long":4}
        self.assertEqual(t9(*pair(),utilities=vals)["status"],"CLARIFY")
        self.assertEqual(t9(*pair(),utilities=vals,preference="maximin")["reversible_candidates"],["reduce"])
        rev=facts()["reversible"]
        rev["reduce"]=False
        self.assertEqual(t9(*pair(),reversible=rev)["status"],"HUMAN")
        self.assertEqual(t9(*pair(),running=False)["status"],"STOP")

    def test_still_done_with_changed_input_is_not_preserved(self):
        old,new=pair()
        old=change(old,D,state="done",completed=True)
        new=change(change(new,D,state="done",completed=True),A,evidence="corrected")
        out=t9(old,new)
        self.assertEqual(out["status"],"RECHECK")
        self.assertCountEqual(out["invalidated"],[A,D])
        self.assertFalse(out["reversible_candidates"])
        self.assertEqual(t9(old,replace(new,tenant="other"))["status"],"UNKNOWN")

    def test_delayed_outcome_and_conflicting_signal(self):
        r=measure(history())
        self.assertEqual(r["status"],"DESCRIPTIVE")
        self.assertIsNone(r["total_human_ms"])
        self.assertEqual(r["details"]["real"]["lead"],2)
        self.assertEqual(r["details"]["real"]["warnings"],2)
        self.assertEqual(r["details"]["miss"]["post_event_signals"],2)
        counts=r["diagnostics"]["counts"]
        for k in ("false_alarm","missed_risk","missing_escalation","unnecessary_escalation"):
            self.assertEqual(counts[k],1)

    def test_future_or_unresolved_never_fill_zero(self):
        rows=history()
        self.assertEqual(measure(rows,at=7)["status"],"UNKNOWN")
        self.assertEqual(measure(rows[::-1])["status"],"UNKNOWN")
        r=measure(rows,{"real":TRUTH["real"]},8)
        self.assertEqual(r["status"],"CENSORED")
        self.assertIsNone(r["total_human_ms"])
        self.assertEqual(r["diagnostics"]["counts"]["false_alarm"],0)
        self.assertEqual(r["pending"],["false","miss"])
        self.assertIsNone(measure(rows,{},7)["diagnostics"])
        rows[0].report["risk_by_id"]["real"]["slack"]+=1
        self.assertEqual(measure(rows)["status"],"UNKNOWN")
