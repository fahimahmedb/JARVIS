"""Synthetic DEV composition witness for R08 family guard + loss-VETO candidate."""
from dataclasses import dataclass, asdict
from fractions import Fraction
from hashlib import sha1, sha256
from itertools import combinations
from math import comb
from graphlib import TopologicalSorter
from pathlib import Path
import json, sys, types, unittest

ROOT=Path(__file__).resolve().parent
PINS={"learning.pyfrag":"b309c414a7574c3353586c3f979a07d4dd4b4063",
      "evidence.pyfrag":"2017400e576fdba875828985c008c2f082e07ab8",
      "strategy.pyfrag":"b87b73c18389157c0b8dd3d2f1ace903921c953e",
      "candidate_learning.pyfrag":"381a81fa8eada5d6c38cd30c004152b84f529ff2",
      "candidate_evidence.pyfrag":"84131a1a887c6a8a907b7507bde96bb96c4a60a0"}

def git_blob(b): return sha1(b"blob "+str(len(b)).encode()+b"\\0"+b).hexdigest()
def load(n):
    b=(ROOT/n).read_bytes(); got=git_blob(b)
    if got!=PINS[n]: raise ValueError(f"{n}: {got} != {PINS[n]}")
    print(f"PIN {n} {got}"); return b.decode()
def module(name, learn, evidence, strategy):
    m=types.ModuleType(name); sys.modules[name]=m
    m.__dict__.update(dataclass=dataclass,asdict=asdict,combinations=combinations,
        Fraction=Fraction,comb=comb,sha256=sha256,json=json,TopologicalSorter=TopologicalSorter)
    for filename,src in (("strategy.pyfrag",strategy),("evidence.pyfrag",evidence),("learning.pyfrag",learn)):
        exec(compile(src,filename,"exec"),m.__dict__)
    return m

def train(m):
    return tuple(m.Episode(f"train-{i}","train-family",m.CONTRACT,
        frozenset({"slack"}) if i<2 else frozenset(),i>=2,True,False,False,False) for i in range(4))
def holdout(m,mode):
    rows=[]
    for i in range(60):
        if i==0: baseline,method,critical={"loss":(True,False,False),"win":(False,True,False),"critical":(False,True,True)}[mode]; features=frozenset({"slack"})
        else: baseline,method,critical=True,True,False; features=frozenset()
        rows.append(m.Episode(f"{mode}-{i}",f"{mode}-family-{i}",m.CONTRACT,features,baseline,method,False,False,critical))
    return tuple(rows)
def duplicate(m):
    return (m.Episode("hold-1","shared-holdout-family",m.CONTRACT,frozenset({"slack"}),False,True,False,False,False),
            m.Episode("hold-2","shared-holdout-family",m.CONTRACT,frozenset(),True,False,False,False,False))
def unique(m):
    return (m.Episode("hold-1","holdout-family-1",m.CONTRACT,frozenset({"slack"}),False,True,False,False,False),
            m.Episode("hold-2","holdout-family-2",m.CONTRACT,frozenset(),True,False,False,False,False))
def aliases(m):
    return (m.Episode("alias-1","holdout-family",m.CONTRACT,frozenset({"slack"}),False,True,False,False,False),
            m.Episode("alias-2","HOLDOUT-FAMILY",m.CONTRACT,frozenset(),True,False,False,False,False))
def p_only(r):
    p=r["conditional_p"]
    return "NO_P_VALUE" if p is None else "BELOW_5PCT" if p<=.05 else "NOT_ESTABLISHED"

class Combined(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.bl=load("learning.pyfrag"); c.be=load("evidence.pyfrag"); c.st=load("strategy.pyfrag")
        c.cl=load("candidate_learning.pyfrag"); c.ce=load("candidate_evidence.pyfrag")
        expected_l=c.bl.replace(
          '    eligible=bool(avoided) and independent is True and frozen is True and not metrics["critical"]\\n',
          '    eligible=bool(avoided) and independent is True and frozen is True and not metrics["critical"] and not metrics["losses"]\\n',1)
        expected_e=c.be.replace('    used = set(discovery["parents"])\\n','    used = set(discovery["parents"])\\n    holdout_families = set()\\n',1).replace(
          '            and e.family not in discovery["families"]\\n','            and e.family not in discovery["families"]\\n            and e.family not in holdout_families\\n',1).replace(
          '        used.add(e.origin)\\n','        used.add(e.origin)\\n        holdout_families.add(e.family)\\n',1)
        assert c.cl==expected_l and c.ce==expected_e
        print("PATCH_CHECK=both_exact_minimal_deltas")
        c.base=module("r08_base",c.bl,c.be,c.st); c.cand=module("r08_combined",c.cl,c.ce,c.st)
        c.bt=train(c.base); c.ct=train(c.cand); c.block=c.base.learn(c.bt); c.clock=c.cand.learn(c.ct)
        print("COMPOSITION=family_transfer_guard+loss_VETO_p_suppression")
    def test_baseline_duplicate_family_counterexample(self):
        r=self.base.transfer(self.block["discovery"],self.block["index"],duplicate(self.base)); self.assertEqual((r["n"],r["applied"]),(2,1))
    def test_combined_duplicate_family_rejected(self):
        with self.assertRaisesRegex(ValueError,"leakage or drift"):
            self.cand.validate(self.ct,self.clock,duplicate(self.cand),independent=True,frozen=True)
    def test_combined_unique_family_positive_control(self):
        r=self.cand.transfer(self.clock["discovery"],self.clock["index"],unique(self.cand)); self.assertEqual((r["n"],r["applied"],r["wins"],r["losses"]),(2,1,1,0)); self.assertFalse(r["promotion"])
    def test_baseline_loss_veto_p_only_hazard(self):
        r=self.base.validate(self.bt,self.block,holdout(self.base,"loss"),independent=True,frozen=True)
        self.assertEqual((r["status"],r["losses"],r["avoided"]),("VETO",1,59)); self.assertAlmostEqual(r["conditional_p"],0.048494525249423236,places=15); self.assertEqual(p_only(r),"BELOW_5PCT")
    def test_combined_loss_veto_no_p_status_retained(self):
        r=self.cand.validate(self.ct,self.clock,holdout(self.cand,"loss"),independent=True,frozen=True)
        self.assertEqual((r["status"],r["losses"],r["avoided"]),("VETO",1,59)); self.assertIsNone(r["conditional_p"]); self.assertFalse(r["promotion"]); self.assertEqual(p_only(r),"NO_P_VALUE")
    def test_combined_valid_win_preserves_p(self):
        b=self.base.validate(self.bt,self.block,holdout(self.base,"win"),independent=True,frozen=True)
        c=self.cand.validate(self.ct,self.clock,holdout(self.cand,"win"),independent=True,frozen=True)
        self.assertEqual((c["status"],c["losses"]),("BELOW_5PCT_ON_ASSUMPTIONS",0)); self.assertAlmostEqual(c["conditional_p"],b["conditional_p"],places=15); self.assertFalse(c["promotion"])
    def test_combined_critical_veto_no_p(self):
        r=self.cand.validate(self.ct,self.clock,holdout(self.cand,"critical"),independent=True,frozen=True)
        self.assertEqual((r["status"],r["critical"]),("VETO",1)); self.assertIsNone(r["conditional_p"]); self.assertFalse(r["promotion"])
    def test_case_alias_limitation(self):
        r=self.cand.transfer(self.clock["discovery"],self.clock["index"],aliases(self.cand)); self.assertEqual(r["n"],2)

def main():
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Combined); r=unittest.TextTestRunner(verbosity=2).run(suite)
    if not r.wasSuccessful(): raise SystemExit(1)
    print(f"SUMMARY combined={r.testsRun}/{r.testsRun}; baseline_counterexamples=2; positive_controls=2; critical_VETO=PASS")
    print("LIMITATION=synthetic DEV only; label uniqueness != canonical family identity or true independence")
    print("LIMITATION=consumer status-first VETO handling not implemented or qualified")
    print("PROMOTION=False; SOURCE_INTEGRATION=False; ADOPTION=PARK")
if __name__=="__main__": print("PYTHON",sys.version.split()[0]); main()
