"""One covered negative remains an observation, never a successful task."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jarvis.core import Store, Refusal, canonical, digest
from jarvis import m06_review
from jarvis.document_service import (_Attempt, read_fixture_receipt, read_negative_observation,
                                     _NEGATIVE_EVENT, _NEGATIVE_REASON, fixture_order_queue_sha)
from jarvis.supervisor import Supervisor
from tools.m03_document_cycle_dev import A, B, C, Scenario


class CoveredAbsence(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.s=Scenario(Path(tmp.name))
        self.addCleanup(self.s.store.close)
        self.missing="utterly-absent-from-this-fake-corpus"

    def absence(self):
        self.s.auth=self.s.authorize(queries={A:[self.missing], B:[self.missing], C:[self.missing]})
        return self.s.call()

    def test_complete_negative_has_verified_report_but_no_receipt_or_closure(self):
        result=self.absence()
        self.assertEqual(result["execution"]["reason"],_NEGATIVE_REASON)
        self.assertEqual(result["execution"]["status"],"BLOCK")
        report=result["document_observation"]
        self.assertEqual(report["status"],"DEV_REQUESTED_LITERALS_ABSENT")
        self.assertEqual((report["paths"],report["literals_checked"],report["matched_lines"],report["citations"]),
                         (3,3,0,0))
        self.assertEqual(report["task_finish"],"NOT_EXECUTED")
        self.assertEqual(report["semantic_claim"],"UNKNOWN")
        self.assertFalse(report["authority_granted"])
        self.assertNotIn(self.missing,canonical(result))
        self.assertNotIn(A,canonical(report))
        self.assertNotIn("consultation",result)
        self.assertNotIn("brief",result)
        self.assertNotIn("D04_FIXTURE_REVIEWED",self.s.events())
        self.assertNotIn("DONE_VERIFIED",self.s.events())
        self.assertEqual(self.s.events().count(_NEGATIVE_EVENT),1)
        self.assertFalse(self.s.store.status()["receipts"])
        self.assertIsNone(self.s.store.claim("no-replay"))
        with Store(self.s.db,self.s.cache) as second:
            self.assertEqual(read_negative_observation(second,self.s.task,expected_report_sha256=report["report_sha256"]),
                             report)
            with self.assertRaises(Refusal):
                read_negative_observation(second,self.s.task,expected_report_sha256="0"*64)
            with self.assertRaises(Refusal):
                read_fixture_receipt(second,self.s.task,expected_anchor=report["report_sha256"])

    def test_genuine_reserved_queue_retains_negative_and_no_success(self):
        self.s.auth=self.s.authorize(queries={x:[self.missing] for x in (A,B,C)})
        order=replace(self.s.order(),require_queued=True)
        contract=fixture_order_queue_sha(order)
        db=self.s.db.with_name("reserved.sqlite")
        cache=self.s.cache.with_name("reserved-cache");cache.mkdir()
        with Store(db,cache,create=True) as queue:
            supervisor=Supervisor(queue,[self.s.memory])
            accepted=supervisor.admit_next(_allowed_projects=(order.project,),_available=("local",),
                     _fixture_eligible=frozenset({order.task_id}),_fixture_reservations={order.task_id:contract})
            self.assertEqual(accepted["task_id"],order.task_id)
            r=supervisor.cycle(fixture_mission=order)
            report=r["document_observation"]
            self.assertEqual(r["execution"]["reason"],_NEGATIVE_REASON)
            self.assertEqual(report["queue_contract_sha256"],contract)
            self.assertFalse(queue.status()["receipts"])
            self.assertIsNone(queue.claim("no-replay"))
        with Store(db,cache) as reopened:
            self.assertEqual(read_negative_observation(reopened,order.task_id,
                    expected_report_sha256=report["report_sha256"]),report)

    def test_rewritten_origin_in_a_copy_refuses_negative_readback(self):
        report=self.absence()["document_observation"]
        path=self.s.db.with_name("altered.sqlite")
        self.s.store.backup(path)
        with Store(path,self.s.cache) as second:
            origin=second.provenance(self.s.task)
            origin["manifest_blob"]="9"*40
            event=dict(origin=origin, origin_sha256=digest(canonical(origin).encode()))
            with second.tx():
                second.db.execute("UPDATE events SET detail=? WHERE task_id=? AND kind='SUBMITTED'",
                                  (canonical(event),self.s.task))
            with self.assertRaisesRegex(Refusal,"D04_NEGATIVE_ORIGIN_MISMATCH"):
                read_negative_observation(second,self.s.task,expected_report_sha256=report["report_sha256"])

    def test_fabricated_absence_cannot_override_a_positive_wire(self):
        def fake(**kwargs):
            h,a=kwargs["handoff"],kwargs["expected"]
            return m06_review._receipt(h,a,[("NO_LITERAL_MATCH",None) for _ in h["sources"]])
        with patch.object(m06_review,"review",side_effect=fake):
            r=self.s.call()
        self.assertEqual(r["execution"]["status"],"BLOCK")
        self.assertNotEqual(r["execution"]["reason"],_NEGATIVE_REASON)
        self.assertNotIn(_NEGATIVE_EVENT,self.s.events())
        self.assertFalse(self.s.store.status()["receipts"])

    def test_stop_after_commit_withholds_current_negative_release(self):
        saved=_Attempt.check_release
        def stop(attempt,**kwargs):
            with Store(self.s.db,self.s.cache) as second:
                second.stop(project="alpha")
            return saved(attempt,**kwargs)
        with patch.object(_Attempt,"check_release",stop):
            result=self.absence()
        self.assertEqual(result["execution"]["reason"],_NEGATIVE_REASON)
        self.assertEqual(result["document_observation"]["status"],"DEV_NEGATIVE_WITHHELD")
        self.assertNotIn("report_sha256",result["document_observation"])
        self.assertNotIn("consultation",result)
        self.assertEqual(self.s.events().count(_NEGATIVE_EVENT),1)
        self.assertFalse(self.s.store.status()["receipts"])

    def test_mixed_piece_state_never_becomes_an_all_negative(self):
        self.s.auth=self.s.authorize(queries={A:["proof"],B:[self.missing],C:["delta"]})
        result=self.s.call()
        self.assertEqual(result["execution"]["status"],"BLOCK")
        self.assertNotIn(_NEGATIVE_EVENT,self.s.events())
        self.assertNotIn("report_sha256",result["document_observation"])
        self.assertFalse(self.s.store.status()["receipts"])


if __name__=="__main__":
    unittest.main()
