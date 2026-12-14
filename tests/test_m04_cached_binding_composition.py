"""DEV composition of existing reader/controller/binding and frozen wire checks.

Uses the existing seven synthetic document shapes and real synthetic gh children.
Registry and wire dispatch are explicit doubles; never a model or live controller.
"""
import copy
import json
import os
import sys
import unittest
from contextlib import contextmanager
from types import SimpleNamespace

import test_m04_verified_tree_cache as fixture
from jarvis.core import Refusal
from jarvis.hermes_document import bind_document_tool, TOOL_NAME, TOOLSET
from jarvis.m04_controller import guarded_document_controller
from jarvis.model import strict_json

# Dedented exact DEV_SCRIPT L97-100 / L71-74 from support 96255790164d5f3c3fa9d73bc5b8cb880e4f5470.
PIN = '''need([t["function"]["name"] for t in defs]==[TOOL_NAME],"PRE_AGENT_ALLOWLIST")
props=defs[0]["function"]["parameters"]["properties"]
need(props["path"]["enum"]==list(dict(grant.sources)) and props["commit"]["enum"]==[grant.commit],"PRE_AGENT_GRANT_PIN")
defs_wire=json.dumps(defs,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
'''
WIRE = '''body=strict_json(req.content)
need(type(body) is dict,"BODY_TYPE")
need(body.get("model")=="jarvis-qwen35-4b" and not body.get("stream",False),"ALIAS_STREAM")
need(json.dumps(body.get("tools"),sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)==defs_wire,"EXACT_DOCUMENT_ALLOWLIST")
'''


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def fnv(value):
    h = 2166136261
    for c in value.encode():
        h = ((h ^ c) * 16777619) & 0xffffffff
    return h


def freeze(defs, grant):
    ns = dict(need=need, defs=defs, grant=grant, TOOL_NAME=TOOL_NAME, json=json)
    exec(PIN, ns)
    return ns['defs_wire']


def validate_wire(content, frozen):
    exec(WIRE, dict(need=need, req=SimpleNamespace(content=content),
                    defs_wire=frozen, strict_json=strict_json, json=json))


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


class CompositionTests(unittest.TestCase):
    def test_existing_budget_binding_wire_and_revocation(self):
        self.assertEqual((len(PIN), fnv(PIN)), (352, 0x7c9c6de1))
        self.assertEqual((len(WIRE), fnv(WIRE)), (304, 0x221a345e))
        f = fixture.MissionBudgetTests('test_identical_25_requests_budget_red_then_green')
        f.setUp()
        self.addCleanup(f.doCleanups)
        n = NativeDouble()
        scope = str(f.f.root / 'session')
        state = [True]
        refusal = {'error': 'DOCUMENT_READ_REFUSED'}
        with guarded_document_controller(**f.options, is_running=lambda: state[0]) as (read, running):
            with bind_document_tool(n, scope=scope, grant=f.grant,
                                    result_reader=read, is_running=running):
                entry = n.snapshot_registration(TOOL_NAME, scope=scope)
                defs = [{'type': 'function', 'function': entry.schema}]
                frozen = freeze(defs, f.grant)
                def raw(tools):
                    return json.dumps({'model': 'jarvis-qwen35-4b', 'stream': False,
                                       'tools': tools}).encode()
                def dispatch(content, args):
                    # Stand-in for wire/dispatch; rejected requests never reach handler.
                    validate_wire(content, frozen)
                    return json.loads(entry.handler(args))
                valid = raw(defs)
                # In-place schema mutation after freeze, same-name stale grant.
                props = entry.schema['parameters']['properties']
                original_commit = props['commit']['enum'][0]
                props['commit']['enum'][0] = '0' * 40
                with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
                    dispatch(raw(defs), f.requests[0])
                with self.assertRaisesRegex(RuntimeError, 'PRE_AGENT_GRANT_PIN'):
                    freeze(defs, f.grant)
                props['commit']['enum'][0] = original_commit
                self.assertEqual(f.child_calls(), [])
                out = [dispatch(valid, a) for a in f.requests]
                self.assertEqual(out, f.expected)
                calls = f.child_calls()
                self.assertEqual(len(calls), 107)
                self.assertEqual([sum('/'+kind+'/' in x for x in calls)
                                  for kind in ('ref', 'commits', 'blobs', 'trees')], [50,25,25,7])
                # Warm reader must not weaken wire validation, grant, or scope.
                bad = copy.deepcopy(defs)
                bad[0]['function']['parameters']['properties']['index']['minimum'] = False
                with self.assertRaisesRegex(RuntimeError, 'EXACT_DOCUMENT_ALLOWLIST'):
                    dispatch(raw(bad), f.requests[0])
                with self.assertRaisesRegex(Refusal, 'DUPLICATE_JSON_KEY'):
                    dispatch(valid[:-1] + b',"tools":[]}', f.requests[0])
                self.assertEqual(dispatch(valid, dict(f.requests[0], commit='0'*40)), refusal)
                with n.session_tool_scope(scope + '-foreign'):
                    self.assertEqual(dispatch(valid, f.requests[0]), refusal)
                self.assertEqual(f.child_calls(), calls)
                # Observed external revocation is terminal, even if external state recovers.
                state[0] = False
                self.assertEqual(dispatch(valid, f.requests[0]), refusal)
                state[0] = True
                self.assertFalse(running())
                self.assertEqual(dispatch(valid, f.requests[0]), refusal)
                self.assertEqual(f.child_calls(), calls)
            self.assertIsNone(n.snapshot_registration(TOOL_NAME, scope=scope))
            self.assertEqual(json.loads(entry.handler(f.requests[0])), refusal)
        self.assertFalse(running())
        with self.assertRaisesRegex(Refusal, 'DOCUMENT_REVOKED'):
            read(f.grant, f.requests[0])
        self.assertEqual(f.child_calls(), calls)
        print('PASS_COMPOSED_FIXTURE completed=25/25 equivalent=25/25 children=107 head=50 commit=25 blob=25 tree=7', flush=True)
        print('PASS_NO_CHILD_ON_STALE_WIRE_BOOL_DUPLICATE_WRONG_GRANT_FOREIGN_SCOPE_STOP_CLOSED', flush=True)


if __name__ == '__main__':
    print(f'PID={os.getpid()} PYTHON={sys.version.split()[0]}', flush=True)
    unittest.main(verbosity=2)
