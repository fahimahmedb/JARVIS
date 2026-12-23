"""New boundary only: real detached fixture child and one-shot local handoff."""
import hashlib
import json
import os
import selectors
import subprocess
import sys
import tempfile
import time
import unittest

from dev.m03 import scoped_proposal_ipc as ipc
from dev.m03 import scoped_signed_question as q
from jarvis.core import Store, digest
from tests import test_m03_scoped_signed_question as fixtures

_CHILD=r"""
import hashlib,json,sys
raw=sys.stdin.buffer.readline(4097)
assert raw.endswith(b"\n") and len(raw)<=4097
wire=raw[:-1]
item=json.loads(wire)
assert item.keys()=={"schema","exchange","facts"}
assert item["schema"]=="JARVIS-M03-SCOPED-PROPOSAL-WORKER-REQUEST/1"
facts=item["facts"]
assert facts.keys()=={"tool","archived_state","observed_use","references"}
assert facts["archived_state"]=="RESULTATS_CONTRADICTOIRES" and facts["observed_use"]=="NON_ETABLI"
assert {row["constat"] for row in facts["references"]}=={"FAIL","PASS"}
print("READY",flush=True)
assert sys.stdin.buffer.readline(8)==b"GO\n"
proposal={"action":"RECONCILE_SOURCE_TEST","tool":facts["tool"],"usage":"NON_ETABLI",
          "evidence":[item["ref"] for item in facts["references"]]}
out={"schema":"JARVIS-M03-SCOPED-PROPOSAL-WORKER-REPLY/1",
     "request_sha256":hashlib.sha256(wire).hexdigest(),"proposal":proposal}
print(json.dumps(out,sort_keys=True,ensure_ascii=False,separators=(",",":")),end="",flush=True)
"""


def run_one(request, scratch, meanwhile):
    """Execute only this known fixture program. No production launcher."""
    p = subprocess.Popen([sys.executable,"-IBS","-c",_CHILD],cwd=scratch,start_new_session=True,
           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,close_fds=True,
           env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
    try:
        p.stdin.write(request+b"\n")
        p.stdin.flush()
        with selectors.DefaultSelector() as select:
            select.register(p.stdout,selectors.EVENT_READ)
            assert select.select(8), "fixture child did not acknowledge"
        assert p.stdout.readline(10)==b"READY\n"
        assert p.poll() is None and p.pid!=os.getpid()
        meanwhile()
        p.stdin.write(b"GO\n")
        p.stdin.flush()
        out, err = p.communicate(timeout=8)
        assert p.returncode==0,err.decode(errors="replace")
        assert 1<=len(out)<=ipc.MAX_FRAME
        return p.pid,out
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        for f in (p.stdin,p.stdout,p.stderr):
            f.close()


class ScopedProposalIpcTest(unittest.TestCase):
    def test_real_child_proposal_one_shot_same_verified_receipt_and_lost_reply(self):
        fixture=fixtures.SignedQuestionTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        root,state,wire,pin,signers,db,before,controller,_=fixture.prepare_signed_question_fixture()
        with tempfile.TemporaryDirectory(prefix="m03-empty-worker-") as empty, \
                Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
            with fence.tx():
                read=controller.read_result(view,wire)
                t0=int(time.time())
                claims={"action":q.QUESTION_ACTION,"owner":state["request"]["owner"],
                    "recipient":state["request"]["recipient"],"task_id":controller.task_id,
                    "audience":controller.audience,"project":controller.project,
                    "request_sha256":pin,"receipt_sha256":read["receipt_sha256"],
                    "signed_read_sha256":digest(wire),"tool":"git.source",
                    "issued_at":t0,"expires_at":t0+70}
                question=fixtures.owner_question(signers/"owner",claims,signers)
                ctx=dict(signed_read=wire,current_readback=read,signed_question=question,checkpoint_dir=root,
                         may_release=lambda:True,textual_evidence_request_sha256=pin,authority_revision=1)
                good,lost,unexpected=(ipc.prepare_worker_proposal(controller,view,fence,**ctx) for _ in range(3))
                requests=[]
                for item in (good,lost,unexpected):
                    self.assertIs(type(item),ipc.ProposalTicket)
                    payload=item.take_worker_request()
                    self.assertIsNone(item.take_worker_request())
                    requests.append(payload)
                    for value in (read["receipt_sha256"], read["task_id"],pin,str(root),
                                  state["request"]["owner"],state["request"]["recipient"],controller.audience):
                        self.assertNotIn(value.encode(),payload)
                self.assertEqual(len(set(requests)),3)
            checked_writers=[]
            def independent_writer():
                self.assertFalse(view.db.in_transaction or fence.db.in_transaction)
                with Store(db,root/"fixtures") as other, other.tx():
                    self.assertTrue(other.db.in_transaction)
                checked_writers.append(True)
            child,output=run_one(requests[0],empty,independent_writer)
            lost_child,lost_output=run_one(requests[1],empty,independent_writer)
            self.assertNotEqual(child,lost_child)
            self.assertEqual(len(checked_writers),2)
            self.assertNotEqual(hashlib.sha256(output).digest(),hashlib.sha256(lost_output).digest())
            with fence.tx():
                self.assertEqual(controller.read_result(view,wire),read)
                valid=ipc.finish_worker_proposal(good,controller,view,fence,worker_reply=output,**ctx)
                self.assertEqual((valid["origin"],valid["advice"]["action"],valid["authority_granted"]),
                    ("CHECKED_PROPOSAL","RECONCILE_SOURCE_TEST",False))
                # A duplicate frame, a missing result, and the acknowledged
                # result of another child cannot open a second handoff.
                self.assertIsNone(ipc.finish_worker_proposal(good,controller,view,fence,worker_reply=output,**ctx))
                self.assertIsNone(ipc.finish_worker_proposal(lost,controller,view,fence,worker_reply=None,**ctx))
                self.assertIsNone(ipc.finish_worker_proposal(lost,controller,view,fence,worker_reply=lost_output,**ctx))
                self.assertIsNone(ipc.finish_worker_proposal(unexpected,controller,view,fence,worker_reply=output,**ctx))
                self.assertEqual(controller.read_result(view,wire),read)
            native=view.db.execute("SELECT generation,evidence FROM receipts").fetchone()
            self.assertEqual(native["generation"],1)
            self.assertEqual(json.loads(native["evidence"])["receipt_sha256"],read["receipt_sha256"])
            self.assertEqual(view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0],1)
            self.assertEqual(view.db.execute("SELECT attempts FROM tasks").fetchone()[0],1)
        self.assertEqual(db.read_bytes(),before)
        self.synthetic_proof={"task_id":read["task_id"],"receipt_sha256":read["receipt_sha256"],
            "generation":native["generation"],"attempts":1,"leases":1,"real_worker_processes":2,
            "controller_writer_available_during_each_child":True,"cross_exchange_duplicate_or_lost_reply_emitted":False,
            "worker_received_signature_or_receipt_id":False,"checked":valid["advice"]["action"],
            "sqlite_unchanged":True,"model":False,"oracle":False,"iphone":False,"route":False}
