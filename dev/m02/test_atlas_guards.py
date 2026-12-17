"""Controlled checks on the actual M04 Atlas parser and the frozen M02 selector."""
import unittest
from dataclasses import replace
from pathlib import Path
import sys
from dev.m02.m02_document_judgment import atlas_cases, choose
from jarvis.core import Refusal, digest

ASTRA=None


class Guards(unittest.TestCase):
    def setUp(self):
        self.base,self.offers,self.pool=atlas_cases("fresh_usage")
        self.used=[]
        self.free=True

    def go(self, mode, *, offers=None, reader=None, check=None):
        def read(id):
            self.used.append(id)
            return self.pool[id]
        return choose(self.base,offers=self.offers if offers is None else offers,
                      reader=reader or read,source=ASTRA,target="export",budget=2,reserve=0,
                      mode=mode,current=check or (lambda:self.free))

    def test_explicit_fixed_mode_rollback_preserves_accepted_bytes_and_reads(self):
        before,first=self.go("fixed")
        _=self.go("astra")
        after,last=self.go("fixed")
        self.assertEqual(before,after)
        self.assertEqual(first["observations"],last["observations"])

    def test_wrong_blob_stops_both_before_policy_can_hand_anything_to_native(self):
        for mode in ("fixed","astra"):
            with self.assertRaises(Refusal):
                self.go(mode,offers=self.offers[1:],reader=lambda _:b"not this pinned piece")

    def test_incompatible_topic_does_not_enter_the_comparison(self):
        body=self.pool["E07"].replace(b'export',b'reprise')
        offer=replace(self.offers[1],sha256=digest(body))
        for mode in ("fixed","astra"):
            with self.assertRaisesRegex(Refusal,"ATLAS_TOPIC_CHANGED"):
                self.go(mode,offers=(offer,),reader=lambda _:body)

    def test_stop_checks_before_and_after_read(self):
        for mode in ("fixed","astra"):
            with self.assertRaisesRegex(Refusal,"ATLAS_STOP_OR_REQUEST"):
                self.go(mode,check=lambda:False)
            def stop(id):
                self.free=False
                return self.pool[id]
            self.free=True
            with self.assertRaisesRegex(Refusal,"ATLAS_STOP"):
                self.go(mode,reader=stop)

    def test_if_real_usage_is_already_positive_neither_mode_reads_more(self):
        self.base,_=self.go("astra")
        self.used.clear()
        # Choose one not previously added optional TEST offer.
        for mode in ("fixed","astra"):
            _,t=self.go(mode,offers=self.offers[:1])
            self.assertEqual(t["optional_reads"],0)
        self.assertEqual(self.used,[])

    def test_second_optional_lookup_can_be_useless_without_a_false_success(self):
        self.base,self.offers,self.pool=atlas_cases("duplicate")
        _, fixed=self.go("fixed")
        _, candidate=self.go("astra")
        self.assertEqual((fixed["optional_reads"],candidate["optional_reads"]),(2,0))
        self.assertEqual((fixed["observed_holds"],candidate["observed_holds"]),(4,4))
        self.assertFalse(candidate["decision_authority"])


if __name__=="__main__":
    ASTRA=Path(sys.argv.pop(1)).read_bytes()
    unittest.main()
