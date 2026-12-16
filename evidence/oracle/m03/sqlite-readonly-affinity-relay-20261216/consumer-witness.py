import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from types import SimpleNamespace
from unittest.mock import patch
from test_supervisor import SupervisorTests
from jarvis.core import observe
from jarvis.supervisor import Supervisor
from jarvis.memory import document_page
from jarvis.m04_controller import guarded_native_document_controller_from_claim

class RegistryFixture:
    def __init__(self):
        self.scope = ContextVar("fixture_scope", default=None)
        self.entries = {}
    def current_scope_key(self): return self.scope.get()
    def get_entry(self, name, scope=None):
        return self.entries.get((self.scope.get() if scope is None else scope, name))
    def get_tool_names_for_toolset(self, toolset):
        return [n for (s,n),e in self.entries.items() if s == self.scope.get() and e.toolset == toolset]
    def register(self, *, name, scope, override, **kw):
        key = (scope,name)
        assert not override and key not in self.entries
        self.entries[key] = SimpleNamespace(**kw)
    def snapshot_registration(self, name, scope): return self.entries.get((scope,name))
    def restore_registration(self, name, *, current, previous, scope):
        key = (scope,name)
        if self.entries.get(key) is not current: return False
        if previous is None: self.entries.pop(key)
        else: self.entries[key] = previous
        return True

class NativeFixture:
    def __init__(self): self.registry = RegistryFixture()
    def current_session_tool_scope(self): return self.registry.scope.get()
    @contextmanager
    def session_tool_scope(self, scope):
        token = self.registry.scope.set(scope)
        try: yield
        finally: self.registry.scope.reset(token)

class ProducerContract(unittest.TestCase):
    def setUp(self):
        self.fixture = SupervisorTests("test_derived_grant_nominal_preserves_single_lease_lifecycle")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.store = self.fixture.store
        self.memory, _, _ = self.fixture.create("alpha", two=False)
        self.sup = Supervisor(self.store,[self.memory])
        self.assertEqual(self.sup.admit_next()["status"],"ADMITTED")
        self.lease = self.store.claim("fixture-worker",seconds=60)
        self.grant,self.claim = self.sup.document_scope_for_lease(self.lease)
        self.assertIs(self.claim[0],self.lease)
        self.events = self.store.status()["event_count"]
        self.native = NativeFixture()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        self.calls = []
        self.pause = False
        self.started = threading.Event()
        self.release = threading.Event()
        self.args = {"commit":self.grant.commit,"path":"evidence.txt","index":0}
    @contextmanager
    def bound(self):
        owner = self
        class LocalReader:
            def __init__(self,*args,**kw): pass
            def read_document(self,grant,path):
                owner.calls.append(threading.get_ident())
                doc = owner.memory.read_document(grant,path)
                if owner.pause:
                    owner.started.set()
                    if not owner.release.wait(5): raise RuntimeError("fixture wait exceeded")
                return doc
        with patch("jarvis.m04_controller.GhReadOnlyGet",return_value=object()), patch("jarvis.m04_controller.GitHubDocumentReader",LocalReader):
            with guarded_native_document_controller_from_claim(self.sup,self.native,repo="fixture/alpha",grant=self.grant,claim=self.claim,gh=object(),home=object(),token="SYNTHETIC_ONLY_NOT_A_CREDENTIAL",max_calls=4,wall_seconds=10,timeout=.2) as (tool,running):
                yield self.native.registry.get_entry(tool).handler,running
    def worker(self,handler):
        return self.pool.submit(copy_context().run,handler,self.args)
    def denied(self,wire):
        self.assertEqual(json.loads(wire),{"error":"DOCUMENT_READ_REFUSED"})
    def test_wire_worker_and_single_lease(self):
        with self.bound() as (handler,running):
            self.denied(self.pool.submit(handler,self.args).result(5))
            self.assertEqual(self.calls,[])
            wire = self.worker(handler).result(5)
            self.assertIs(type(wire),str)
            self.assertEqual(json.loads(wire),document_page(self.memory.read_document(self.grant,"evidence.txt"),0))
            self.assertEqual(len(self.calls),1)
            self.assertNotEqual(self.calls[0],threading.get_ident())
            self.assertEqual(self.store.status()["event_count"],self.events)
            escaped = copy_context()
        self.assertEqual(self.native.registry.entries,{})
        self.denied(self.pool.submit(escaped.run,handler,self.args).result(5))
        self.assertEqual(len(self.calls),1)
        result = self.store.finish(self.lease,observe(self.store.fixtures,self.lease["op"],self.lease["input"]))
        self.assertEqual(result["status"],"DONE_VERIFIED")
        self.assertEqual(len(self.store.status()["receipts"]),1)
    def test_stop_after_binding_denies_even_after_resume(self):
        with self.bound() as (handler,running):
            self.store.stop("alpha")
            self.denied(self.worker(handler).result(5))
            self.store.stop("alpha",False)
            self.denied(self.worker(handler).result(5))
            self.assertEqual(self.calls,[])
        self.assertEqual(self.store.status()["tasks"][0]["status"],"BLOCK")
        self.assertEqual(self.store.status()["receipts"],[])
    def test_stop_after_read_before_projection(self):
        self.pause = True
        with self.bound() as (handler,running):
            future = self.worker(handler)
            try:
                self.assertTrue(self.started.wait(5))
                self.store.stop("alpha")
            finally:
                self.release.set()
            self.denied(future.result(5))
            self.assertEqual(len(self.calls),1)
            self.assertFalse(running())
        self.assertEqual(self.store.status()["receipts"],[])
    def test_contention_revokes_consumer_stickily(self):
        with self.bound() as (handler,running):
            with self.store._scope_gate:
                self.denied(self.worker(handler).result(5))
            self.assertTrue(self.claim[1]())
            self.assertFalse(running())
            self.denied(self.worker(handler).result(5))
            self.assertEqual(self.calls,[])
