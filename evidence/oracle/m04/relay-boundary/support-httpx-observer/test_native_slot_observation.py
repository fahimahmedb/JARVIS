"""DEV composition of actual native checkout/release excerpts and scoped HTTPX observer.
No SDK, actual Hermes agent, network, model, host, authority or STOP qualification.
All sends are explicit synthetic MockTransport calls; not a launch script.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from hashlib import sha1, sha256
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Optional
import json
import os
import re
import sys
import threading
import unittest
import httpx

ROOT = Path(__file__).parent
PINNED = {
    'exchange_capture.py': '491a05758ebc4f19562c069e194e8dfe09f4b99d',
    'dispatch_observer.py': '2563f8e315e0c0a613b43b8647fee5a74453c88b',
    'native_dispatch_excerpt.py': '8ced7ba83a657d057d3f40a364617d0640922d6d',
    'sdk_bypass_excerpt.py': 'ec541fecea508c261ba271b3acb97d60d5e299ac',
    'chat_completion_headers.py': '7bf461aac85dafe9b743c96157568a451cd95cf9',
    'served_model.py': 'f1f1c31eb4f36f7b0c9068ab9d042bc251876e34',
}
EXCERPTS = {
    'reset': '2f70a55fd782454a4cba860276a417bc6c81935b7a5123d5275ff66489fb0a94',
    'slot': '695c27ef7e8815acf2d3d729e883f6c905732cda0e408eaba839086d1a720bf4',
    'create': '59148ccf8e2812ed5a85a3ea627c4ee0ba6ad9bedfd5fc078612c3276d74fd95',
    'lock': '2b9d27f6259a092a938ca172a90eec1e18f846dd719d2393db2e1868d907c36c',
    'image': '01612635f8a310308e87357d3dd2a5e778e12cec9535e43dc48426706762ed80',
    'capture': '5b8d0b9dec343ce70748e40d0361a3110692ccaeb3f2050f7c1e965654cae189',
}
for name, pin in PINNED.items():
    raw = (ROOT / name).read_bytes()
    assert sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == pin, name
    print('PIN_BLOB', name, pin, flush=True)
parts = json.loads((ROOT / 'slot-pins.json').read_text())
assert set(parts) == set(EXCERPTS)
for name, pin in EXCERPTS.items():
    assert sha256(parts[name].encode()).hexdigest() == pin, name
    print('PIN_EXCERPT', name, pin, flush=True)

# Exact M02 capture-only excerpt; binder not exercised again in this witness.
module = ModuleType('m02_feedback_exchange')
module.__dict__.update(dataclass=dataclass, field=field, sha256=sha256, re=re, httpx=httpx)
sys.modules[module.__name__] = module
exec(compile(parts['capture'], 'capture-excerpt', 'exec'), module.__dict__)
from dispatch_observer import dispatch_with_observation
from native_dispatch_excerpt import _dispatch_nonstreaming_api_request
from served_model import install_served_model_capture

# Native source pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64,
# agent/client_lifecycle.py 8c2e7ffc73af1110bd1f86433df8efc861a3fcbd.
_OPENAI_SLOT = '_request_client_cache'
exec(compile(parts['reset'] + 'class NativeSlotExcerpt:\n' + ''.join(parts[n] for n in
             ('lock', 'image', 'slot', 'create')), 'native-slot-excerpt', 'exec'))

URL = 'https://fixture.invalid/v1/chat/completions'
PAIR = 'OBSERVED_BUFFERED_FEEDBACK_PAIR'


def identity(turn):
    return ('mission', 'run', 'attempt', 'E', 'a'*64, turn)


class SDKDouble:
    def __init__(self, client, agent):
        self._client = client
        self.agent = agent
        self.chat = SimpleNamespace(completions=self)

    def is_closed(self):
        return self._client.is_closed

    def create(self, **kw):
        # Synchronous test stand-in only; real SDK transform not run.
        if self.agent.barrier is not None:
            self.agent.barrier.wait(timeout=3)
        response = self._client.post(URL, json=kw)
        if kw.get('fail_after_send'):
            raise RuntimeError('fixture native parser failure')
        return response.json()


class AgentDouble(NativeSlotExcerpt):
    provider = 'custom'
    api_mode = 'chat_completions'
    model = 'fixture'

    def __init__(self, *, shared=None, subclass=False):
        self._client_lock = threading.RLock()
        self._client_kwargs = {'base_url': URL.rsplit('/chat/', 1)[0]}
        if shared is not None:
            self._client_kwargs['http_client'] = shared
        self.subclass = subclass
        self.barrier = None
        self.created, self.requests, self.closed, self.checkouts = [], [], [], []
        self.last_served_model = None

    def _ensure_primary_openai_client(self, *, reason):
        return object()  # explicitly not a native SDK instance

    def handler(self, req):
        body = json.loads(req.content)
        self.requests.append(req)
        tag = body['messages'][-1]['content']
        return httpx.Response(200, json={'tag': tag}, headers={'x-litellm-model-id': tag})

    def _create_openai_client(self, kwargs, *, reason, shared):
        # Construction boundary double, faithful to supplied-http_client vs fresh plain path.
        assert shared is False and kwargs['max_retries'] == 0
        client = kwargs.get('http_client')
        if client is None:
            cls = type('SDKDefaultClientDouble', (httpx.Client,), {}) if self.subclass else httpx.Client
            client = cls(transport=httpx.MockTransport(self.handler))
        wrapper = SDKDouble(client, self)
        install_served_model_capture(self, wrapper)  # real upstream hook
        self.created.append(wrapper)
        return wrapper

    def _close_openai_client(self, client, *, reason, shared):
        assert shared is False
        self.closed.append((client, reason))
        client._client.close()

    def run(self, tag, *, turn=0, observe=True, dedicated=True, fail=False):
        args = {'model': 'fixture', 'messages': [{'role': 'user', 'content': tag}]}
        if fail:
            args['fail_after_send'] = True
        holder = []

        def make(reason):
            c = self._create_request_openai_client(reason=reason, api_kwargs=args)
            holder.append(c)
            self.checkouts.append(c)
            return c

        success = False
        try:
            if observe:
                result, capture = dispatch_with_observation(
                    _dispatch_nonstreaming_api_request, self, args, make_client=make,
                    endpoint=URL, dedicated=dedicated, feedback_identity=identity(turn))
            else:
                result = _dispatch_nonstreaming_api_request(self, args, make_client=make)
                capture = None
            success = True
            return result, capture, holder[0]
        finally:
            if holder:
                # Real caller releases after dispatch_with_observation has detached.
                assert not any(getattr(h, '_jarvis_dev_exchange_observer', None)
                               for hooks in holder[0]._client.event_hooks.values() for h in hooks)
                self._close_request_openai_client(holder[0], reason='request_complete' if success
                                                   else 'request_error_cleanup')

    def cleanup(self):
        for c in self.created:
            if not c._client.is_closed:
                c._client.close()


class TestNativeSlotObservation(unittest.TestCase):
    def agent(self, **kwargs):
        a = AgentDouble(**kwargs)
        self.addCleanup(a.cleanup)
        return a

    def assert_pair(self, cap, req, tag, turn):
        self.assertEqual(cap['status'], PAIR)
        self.assertFalse(cap['authority_granted'])
        pair = cap['pair']
        self.assertIs(pair.request_capture.request, req)
        self.assertIs(pair.response.request, req)
        self.assertEqual(pair.request_capture.identity, identity(turn))
        self.assertEqual(pair.response.json(), {'tag': tag})
        self.assertTrue(pair.response.is_closed)
        return pair

    def test_sequential_reuse_with_interleaved_unobserved_dispatch(self):
        a = self.agent()
        result, cap, first = a.run('first')
        pair = self.assert_pair(cap, a.requests[0], 'first', 0)
        self.assertEqual(result, {'tag': 'first'})
        self.assertEqual(a.last_served_model, 'first')
        initial_hooks = {k: list(v) for k,v in first._client.event_hooks.items()}
        self.assertEqual(len(initial_hooks['response']), 1)
        self.assertEqual(initial_hooks['request'], [])
        self.assertFalse(a._request_slot(_OPENAI_SLOT)['in_use'])
        _, no_cap, unobserved = a.run('unobserved', observe=False)
        self.assertIsNone(no_cap)
        self.assertIs(unobserved, first)
        result2, cap2, second = a.run('second', turn=1)
        self.assertIs(second, first)
        new = self.assert_pair(cap2, a.requests[2], 'second', 1)
        self.assertIsNot(new.request_capture.request, pair.request_capture.request)
        self.assertIsNot(new.response, pair.response)
        self.assertEqual(pair.response.json(), {'tag': 'first'})
        self.assertEqual(result2, {'tag': 'second'})
        self.assertEqual(a.last_served_model, 'second')
        self.assertEqual(second._client.event_hooks, initial_hooks)
        self.assertEqual(len(a.created), 1)
        self.assertEqual(len(a.requests), 3)
        self.assertEqual(a.closed, [])
        print('REUSE_SAME_SLOT_THREE_DISPATCHES_TWO_DISTINCT_PAIRS_ONE_EXISTING_HOOK', flush=True)

    def test_overlapping_native_checkout_is_distinct_with_fresh_httpx(self):
        a = self.agent()
        a.barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(a.run, 'left', turn=0)
            right = pool.submit(a.run, 'right', turn=1)
            l, r = left.result(timeout=5), right.result(timeout=5)
        self.assertIsNot(l[2], r[2])
        self.assertIsNot(l[2]._client, r[2]._client)
        by_tag = {json.loads(req.content)['messages'][-1]['content']: req for req in a.requests}
        self.assert_pair(l[1], by_tag['left'], 'left', 0)
        self.assert_pair(r[1], by_tag['right'], 'right', 1)
        self.assertEqual(len(a.created), 2)
        self.assertEqual(len(a.requests), 2)
        self.assertEqual(len(a.closed), 1)
        self.assertTrue(a.closed[0][0]._client.is_closed)
        self.assertFalse(a._request_slot(_OPENAI_SLOT)['in_use'])
        print('NATIVE_OVERLAP_DISTINCT_WRAPPERS_AND_HTTPX_ONE_POST_EACH', flush=True)

    def test_injected_shared_httpx_not_proven_dedicated_by_native_slot(self):
        # Deliberately adversarial fixture: native slot chooses two wrappers,
        # but their supplied HTTPX object is identical. No new permission.
        shared = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={})))
        self.addCleanup(shared.close)
        a = self.agent(shared=shared)
        left = a._create_request_openai_client(reason='chat_completion_request')
        right = a._create_request_openai_client(reason='chat_completion_request')
        self.assertIsNot(left, right)
        self.assertIs(left._client, right._client)
        # A caller correctly declining dedicated observation still dispatches once.
        a._close_request_openai_client(left, reason='request_complete')
        result, cap, reused = a.run('shared-unknown', dedicated=False)
        self.assertIs(reused, left)
        self.assertEqual(result, {})
        self.assertEqual(cap['status'], 'UNKNOWN')
        self.assertNotIn('pair', cap)
        a._close_request_openai_client(right, reason='request_complete')
        self.assertTrue(shared.is_closed)
        print('DISTINCT_SDK_WRAPPERS_CAN_SHARE_HTTPX_DO_NOT_INFER_DEDICATED', flush=True)

    def test_sdk_subclass_fallback_is_not_silently_admitted(self):
        a = self.agent(subclass=True)
        result, cap, wrapper = a.run('subclass')
        self.assertEqual(result, {'tag': 'subclass'})
        self.assertIsNot(type(wrapper._client), httpx.Client)
        self.assertEqual(cap, {'status': 'UNKNOWN', 'reason': 'CLIENT_NOT_ADMITTED_FOR_OBSERVATION'})
        self.assertEqual(len(a.requests), 1)
        print('SUBCLASS_UNKNOWN_NO_TRANSPORT_REPLACEMENT', flush=True)

    def test_error_releases_existing_slot_and_next_dispatch_uses_fresh_client(self):
        a = self.agent()
        with self.assertRaisesRegex(RuntimeError, 'fixture native parser failure'):
            a.run('failure', fail=True)
        self.assertEqual(len(a.requests), 1)
        self.assertEqual(len(a.closed), 1)
        self.assertEqual(a.closed[0][1], 'request_error_cleanup')
        self.assertTrue(a.closed[0][0]._client.is_closed)
        self.assertIsNone(a._request_slot(_OPENAI_SLOT)['client'])
        _, cap, next_client = a.run('next')
        self.assertIsNot(next_client, a.closed[0][0])
        self.assert_pair(cap, a.requests[1], 'next', 0)
        self.assertEqual(len(a.requests), 2)
        print('ERROR_CLEANUP_NATIVE_NO_OBSERVER_RETRY_NEXT_FRESH_CLIENT', flush=True)


if __name__ == '__main__':
    print('PRIMARY', os.getpid(), sys.version.split()[0], 'HTTPX', httpx.__version__, flush=True)
    unittest.main(verbosity=2)
