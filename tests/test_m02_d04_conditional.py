from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

from tools import m02_d04_information as astra
from tools import m02_d04_next_observation as d04
from tools.m02_d04_redecision import certify_current, redecide
import m02_d04_negative_addendum as fixtures
import test_m02_d04_redecision as tests_redecision

STRATEGY = INFO = None


def independent_third_source(basis):
    p=json.loads(basis)
    brief=p["brief"]
    brief["distinct_contents"]=3
    for row in brief["findings"]:
        if row["query"] == "proof":
            b=next(ref for ref in row["references"] if ref["path"]=="evidence/b.txt")
            b.update(blob="e"*40,source_sha256="e"*64)
            row["lower_bound"]=row["upper_bound"]=3
        elif row["query"]=="alpha":
            row["matching_paths"]=["docs/a.txt"]
            row["references"]=[x for x in row["references"] if x["path"]=="docs/a.txt"]
            row["not_requested_paths"]=["evidence/b.txt","brief.txt"]
            row["upper_bound"]=3
        else:
            row["upper_bound"]+=1
            row["verdict"]="UNKNOWN" if row["upper_bound"] >= brief["minimum_distinct_contents"] else "BELOW"
    p["service"]["brief_sha256"]=d04._hash(d04.canonical(brief))
    return d04.canonical(p)


def inputs(*, budget=4, drop_second=False):
    basis=independent_third_source(fixtures.BASIS)
    controls=dict(scope="synthetic_d04",basis=d04._hash(basis),running=True,work_budget=budget,
                  verification_reserve=1,offers=[dict(id="cheap-c",path="brief.txt",literals=["alpha"],work=1)])
    if not drop_second:
        controls["offers"].append(dict(id="next-b",path="evidence/b.txt",literals=["alpha"],work=2))
    return basis,controls


def compare(basis,ctrl,add=None,*,override=None, q="alpha",source=None):
    advice=redecide(basis,expected_current_sha256=d04._hash(basis),controls=ctrl,astra_source=STRATEGY,addendum=add)
    return certify_current(basis,expected_current_sha256=d04._hash(basis),controls=ctrl,astra_source=STRATEGY,
                           addendum=add,expected_redecision_sha256=override or advice.get("redecision_sha256"),
                           query=q,astra_information=INFO if source is None else source)


class TestConditional(unittest.TestCase):
    def assert_no_authority(self, o):
        self.assertFalse(o["authority_granted"] or o["execution_authorized"] or o["automatic_followup"])
        self.assertEqual(o["task_finish"],"NOT_EXECUTED")

    def test_short_branch_is_chosen_only_without_sacrificing_guarantee(self):
        basis,c=inputs()
        r=compare(basis,c)
        self.assertEqual((r["status"],r["bounds_before"],r["worlds"],r["worst_case_work_units"]),
                         ("D04_ADAPTIVE_CERTIFICATE_ONLY",[1,3],4,3))
        self.assertEqual((r["least_first_offers"],r["least_first_work_units"]),(["cheap-c"],1))
        roots={r["equivalent_offers"][0]["offer_id"]:r for r in r["choices"]["possible_reads"]}
        self.assertEqual(set(roots),{"cheap-c","next-b"})
        self.assertEqual(roots["cheap-c"]["outcomes"]["MATCH"]["possible_verdicts"],["MET"])
        self.assertEqual(roots["cheap-c"]["outcomes"]["MATCH"]["possible_reads"],[])
        next_,=roots["cheap-c"]["outcomes"]["ABSENT"]["possible_reads"]
        self.assertEqual(next_["equivalent_offers"][0]["offer_id"],"next-b")
        self.assertEqual(next_["outcomes"]["ABSENT"]["possible_verdicts"],["BELOW"])
        self.assert_no_authority(r)

    def test_reserve_and_unavailable_source_prevent_false_guarantee(self):
        for basis,c in (inputs(budget=3),inputs(drop_second=True)):
            r=compare(basis,c)
            self.assertEqual(r["status"],"D04_NO_GUARANTEE_IN_TWO_READS")
            self.assertEqual(r["bounds_before"],[1,3])
            self.assertNotIn("choices",r)
            self.assert_no_authority(r)

    def test_after_verified_negative_one_read_only_no_same_read(self):
        basis,c=inputs(budget=3)
        r=compare(basis,c,tests_redecision.witness(basis))
        self.assertEqual((r["status"],r["bounds_before"],r["worlds"],r["worst_case_work_units"]),
                         ("D04_ADAPTIVE_CERTIFICATE_ONLY",[1,2],2,2))
        self.assertEqual(r["least_first_offers"],["next-b"])
        self.assert_no_authority(r)

    def test_decided_without_a_new_read(self):
        basis,c=inputs()
        r=compare(basis,c,q="proof")
        self.assertEqual((r["status"],r["literal_verdict"],r["work_budget_used"]),
                         ("D04_LITERAL_ALREADY_DECIDED","MET",0))
        self.assert_no_authority(r)

    def test_conflicting_context_and_stop_cannot_enable_a_plan(self):
        basis,c=inputs()
        for r in (compare(basis,c,override="0"*64),compare(basis,c,source=b"other"),compare(basis,c,q="unknown")):
            self.assertEqual(r["status"],"UNKNOWN")
            self.assertNotIn("choices",r)
            self.assert_no_authority(r)
        self.assertEqual(compare(b"{}",dict(c,running=False))["status"],"STOP")

    def test_refactored_legacy_certificate_uses_the_same_closed_cases(self):
        basis,c=inputs()
        new=compare(basis,c)
        old=astra.certify_literal(basis,expected_report_sha256=d04._hash(basis),controls=c,
                                  query="alpha",astra_information=INFO)
        self.assertEqual(new["choices"],old["choices"])


def run(basis,strategy,info):
    global STRATEGY,INFO
    fixtures.BASIS,STRATEGY,INFO=basis,strategy,info
    return unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(TestConditional))


if __name__=="__main__":
    if len(sys.argv)!=4:
        raise SystemExit("expects pinned D04 basis, pinned Astra strategy, pinned Astra information")
    b,s,i=map(Path,sys.argv[1:])
    raise SystemExit(not run(b.read_bytes(),s.read_bytes(),i.read_bytes()).wasSuccessful())
