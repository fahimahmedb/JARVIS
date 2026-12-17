import unittest

from dev.m04.decision_read_scope import decide,exercise,raw
from dev.m04.decision_read_scope_lock import CASES,inputs
from jarvis.core import Refusal,digest
from jarvis.model import strict_json


class CompareSameBudget(unittest.TestCase):
    def setUp(self):
        self.request,self.pieces=inputs(CASES["newer_other_release"])
        self.reads=[]

    def load(self,ref):
        self.reads.append(ref)
        return self.pieces[ref]

    def test_locked_author_regression(self):
        result=exercise()
        self.assertEqual(len(result["cases"]),5)
        self.assertFalse(result["independently_evaluated"])
        self.assertEqual(result["total_reads"],{"latest":4,"scoped":3})

    def test_wrong_admitted_index_does_not_open_an_exhibit(self):
        for mode in ("latest","scoped"):
            with self.assertRaises(Refusal):
                decide(self.request,"1"*64,self.load,lambda:True,mode=mode)
            self.assertEqual(self.reads,[])

    def test_loaded_receipt_must_match_both_pin_and_scope(self):
        self.pieces["E03"]=self.pieces["E02"]
        with self.assertRaises(Refusal):
            decide(self.request,digest(self.request),self.load,lambda:True,mode="scoped")
        # Even the correct digest of an admitted receipt does not change the
        # separately pinned release and date the admission said it belonged to.
        index=strict_json(self.request)
        next(x for x in index["offers"] if x["ref"]=="E03")["sha256"]=digest(self.pieces["E03"])
        new=raw(index)
        with self.assertRaises(Refusal):
            decide(new,digest(new),self.load,lambda:True,mode="scoped")
        self.assertEqual(self.reads,["E03","E03"])

    def test_cancellation_after_read_suppresses_result(self):
        rights=iter((True,True,False))
        with self.assertRaises(Refusal):
            decide(self.request,digest(self.request),self.load,lambda:next(rights),mode="scoped")
        self.assertEqual(self.reads,["E03"])

    def test_unavailable_guard_refuses_without_trying_a_read(self):
        def disconnected():
            raise OSError("fixture guard lost")
        with self.assertRaises(Refusal):
            decide(self.request,digest(self.request),self.load,disconnected,mode="scoped")
        self.assertEqual(self.reads,[])

    def test_no_model_or_deployment_authority(self):
        for row in exercise()["cases"].values():
            for mode in ("latest","scoped"):
                result=row[mode]["result"]
                self.assertIs(result["permit_deploy"],False)
                self.assertEqual(result["service_now"],"NON_VERIFIE")


if __name__=="__main__":
    unittest.main()
