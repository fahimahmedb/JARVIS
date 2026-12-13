"""M04: actual Hermes worker context/late-result guards, synthetic data only.

Run with M04_NATIVE_REGISTRY_TEST=1 and pinned upstream leaf modules on PYTHONPATH.
No AIAgent, inference, real permission assertion, native STOP or Oracle admission.
"""
import json
import os
import threading
import unittest

from jarvis.hermes_document import TOOL_NAME
import test_m04_hermes_bridge as prior


@unittest.skipUnless(os.environ.get("M04_NATIVE_REGISTRY_TEST")=="1",
                     "explicit pinned Hermes worker component test")
class NativeWorkerTests(unittest.TestCase):
    def setUp(self):
        from agent.daemon_pool import DaemonThreadPoolExecutor
        from tools.context import propagate_context_to_thread
        self.pool=DaemonThreadPoolExecutor(max_workers=1)
        self.wrap=propagate_context_to_thread
        self.fixture=prior.NativeDocumentTests("test_native_dispatch_exact_pages_and_cleanup")
        self.addCleanup(self.fixture.doCleanups)
        self.addCleanup(self.pool.shutdown,wait=True,cancel_futures=True)
        self.fixture.setUp()

    def submit(self,call):
        # Same submission idiom as pinned agent/tool_executor.py:969,1444.
        return self.pool.submit(self.wrap(call))

    def find(self):
        f=self.fixture
        return json.loads(f.native.registry.dispatch(TOOL_NAME,
                          {"path":f.path,"commit":f.commit,"find":"BLOCK_LATE"}))

    def test_native_worker_scope_and_reused_thread(self):
        f=self.fixture
        native=f.native
        owner_tid=threading.get_ident()
        def work():
            return threading.get_ident(),native.current_session_tool_scope(),self.find()
        with f.bind():
            tid,scope,result=self.submit(work).result(timeout=10)
            self.assertNotEqual(tid,owner_tid)
            self.assertEqual(scope,f.scope)
            self.assertEqual(result["search"]["matching_lines"],1)
            self.assertEqual(result["model_coverage"],"EXCERPTS_ONLY")
            self.assertEqual(f.reads,1)
            with native.session_tool_scope(f.other):
                other_tid,other_scope,refusal=self.submit(work).result(timeout=10)
            self.assertEqual(other_tid,tid)
            self.assertEqual(other_scope,f.other)
            self.assertIn("error",refusal)
            self.assertEqual(f.reads,1)
            again_tid,again_scope,again=self.submit(work).result(timeout=10)
            self.assertEqual((again_tid,again_scope),(tid,f.scope))
            self.assertEqual(again,result)
        last_tid,last_scope,last=self.submit(work).result(timeout=10)
        self.assertEqual(last_tid,tid)
        self.assertIsNone(last_scope)
        self.assertIn("error",last)
        self.assertEqual(f.reads,2)
        print("M04_WORKER_SCOPE_REUSE_PASS",flush=True)

    def test_worker_running_guard_revoked_during_read(self):
        f=self.fixture
        entered,release=threading.Event(),threading.Event()
        def reader(grant,path):
            result=f.read(grant,path)
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture wait expired")
            return result
        try:
            with f.bind(reader):
                pending=self.submit(lambda:self.find())
                self.assertTrue(entered.wait(5))
                f.running=False
                release.set()
                result=pending.result(timeout=10)
                self.assertEqual(result,{"error":"DOCUMENT_READ_REFUSED"})
                self.assertEqual(f.reads,1)
                self.assertIn("error",self.submit(lambda:f.call(index=0)).result(timeout=10))
                self.assertEqual(f.reads,1)
        finally:
            release.set()
        print("M04_WORKER_GUARD_REVOKED_PASS",flush=True)

    def test_worker_abandoned_scope_never_returns_late_document(self):
        f=self.fixture
        native=f.native
        entered,release=threading.Event(),threading.Event()
        def reader(grant,path):
            result=f.read(grant,path)
            entered.set()
            if not release.wait(5):
                raise RuntimeError("fixture wait expired")
            return result
        try:
            with f.bind(reader):
                pending=self.submit(lambda:f.call(index=0))
                self.assertTrue(entered.wait(5))
            self.assertIsNone(native.registry.snapshot_registration(TOOL_NAME,scope=f.scope))
            self.assertTrue(f.running)  # independently revoke binding, not running guard
            release.set()
            self.assertEqual(pending.result(timeout=10),{"error":"DOCUMENT_READ_REFUSED"})
            self.assertEqual(f.reads,1)
        finally:
            release.set()
        print("M04_WORKER_LATE_BINDING_REVOKED_PASS",flush=True)


if __name__=="__main__":
    unittest.main()
