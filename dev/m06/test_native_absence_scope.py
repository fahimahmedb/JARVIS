"""M06 independent coverage and binding checks on M03's synthetic absence route.

Use exact JARVIS DEV sources at 4afc12933239f31c345d106acaffaaf6dceec47b.
No runtime, deployment, documents outside the local temporary synthetic repo.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jarvis.core import Store, Refusal, canonical
from jarvis.document_service import read_negative_observation, _NEGATIVE_EVENT
from jarvis.memory import DOCUMENT_SEGMENT_BYTES
from tools import m03_document_cycle_dev as cycle


class NativeAbsenceScope(unittest.TestCase):
    def make(self, root, queries):
        s = cycle.Scenario(root)
        self.addCleanup(s.store.close)
        s.auth = s.authorize(queries=queries)
        return s

    def queries(self, term):
        return {p:[term] for p in (cycle.A,cycle.B,cycle.C)}

    def test_exact_unicode_and_cross_page_literal(self):
        # The first character of "éZAQ" would straddle a nominal page cut;
        # the UTF-8 reader shifts the cut. The literal is on a single LF line.
        a = ("z"*(DOCUMENT_SEGMENT_BYTES-2)+" éZAQ\r\n").encode("utf-8")
        dictionary = dict(cycle.SOURCES, **{cycle.A:a,cycle.B:a})
        with TemporaryDirectory() as work, patch.object(cycle,"SOURCES",dictionary):
            first = self.make(Path(work)/"uppercase",self.queries("ÉZAQ"))
            second = self.make(Path(work)/"exact",self.queries("éZAQ"))
            lack = first.call()
            self.assertEqual(lack["document_observation"]["status"],"DEV_REQUESTED_LITERALS_ABSENT")
            self.assertEqual(lack["document_observation"]["literals_checked"],3)
            self.assertNotIn("ÉZAQ",canonical(lack["document_observation"]))
            self.assertEqual(first.events().count(_NEGATIVE_EVENT),1)
            match = second.call()
            self.assertNotIn(_NEGATIVE_EVENT,second.events())
            self.assertNotEqual(match.get("document_observation",{}).get("status"),
                                "DEV_REQUESTED_LITERALS_ABSENT")

    def test_unasked_file_is_not_full_negative_coverage(self):
        with TemporaryDirectory() as work:
            queries = self.queries("not-present-in-this-fixture")
            queries[cycle.B] = []
            s = self.make(Path(work),queries)
            with self.assertRaisesRegex(Refusal,"D04_CITATION_PLAN_REQUIRED"):
                s.call()
            self.assertNotIn(_NEGATIVE_EVENT,s.events())
            self.assertNotIn("LEASED",s.events())

    def test_same_task_in_two_stores_never_uses_wrong_pinned_observation(self):
        with TemporaryDirectory() as work:
            a = self.make(Path(work)/"case-a",self.queries("not-present-001"))
            b = self.make(Path(work)/"case-b",self.queries("not-present-002"))
            self.assertEqual((a.task,a.head),(b.task,b.head))
            one = a.call()["document_observation"]
            two = b.call()["document_observation"]
            self.assertEqual((one["generation"],two["generation"]),(1,1))
            self.assertNotEqual(one["request_digest"],two["request_digest"])
            self.assertNotEqual(one["report_sha256"],two["report_sha256"])
            for state, good, other in [(a,one,two),(b,two,one)]:
                with Store(state.db,state.cache) as reopened:
                    self.assertEqual(read_negative_observation(reopened,state.task,
                                     expected_report_sha256=good["report_sha256"]),good)
                    with self.assertRaises(Refusal):
                        read_negative_observation(reopened,state.task,
                                                  expected_report_sha256=other["report_sha256"])
                    self.assertFalse(reopened.status()["receipts"])


if __name__ == "__main__":
    unittest.main()
