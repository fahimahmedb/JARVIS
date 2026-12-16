from dataclasses import replace
import unittest

from astra4.contingent import Move, advise, certificate
from trial_contingent import envelope, orders, scenario, s10, window


class CommonOrder(unittest.TestCase):
    def test_incompatible_hindsight(self):
        frames={key:window(dict(A=1,B=1), {key:1}) for key in ("A","B")}
        self.assertTrue(all(map(s10,frames.values())))
        self.assertFalse(orders(frames))
        answer=certificate(frames)
        self.assertEqual(answer["status"],"INFEASIBLE")
        self.assertEqual(answer["late_if_last"],{"A":["A"],"B":["B"]})

    def test_uncorrelated_envelope_loses_order(self):
        frames={key:window(cost,{},remaining=6) for key,cost in
                (("first",dict(A=1,B=5)),("second",dict(A=5,B=1)))}
        self.assertFalse(envelope(frames))
        self.assertTrue(orders(frames))
        result=certificate(frames)
        self.assertEqual(result["status"],"COMMON_ORDER")
        self.assertEqual(result["minimum_slack"],dict(first=0,second=0))
        self.assertFalse(result["execution_authorized"])

    def test_acquired_work_and_obsolete_certificates(self):
        rows=dict(A=(3,0,(),True,True,True),B=(1,0,("A",),True,True,False))
        base=replace(window({},dict(A=5,B=11),start=10,remaining=2,reserve=1),rows=rows)
        result=certificate(dict(w=base))
        self.assertEqual(result["order"],("B",))
        self.assertEqual(certificate(dict(w=replace(base,start=11)))["status"],"INFEASIBLE")
        self.assertEqual(certificate(dict(w=replace(base,reserve=3)))["status"],"INFEASIBLE")
        stale=dict(rows,A=(3,0,(),True,False,True))
        self.assertEqual(certificate(dict(w=replace(base,rows=stale)))["status"],"INFEASIBLE")
        different=dict(rows,A=(3,0,(),True,True,False))
        self.assertEqual(certificate(dict(w=base,z=replace(base,rows=different)))["status"],"UNKNOWN")

    def test_cycle_and_reversed_commitment(self):
        for other in (("B",),("A",),("missing",)):
            bad=window(dict(A=1,B=1),{},parents={"A":other,"B":("A",)})
            self.assertEqual(certificate(dict(w=bad))["status"],"UNKNOWN")
        w=window(dict(A=1,B=1),{},parents={"B":("A",)})
        w.rows["B"]=(1,0,("A",),True,True,True)
        self.assertEqual(certificate(dict(w=w))["status"],"UNKNOWN")


class KeyedAdvice(unittest.TestCase):
    def test_real_consumer(self):
        c=scenario()
        out=advise(**c)
        self.assertEqual(out["status"],"DEV_ADVICE")
        self.assertFalse(out["execution_authorized"] or out["promotion"])
        a=out["by_commitment"]["A"]
        self.assertEqual(a["guarantee"],5)
        self.assertEqual(a["branches"],{0:dict(value=5,options=["A"]),1:dict(value=10,options=["B"])})
        first=c["moves"]["A"]["B"]
        c["moves"]["A"]["B"]=replace(first,fee=9)
        changed=advise(**c)
        self.assertEqual(changed["by_commitment"]["A"]["guarantee"],1)
        self.assertNotEqual(changed["scope"],out["scope"])

    def test_unknown_signal_keeps_both_worlds(self):
        c=scenario()
        c["signal"]["bad"]="?"
        self.assertEqual(advise(**c)["status"],"UNKNOWN")
        move=c["moves"]["A"]["B"]
        move.after[1]["bad"]=move.after[0]["bad"]
        self.assertEqual(advise(**c)["by_commitment"]["A"]["guarantee"],0)
        c["moves"]["A"]["B"]=Move(0,{False:None,True:None})
        self.assertEqual(advise(**c)["status"],"UNKNOWN")

    def test_missing_is_not_prohibited(self):
        c=scenario()
        c["moves"]["A"]={}
        self.assertEqual(advise(**c)["status"],"UNKNOWN")
        c["moves"]["A"]["B"]=None
        self.assertEqual(advise(**c)["by_commitment"]["A"]["guarantee"],0)

    def test_stale_or_stopped_never_calls_adapter(self):
        c=scenario()
        c["compare"]=lambda **kw:self.fail("unexpected call")
        for key in ("current","confirmed","stay_confirmed","running"):
            self.assertEqual(advise(**dict(c,**{key:False}))["status"],
                             "STOP" if key=="running" else "UNKNOWN")
