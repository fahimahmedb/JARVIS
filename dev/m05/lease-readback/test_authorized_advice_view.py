"""Real detached-worker M04 companion -> M03 authority -> M05 decision frame."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import json
import re
import runpy
import shutil
import signal
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path[:0]=[str(REPO),str(HERE)]
from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.authorized_advice_readback import advice_for_current
from native_release import AlreadyHandedOff, Grant, NativeRelease, UNAVAILABLE, HEADERS

CAPTURE={}
COUNTS=re.compile(rb"<dd>(\d+)</dd>")
S="fixture-recipient"

def demo(root,variant,where):
    root.mkdir(mode=0o700)
    original=fixture.make
    # Reuse the same M04 admission and separate worker. Only fixture variant
    # changes, never the number of literal hits or the code that checks them.
    with patch.object(fixture,"make",side_effect=lambda p,mode:original(p,mode=variant)):
        db, stock, state=fixture.initial(root)
    detached=fixture.fork(where,root)
    if detached.returncode!=-signal.SIGKILL:
        raise AssertionError(f"separate fixture worker did not reach checkpoint: {detached.returncode}")
    gone=Path(state["checkout"]).resolve(strict=True)
    gone.relative_to(root.resolve(strict=True))
    shutil.rmtree(gone)
    return db,stock,state

class Example:
    def __init__(self, path, setup, case, *, signed_wire=None):
        self.path,self.checkpoint=path,path
        db,stock,state=setup
        self.case=case
        self.db=db
        self.stock=stock
        self.state=state
        self.gate_mutex=threading.RLock()
        wire=(path/"read-wire").read_bytes() if signed_wire is None else signed_wire
        from jarvis.core import Store, Refusal
        self.store_class=Store
        def unreadable(*args):
            raise Refusal("M05_ADVICE_MUST_NOT_REREAD_STOCK")
        self.controller=fixture.signed.runtime(path,dict(state,scope_sizes=False),factory=unreadable)
        with Store(db,stock) as native:
            row=native.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (self.controller.task_id,)).fetchone()
        self.original=(None if row is None else Grant(S,self.controller.task_id,
                   json.loads(row["evidence"])["receipt_sha256"],1,wire))
        self.permit=self.original

    @contextmanager
    def lock(self):
        with self.gate_mutex:
            yield self.permit

    def serve(self,after_prepare=None,failed_acceptance=False,*,decision_rule=None):
        result=[]
        with ExitStack() as stack:
            read=stack.enter_context(self.store_class(self.db,self.stock))
            fence=stack.enter_context(self.store_class(self.db,self.stock))
            def read_advice(ctrl,view,guard,**pins):
                return advice_for_current(ctrl,view,guard,checkpoint_dir=self.checkpoint,**pins)
            delivery=NativeRelease(self.controller,read,fence,locked_authority=self.lock,advice_for_current=read_advice,
                                  max_receipt_age=110,max_prepared_age=4,decision_rule=decision_rule)
            ready=delivery.prepare(S)
            if after_prepare is not None:
                after_prepare()
            def emit(status, fields, body):
                assert status==200 and fields==HEADERS
                result.append(body)
                if failed_acceptance:
                    raise IOError("fixture has no application-frame confirmation")
            if failed_acceptance:
                try:
                    delivery.handoff(S,ready,emit)
                except IOError:
                    pass
                else:
                    raise AssertionError("uncertain acceptance must not report delivery")
                try:
                    delivery.handoff(S,ready,emit)
                except AlreadyHandedOff:
                    pass
                else:
                    raise AssertionError("second local emission attempted")
            else:
                delivery.handoff(S,ready,emit)
            if len(result)!=1:
                raise AssertionError("unexpected number of local frames")
        return result[0]

    def snapshot(self):
        with self.store_class(self.db,self.stock) as s:
            return dict(
              tasks=[tuple(r) for r in s.db.execute("SELECT * FROM tasks ORDER BY id")],
              receipts=[tuple(r) for r in s.db.execute("SELECT * FROM receipts ORDER BY task_id")],
              events=[tuple(r) for r in s.db.execute("SELECT * FROM events ORDER BY seq")])

class Verify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(prefix="m05-authorized-advice-")
        cls.addClassCleanup(temp.cleanup)
        base=Path(temp.name)
        cls.cases={}
        for name,variant,where in [
             ("nominal","nominal","after"),("contradiction","contradiction","after"),
             ("no_companion","nominal","between")]:
            p=base/name
            cls.cases[name]=Example(p,demo(p,variant,where),name)

    def title_text(self, body):
        return body.decode("utf-8")

    def only_counts(self,body):
        self.assertEqual(list(map(int,COUNTS.findall(body))),[7,19,3,3,3])
        self.assertIn("avis indisponible".encode(),body)
        self.assertNotIn(b"#avis-justification-",body)
        self.assertNotIn("Avis documentaire M04".encode(),body)

    def test_exact_detached_companion_changes_recommendation_at_same_counts(self):
        a,b=self.cases["nominal"],self.cases["contradiction"]
        before=[a.snapshot(),b.snapshot()]
        nominal,conflict=a.serve(),b.serve()
        CAPTURE.update(nominal=nominal,conflict=conflict)
        self.assertEqual(COUNTS.findall(nominal),COUNTS.findall(conflict))
        self.assertEqual(list(map(int,COUNTS.findall(conflict))),[7,19,3,3,3])
        self.assertIn("Vérifier l’usage de git.source".encode(),nominal)
        self.assertIn("réconcilier d’abord les deux résultats contradictoires".encode(),conflict)
        self.assertIn(b"href=\"#avis-justification-1\"",nominal)
        self.assertNotIn(b"href=\"#avis-justification-2\"",nominal)
        self.assertIn(b"href=\"#avis-justification-2\"",conflict)
        self.assertIn("Un résultat positif est consigné pour git.source.".encode(),conflict)
        self.assertIn("Un résultat négatif est consigné pour git.source.".encode(),conflict)
        self.assertNotIn(b"python.syntax",conflict)
        self.assertNotIn(b"docs/lot",conflict)
        for tag in [a.original.task_id,a.original.receipt_sha256,b.original.task_id,b.original.receipt_sha256,S]:
            self.assertNotIn(tag.encode(),nominal+conflict)
        self.assertEqual([a.snapshot(),b.snapshot()],before)

    def test_counter_only_after_native_commit_before_companion(self):
        CAPTURE["facts"]=self.cases["no_companion"].serve()
        self.only_counts(CAPTURE["facts"])

    def test_old_companion_is_not_displayed_after_preparation(self):
        target,old=self.cases["contradiction"],self.cases["nominal"]
        try:
            self.only_counts(target.serve(after_prepare=lambda:setattr(target,"checkpoint",old.path)))
            self.only_counts(target.serve())
        finally:
            target.checkpoint=target.path

    def test_current_reference_resolves_only_the_selected_fact(self):
        from jarvis.core import Refusal
        for name in ("nominal","contradiction"):
            x=self.cases[name]
            with x.lock() as grant, x.store_class(x.db,x.stock) as view, x.store_class(x.db,x.stock) as fence:
                with fence.tx():
                    native=x.controller.read_result(view,grant.signed_read)
                    both=advice_for_current(x.controller,view,fence,signed_read=grant.signed_read,
                             current_readback=native,checkpoint_dir=x.path,may_release=lambda:True)
                    pass_fact=both.resolve("E03",2)
                    self.assertEqual((pass_fact["outil"],pass_fact["etape"],pass_fact["constat"]),
                                     ("git.source","TEST","PASS"))
                    if name=="nominal":
                        with self.assertRaises(Refusal):
                            both.resolve("E04",1)
                    else:
                        fail_fact=both.resolve("E04",1)
                        self.assertEqual((fail_fact["outil"],fail_fact["etape"],fail_fact["constat"]),
                                         ("git.source","TEST","FAIL"))
                with self.assertRaises(Refusal):
                    both.resolve("E03",2)

    def test_removed_permission_neutralizes_advice_and_counts(self):
        target=self.cases["contradiction"]
        try:
            CAPTURE["neutral"]=target.serve(after_prepare=lambda:setattr(target,"permit",None))
            self.assertEqual(CAPTURE["neutral"],UNAVAILABLE)
        finally:
            target.permit=target.original

    def test_stop_roundtrip_withholds_the_prepared_advice(self):
        target=self.cases["contradiction"]
        def stop_then_resume():
            for value in (True,False):
                with target.store_class(target.db,target.stock) as s:
                    s.stop(project=fixture.signed.PROJECT,value=value)
        self.assertEqual(target.serve(after_prepare=stop_then_resume),UNAVAILABLE)
        self.only_counts(target.serve())

    def test_verified_zero_keeps_its_counts_when_advice_is_absent(self):
        old=runpy.run_path(str(HERE/"test_native_release.py"))
        case=old["VerifiedZero"]("test_exact_zero_distinct_from_unavailable")
        self.addCleanup(case.doCleanups)
        case.setUp()
        view,fence=case.fixture.store(),case.fixture.store()
        self.addCleanup(view.close)
        self.addCleanup(fence.close)
        r=NativeRelease(case.fixture.ctrl,view,fence,locked_authority=case.gate.locked,
             max_receipt_age=110,max_prepared_age=4,
             advice_for_current=lambda ctrl,reader,guard,**kw:
                 advice_for_current(ctrl,reader,guard,checkpoint_dir=case.fixture.root,**kw))
        frame=[]
        r.handoff(S,r.prepare(S),lambda code,headers,body:frame.append(body))
        self.assertEqual(len(frame),1)
        self.assertEqual(list(map(int,COUNTS.findall(frame[0]))),[7,14,0,0,0])
        self.assertIn("Aucune occurrence".encode(),frame[0])
        self.assertIn("avis indisponible".encode(),frame[0])
        self.assertNotIn(b"#avis-justification-",frame[0])

    def test_uncertain_frame_with_advice_is_never_replayed(self):
        body=self.cases["nominal"].serve(failed_acceptance=True)
        self.assertIn(b"#avis-justification-1",body)

if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestLoader().loadTestsFromTestCase(Verify))
    if result.wasSuccessful() and "--webkit-input" in sys.argv:
        import hashlib
        print(json.dumps({key:dict(html=body.decode(),blob=hashlib.sha1(
            f"blob {len(body)}\0".encode()+body).hexdigest())
            for key,body in CAPTURE.items()},ensure_ascii=False))
    sys.exit(not result.wasSuccessful())
