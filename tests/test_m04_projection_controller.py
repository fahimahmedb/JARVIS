"""Offline bridge/controller regressions; registry is an explicit test double."""
import copy
import json
import unittest
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from jarvis.core import Refusal
from jarvis.memory import GitMemory, TextSegment, document_page, document_matches
from jarvis.hermes_document import bind_document_tool, document_result, TOOL_NAME
from jarvis.m04_controller import guarded_document_controller
import test_m04_github_reader as reader_fixture
import test_m04_controller as controller_fixture

REFUSED = {"error": "DOCUMENT_READ_REFUSED"}


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


class NativeDouble:
    """Only the registry interface required by the actual binder; no native claim."""
    def __init__(self):
        self.registry = self
        self.scope = None
        self.entries = {}

    def current_scope_key(self):
        return self.scope

    def current_session_tool_scope(self):
        return self.scope

    @contextmanager
    def session_tool_scope(self, scope):
        old = self.scope
        self.scope = scope
        try:
            yield
        finally:
            self.scope = old

    def get_entry(self, name, scope=None):
        return self.entries.get((scope or self.scope, name))

    def get_tool_names_for_toolset(self, toolset):
        return [name for (scope, name), entry in self.entries.items()
                if scope == self.scope and entry.toolset == toolset]

    def register(self, **kw):
        key = (kw['scope'], kw['name'])
        need(key not in self.entries, 'DOUBLE_COLLISION')
        self.entries[key] = SimpleNamespace(**kw)

    def snapshot_registration(self, name, scope=None):
        return self.get_entry(name, scope)

    def deregister(self, name, scope=None):
        del self.entries[(scope or self.scope, name)]

    def restore_registration(self, name, *, current, previous, scope=None):
        # Single-threaded fixture only: model the scoped identity-CAS contract.
        # This is not a native registry, lock, or admission.
        key = (scope or self.scope, name)
        if self.entries.get(key) is not current:
            return False
        if previous is None:
            self.entries.pop(key, None)
        else:
            self.entries[key] = previous
        return True


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        f = reader_fixture.GitHubReaderTests("test_exact_membership_and_pagination")
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.f = f
        self.native = NativeDouble()
        self.scope = str(f.root / "session")
        self.memory = GitMemory(f.root, "synthetic", f.grant.project)
        self.doc = self.memory.read_document(f.grant, f.path)
        self.args = {"path":f.path,"commit":f.commit}

    def bind(self, **kw):
        return bind_document_tool(self.native, scope=self.scope, grant=self.f.grant,
                                  is_running=lambda:True, **kw)

    def entry(self):
        return self.native.snapshot_registration(TOOL_NAME, scope=self.scope)

    def test_missing_cas_refuses_before_registration(self):
        self.native.restore_registration = None
        with self.assertRaisesRegex(Refusal, "^NATIVE_DOCUMENT_CAS_UNAVAILABLE$"):
            with self.bind(reader=self.memory.read_document):
                self.fail("unexpected registration")
        self.assertEqual(self.native.entries, {})

    def test_double_cas_requires_exact_entry_identity(self):
        self.native.register(name="fixture", scope=self.scope, toolset="fixture")
        entry = self.native.snapshot_registration("fixture", scope=self.scope)
        other = SimpleNamespace(**vars(entry))
        self.assertFalse(self.native.restore_registration(
            "fixture", current=other, previous=None, scope=self.scope))
        self.assertIs(self.native.snapshot_registration("fixture", scope=self.scope), entry)
        self.assertTrue(self.native.restore_registration(
            "fixture", current=entry, previous=None, scope=self.scope))
        self.assertIsNone(self.native.snapshot_registration("fixture", scope=self.scope))

    def test_legacy_reader_pages_find_and_find_many(self):
        with self.bind(reader=self.memory.read_document):
            entry = self.entry()
            self.assertEqual(entry.schema["parameters"]["properties"]["path"]["enum"], [self.f.path])
            self.assertEqual(entry.schema["parameters"]["properties"]["commit"]["enum"], [self.f.commit])
            for i in range(len(self.doc.segments)):
                self.assertEqual(json.loads(entry.handler({**self.args,"index":i})),document_page(self.doc,i))
            out = json.loads(entry.handler({**self.args,"find":"BLOCK_LATE"}))
            self.assertEqual(out["search"],document_matches(self.doc,"BLOCK_LATE",3))
            self.assertEqual(out["model_coverage"],"EXCERPTS_ONLY")
            many=json.loads(entry.handler({**self.args,"find_many":["BLOCK_LATE","absent"]}))
            self.assertEqual(many["searches"],[document_matches(self.doc,q,3) for q in ("BLOCK_LATE","absent")])
        self.assertIsNone(self.entry())
        self.assertEqual(json.loads(entry.handler({**self.args,"index":0})),REFUSED)

    def forged_tail(self, *args):
        parts=list(self.doc.segments)
        tail=parts[-1]
        parts[-1]=TextSegment(tail.start,tail.end,tail.text.replace("BLOCK_LATE","CLEAR_LATE"))
        self.assertNotEqual(parts[-1],tail)
        return replace(self.doc,segments=tuple(parts))

    def test_full_blob_checked_even_when_requested_page_is_unmodified(self):
        with self.bind(reader=self.forged_tail):
            self.assertEqual(json.loads(self.entry().handler({**self.args,"index":0})),REFUSED)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_COVERAGE_IDENTITY"):
            document_result(self.f.grant,{**self.args,"index":0},self.forged_tail,lambda:True)

    def test_invalid_args_and_foreign_scope_never_call_projection(self):
        calls=[]
        def result_reader(g,args):
            calls.append(args)
            return document_result(g,args,self.memory.read_document,lambda:True)
        with self.bind(result_reader=result_reader):
            entry=self.entry()
            for bad in ({"find_many":[]},{"find_many":["x","x"]},{"find_many":["x","y","z","a","b"]},
                        {"find_many":[True]},{"find_many":["x\ny"]},{"index":True},{"index":0,"find":"x"},
                        {"index":0,"commit":"0"*40},{"index":0,"path":"other.md"}):
                with self.subTest(bad=bad):
                    self.assertEqual(json.loads(entry.handler({**self.args,**bad})),REFUSED)
            with self.native.session_tool_scope(self.scope+"-foreign"):
                self.assertEqual(json.loads(entry.handler({**self.args,"index":0})),REFUSED)
            self.assertEqual(calls,[])
        with self.assertRaisesRegex(Refusal,"NATIVE_DOCUMENT_BINDING_INVALID"):
            with self.bind(): pass
        with self.assertRaisesRegex(Refusal,"NATIVE_DOCUMENT_BINDING_INVALID"):
            with self.bind(reader=self.memory.read_document,result_reader=result_reader): pass

    def test_malformed_projected_results_fail_closed(self):
        page_args={**self.args,"index":0}
        find_args={**self.args,"find_many":["BLOCK_LATE","absent"]}
        page=document_result(self.f.grant,page_args,self.memory.read_document,lambda:True)
        found=document_result(self.f.grant,find_args,self.memory.read_document,lambda:True)
        mutations=[(page_args,dict(page,index=True)),(page_args,dict(page,source_blob="0"*40)),
                   (page_args,dict(page,segment_sha256="0"*64)),(page_args,dict(page,unexpected="private")),
                   (find_args,dict(found,source_bytes=True)),(find_args,dict(found,model_coverage="COMPLETE_VERIFIED")),
                   (find_args,dict(found,searches=list(reversed(found["searches"]))))]
        wrong=copy.deepcopy(found);wrong["searches"][0]["matches"][0]["pages"]=[False]
        mutations.append((find_args,wrong))
        for args,row in mutations:
            with self.subTest(args=args,row_keys=sorted(row)):
                with self.bind(result_reader=lambda *_:row):
                    self.assertEqual(json.loads(self.entry().handler(args)),REFUSED)
        # Shape checks do not prove a trusted controller's authenticity.
        with self.bind(result_reader=lambda *_:found):
            self.assertEqual(json.loads(self.entry().handler(find_args)),found)


class ControllerProjectionTests(unittest.TestCase):
    def test_actual_local_children_current_projection_and_latch(self):
        fixture=controller_fixture.ControllerTests("test_nominal_scope_and_escaped_callbacks_after_close")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        f=fixture.f
        native=NativeDouble()
        scope=str(f.root/"session")
        state=[True]
        memory=GitMemory(f.root,"synthetic",f.grant.project)
        expected_doc=memory.read_document(f.grant,f.path)
        page_args={"path":f.path,"commit":f.commit,"index":0}
        with guarded_document_controller(**fixture.options,is_running=lambda:state[0]) as (read,running):
            with bind_document_tool(native,scope=scope,grant=f.grant,result_reader=read,is_running=running):
                entry=native.snapshot_registration(TOOL_NAME,scope=scope)
                self.assertEqual(json.loads(entry.handler(dict(page_args,commit="0"*40))),REFUSED)
                self.assertEqual(fixture.calls(),[])
                result=json.loads(entry.handler(fixture.args))
                self.assertEqual(result["source_blob"],expected_doc.blob)
                self.assertEqual(result["searches"],[document_matches(expected_doc,q,3) for q in fixture.args["find_many"]])
                self.assertEqual(len(fixture.calls()),7)
                self.assertEqual(json.loads(entry.handler(page_args)),document_page(expected_doc,0))
                calls=fixture.calls()
                # Warm verified-document hit still performs both HEAD checks.
                self.assertEqual(len(calls),9)
                self.assertEqual([sum('/'+kind+'/' in x for x in calls) for kind in ('ref','commits','blobs','trees')],[4,1,1,3])
                state[0]=False
                self.assertEqual(json.loads(entry.handler(page_args)),REFUSED)
                state[0]=True
                self.assertFalse(running())
                self.assertEqual(json.loads(entry.handler(page_args)),REFUSED)
                self.assertEqual(fixture.calls(),calls)
            self.assertIsNone(native.snapshot_registration(TOOL_NAME,scope=scope))
            self.assertEqual(json.loads(entry.handler(page_args)),REFUSED)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_REVOKED"):read(f.grant,page_args)
        self.assertEqual(fixture.calls(),calls)
        print("PASS_CURRENT_COMPOSITION_CHILDREN=9 HEAD=4 COMMIT=1 BLOB=1 TREE=3 ZERO_EXTRA_AFTER_REVOKE",flush=True)


if __name__ == "__main__":
    unittest.main()
