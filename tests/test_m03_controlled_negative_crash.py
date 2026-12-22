"""Interrupt the native negative route at real process/transaction boundaries."""
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from jarvis.core import Store, Refusal
from jarvis.document_service import (_D04_ATTEMPT, _D04_BOUND, _NEGATIVE_EVENT, _NEGATIVE_REASON,
                                     FixtureMission, read_negative_observation)
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor

CHILD=r'''
import os,sys
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Store
from jarvis.document_service import _Attempt,_NEGATIVE_REASON,fixture_order_queue_sha
from jarvis.supervisor import Supervisor
from tools.m03_document_cycle_dev import Scenario
from tools.m03_controlled_delivery_dev import one_term_order
root=Path(sys.argv[1]);mode=sys.argv[2]
case=Scenario(root/"git-case");case.store.close()
cache=root/"isolated-cache";cache.mkdir()
order=one_term_order(case)
path=root/"isolated.sqlite"
actual=Store._terminal
def die_before_commit(store,row,state,reason,evidence=None):
    if reason==_NEGATIVE_REASON:
        seen=store.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq DESC LIMIT 1",(order.task_id,)).fetchone()
        assert seen[0]=="D04_LITERAL_ABSENCE_REVIEWED" and store.db.in_transaction
        os._exit(81)
    return actual(store,row,state,reason,evidence=evidence)
def die_after_commit(attempt,**kwargs):
    assert kwargs.get("terminal_event")=="BLOCK" and not attempt.store.db.in_transaction
    # Retain this SHA for the trusted test controller, not the document audience.
    (root/"controller-anchor.txt").write_text(attempt.negative["report_sha256"],encoding="ascii")
    os._exit(82)
contract=fixture_order_queue_sha(order)
with Store(path,cache,create=True) as db:
    supervisor=Supervisor(db,[case.memory])
    assert supervisor.admit_next(_allowed_projects=(order.project,),_available=("local",),
           _fixture_eligible=frozenset({order.task_id}),
           _fixture_reservations={order.task_id:contract})["task_id"]==order.task_id
    target=(Store,"_terminal",die_before_commit) if mode=="before" else (_Attempt,"check_release",die_after_commit)
    with patch.object(*target):
         supervisor.cycle(fixture_mission=order)
raise RuntimeError("expected crash not reached")
'''


class ControlledNegativeCrash(unittest.TestCase):
    def execute_child(self, mode, root, code):
        result=subprocess.run([sys.executable,"-B","-S","-c",CHILD,str(root),mode],
                              capture_output=True,text=True,timeout=12,check=False)
        self.assertEqual(result.returncode,code,result.stderr)
        self.assertEqual(result.stdout,"")
        self.assertEqual(result.stderr,"")

    def test_exit_inside_negative_transaction_rolls_back_observation(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            self.execute_child("before",root,81)
            self.assertFalse((root/"controller-anchor.txt").exists())
            with Store(root/"isolated.sqlite",root/"isolated-cache") as recovered:
                state=recovered.status(); row=state["tasks"][0]
                self.assertEqual((row["status"],row["attempts"]),("LEASED",1))
                self.assertEqual(state["receipts"],[])
                kinds=[q[0] for q in recovered.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq",
                                                           (row["id"],))]
                self.assertIn(_D04_ATTEMPT,kinds)
                self.assertIn(_D04_BOUND,kinds)
                self.assertNotIn(_NEGATIVE_EVENT,kinds)
                self.assertNotIn("BLOCK",kinds)
                with self.assertRaisesRegex(Refusal,"D04_NEGATIVE_NOT_TERMINAL"):
                    read_negative_observation(recovered,row["id"],expected_report_sha256="0"*64)
                self.assertEqual(recovered.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
                memory=GitMemory(root/"git-case"/"repos","alpha","alpha")
                with self.assertRaisesRegex(Refusal,"D04_NO_FRESH_LINEAGE"):
                    Supervisor(recovered,[memory]).cycle(
                        fixture_mission=FixtureMission("alpha",row["id"],"unused.txt",1,"a"*64,"b"*64,
                                                       lambda *_:None,require_queued=True))
                recovered.stop()
                self.assertEqual(recovered.status()["tasks"][0]["status"],"BLOCK")
                self.assertEqual(recovered.status()["tasks"][0]["attempts"],1)

    def test_exit_after_negative_commit_gives_no_audience_output_and_one_historical_proof(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            self.execute_child("after",root,82)
            pin=(root/"controller-anchor.txt").read_text(encoding="ascii")
            with Store(root/"isolated.sqlite",root/"isolated-cache") as recovered:
                state=recovered.status(); row=state["tasks"][0]
                self.assertEqual((row["status"],row["reason"],row["attempts"]),("BLOCK",_NEGATIVE_REASON,1))
                self.assertEqual(state["receipts"],[])
                report=read_negative_observation(recovered,row["id"],expected_report_sha256=pin)
                self.assertEqual(report["status"],"DEV_REQUESTED_LITERALS_ABSENT")
                self.assertEqual(report["task_finish"],"NOT_EXECUTED")
                self.assertEqual(recovered.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
                kinds=[q[0] for q in recovered.db.execute("SELECT kind FROM events WHERE task_id=? ORDER BY seq",
                                                           (row["id"],))]
                self.assertEqual(kinds.count(_NEGATIVE_EVENT),1)
                self.assertNotIn("DONE_VERIFIED",kinds)


if __name__=="__main__":
    unittest.main()
