"""M03/M04 composition on synthetic Git/SQLite fixtures only.
Exact strict adapter and controller projection; fake transport, reader and native binder.
"""
import unittest
from contextlib import contextmanager, ExitStack
from unittest.mock import patch
from test_supervisor import SupervisorTests as Fixture
from jarvis.core import Refusal
from jarvis.supervisor import Supervisor
from jarvis import m04_controller as controller

class CompositionTests(Fixture):
    def compose(self, memory, supervisor, seen, *, corrupt=False, stop=False):
        @contextmanager
        def binder(native, *, scope, grant, result_reader, is_running):
            self.assertIs(is_running(), True)
            seen["binder"] += 1
            seen["reader"] = result_reader
            seen["guard"] = is_running
            yield "synthetic-only"
        def reader(*args, **kwargs):
            return memory
        def observe(grant, claim):
            lease, guard = claim
            seen["lease"] = dict(lease)
            seen["scope"] = guard
            if corrupt:
                claim = (dict(lease, generation=lease["generation"]+1), guard)
            with ExitStack() as stack:
                transport = stack.enter_context(patch.object(controller, "GhReadOnlyGet", return_value=object()))
                stack.enter_context(patch.object(controller, "GitHubDocumentReader", side_effect=reader))
                stack.enter_context(patch.object(controller, "bind_document_tool", side_effect=binder))
                try:
                    with controller.guarded_native_document_controller_from_claim(
                        supervisor, object(), repo="synthetic/fixture", grant=grant,
                        claim=claim, gh=None, home=self.base, token=None,
                        max_calls=4, wall_seconds=3) as (_, running):
                        self.assertIs(running(), True)
                        args = {"path":grant.sources[0][0], "commit":grant.commit, "index":0}
                        first = seen["reader"](grant,args)
                        pages = [first] + [seen["reader"](grant,dict(args,index=i))
                                          for i in range(1,first["segment_count"])]
                        seen["pages"] = len(pages)
                        if stop:
                            self.store.stop(grant.project)
                            self.assertIs(running(), False)
                            with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):
                                seen["reader"](grant,args)
                    self.assertIs(running(), False)
                    with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):
                        seen["reader"](grant,args)
                    return pages
                finally:
                    seen["transport"] = transport.call_count
        return observe

    def test_composition_nominal(self):
        self.data = b"a"*17000+b"\nbeta\n"
        memory,_,_=self.create("alpha",two=False)
        supervisor=Supervisor(self.store,[memory])
        seen={"binder":0}
        with patch.object(self.store,"claim",wraps=self.store.claim) as claim, \
             patch.object(self.store,"finish",wraps=self.store.finish) as finish:
            result=supervisor.cycle(document_observer=self.compose(memory,supervisor,seen))
        self.assertEqual(claim.call_count,1)
        self.assertEqual(finish.call_count,1)
        self.assertEqual(finish.call_args.args[0],seen["lease"])
        self.assertEqual(seen["binder"],1)
        self.assertEqual(seen["transport"],1)
        self.assertEqual(seen["pages"],2)
        self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual(result["document_observation"]["status"],"PAGES_VERIFIED")
        self.assertIs(seen["scope"](),False)
        self.assertEqual(len(self.store.status()["receipts"]),1)

    def test_composition_corrupted_generation(self):
        memory,_,_=self.create("alpha",two=False)
        supervisor=Supervisor(self.store,[memory])
        seen={"binder":0}
        with patch.object(self.store,"claim",wraps=self.store.claim) as claim:
            result=supervisor.cycle(document_observer=self.compose(memory,supervisor,seen,corrupt=True))
        self.assertEqual(claim.call_count,1)
        self.assertEqual(seen["binder"],0)
        self.assertEqual(seen["transport"],0)
        self.assertEqual(result["document_observation"],{"status":"REFUSED","reason":"DOCUMENT_CONTROLLER_SCOPE_INVALID"})
        self.assertEqual(self.store.status()["receipts"],[])

    def test_composition_stop_fences_finish(self):
        memory,_,_=self.create("alpha",two=False)
        supervisor=Supervisor(self.store,[memory])
        seen={"binder":0}
        with patch.object(self.store,"claim",wraps=self.store.claim) as claim:
            with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
                supervisor.cycle(document_observer=self.compose(memory,supervisor,seen,stop=True))
        self.assertEqual(claim.call_count,1)
        self.assertEqual(seen["binder"],1)
        self.assertIs(seen["scope"](),False)
        self.assertEqual(self.store.status()["receipts"],[])

if __name__=="__main__":
    suite=unittest.TestSuite(CompositionTests(name) for name in (
        "test_composition_nominal","test_composition_corrupted_generation",
        "test_composition_stop_fences_finish"))
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
