"""DEV only: exact SDK request assembly excerpts, not installed SDK or inference."""
from __future__ import annotations
import ast
import copy
import hashlib
import json
import logging
import os
import sys
import textwrap
import unittest
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch
import httpx
import pydantic
from typing_extensions import override

ROOT = Path(__file__).resolve().parent
PINS = {
    'build.txt': 'a6f851a9c8b81590d1a2ee74e032fd63ba3f967147380169ee31a47c9130858c',
    'merge.txt': '7ff058ffce1457f1ff9e9b0ee5d5a4844c3274a5b2b0d0eb6be555fc1798f678',
    'send.txt': '147fdc8c66cd2985c9fe5f39abf723848d912b2989cfbb66e4e780d111a9454a',
    'create.txt': '465c59a00d6600216b448acbdd89c54fa067b6d900fb3634384c3b4cef9b865e',
    'json.txt': '6e5f79bae216c2049f5d7fa03f5b6b2bf94300fc09ba361f274e42c68d92102e',
    'bypass.py': '6887046105bd5e666631aa9a0d0a81488392ba8978ede650ae4e31abc36ccbd6',
}
for name, pin in PINS.items():
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == pin, name
for name, pin in {
    'exchange_capture.py': '491a05758ebc4f19562c069e194e8dfe09f4b99d',
    'dispatch_observer.py': '2563f8e315e0c0a613b43b8647fee5a74453c88b',
}.items():
    b = (ROOT.parent / name).read_bytes()
    assert hashlib.sha1(f'blob {len(b)}\0'.encode() + b).hexdigest() == pin
sys.path.insert(0, str(ROOT.parent))
import native_dispatch_excerpt as native
from dispatch_observer import dispatch_with_observation
from bypass import bypass_chat_sdk_request_transform, ESCAPE_HATCH_ENV
# The preceding lifecycle witness used the real dispatcher and only the
# non-SDK bypass branch. Here the exact complete bypass is consumed.
native.bypass_chat_sdk_request_transform = bypass_chat_sdk_request_transform

# SDK dependency doubles are deliberately limited to plain JSON fields.
class Omit:
    def __bool__(self):
        return False
omit = Omit()
class NotGiven:
    pass
not_given = NotGiven()
Body = dict
log = logging.getLogger('sdk-excerpt')
log.setLevel(logging.WARNING)
is_mapping = lambda x: isinstance(x, Mapping)
is_dict = lambda x: isinstance(x, dict)
is_given = lambda x: not isinstance(x, (NotGiven, Omit))
is_httpx2_sync_client = is_httpx2_async_client = lambda x: False

def model_dump(*a, **k):
    raise AssertionError('not in plain JSON scope')

# Compile the unchanged function/class bodies, not the SDK imports.
module = ast.parse((ROOT / 'json.txt').read_text())
module.body = [n for n in module.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
exec(compile(module, 'json.txt', 'exec'), globals())
exec(compile('from __future__ import annotations\n' + (ROOT / 'merge.txt').read_text(), 'merge.txt', 'exec'), globals())
for name in ('build', 'send', 'create'):
    exec(compile('from __future__ import annotations\n' + textwrap.dedent((ROOT / f'{name}.txt').read_text()), name + '.txt', 'exec'), globals())

TRANSFORMS = []
def maybe_transform(body, _type):
    # The real typed transform is NOT run. Plain JSON plus omit removal only.
    result = {k: v for k, v in body.items() if not isinstance(v, Omit)}
    TRANSFORMS.append(copy.deepcopy(result))
    return copy.deepcopy(result)

def make_request_options(**opts):
    return opts

completion_create_params = SimpleNamespace(CompletionCreateParamsStreaming=object(), CompletionCreateParamsNonStreaming=object())
ChatCompletion = ChatCompletionChunk = object
Stream = list
validate_response_format = lambda x: None

ENDPOINT = 'https://fixture.invalid/v1/chat/completions'
class SDKShapeDouble:
    # Explicit fixture marker exercises Hermes's SDK branch; no installed SDK.
    __module__ = 'openai.fixture'
    create = create
    _build_request = _build_request
    _send_request = _send_request
    default_query = {}
    timeout = httpx.Timeout(5)
    def __init__(self, client):
        self._client = client
        self.chat = SimpleNamespace(completions=self)
        self.qs = SimpleNamespace(stringify=lambda x: x)
    def _build_headers(self, options, *, retries_taken):
        return httpx.Headers({'content-type': 'application/json'})
    def _auth_query(self, security):
        return {}
    def _prepare_url(self, url):
        assert url == '/chat/completions'
        return httpx.URL(ENDPOINT)
    def _post(self, url, *, body, options, cast_to, stream, stream_cls):
        # Options model, typed response parse and SDK retry loop are doubles.
        opts = SimpleNamespace(json_data=body, extra_json=options['extra_body'],
            security=options['security'], params=options['extra_query'] or {},
            files=None, url=url, method='post', content=None, timeout=options['timeout'])
        req = self._build_request(opts)
        response = self._send_request(req, stream=bool(stream))
        return response.json()

AGENT = SimpleNamespace(api_mode='chat_completions', provider='custom')
MESSAGES = [{'role': 'system', 'content': 'base é'},{'role': 'user', 'content': 'question'}]
TOOLS = [{'type': 'function', 'function': {'name':'find','description':'lecture','parameters':{'type':'object'}}}]

def fixture_body(**kw):
    # Expected literal schema order is independently stated for the tested subset.
    order = ('messages', 'model', 'max_tokens', 'reasoning_effort', 'stream', 'temperature', 'tool_choice', 'tools')
    return json.dumps({k:kw[k] for k in order if k in kw}, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode()

def call(kw, *, disabled=False, client=None):
    sent = []
    def handle(req):
        sent.append(req.content)
        return httpx.Response(200, json={'fixture': True})
    client = client or httpx.Client(transport=httpx.MockTransport(handle))
    sdk = SDKShapeDouble(client)
    before = len(TRANSFORMS)
    original = copy.deepcopy(kw)
    with patch.dict(os.environ, {ESCAPE_HATCH_ENV: '1' if disabled else '0'}):
        result, cap = dispatch_with_observation(native._dispatch_nonstreaming_api_request,
           AGENT, kw, make_client=lambda *a, **k: sdk, endpoint=ENDPOINT, dedicated=True)
    assert kw == original
    assert len(TRANSFORMS) == before + 1
    assert client.event_hooks == {'request': [], 'response': []}
    client.close()
    return result, cap, sent, TRANSFORMS[-1]

class WireTests(unittest.TestCase):
    def assertBody(self, kw, expected, *, disabled=False):
        result, cap, sent, typed = call(kw, disabled=disabled)
        self.assertEqual(result, {'fixture': True})
        self.assertEqual(sent, [expected])
        self.assertEqual(cap['status'], 'OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE')
        self.assertEqual(cap['body'], expected)
        self.assertEqual(cap['body_sha256'], hashlib.sha256(expected).hexdigest())
        self.assertIs(cap['authority_granted'], False)
        return typed
    def test_plain_no_tools_on_off(self):
        kw = dict(model='local',messages=MESSAGES,max_tokens=8,stream=False)
        expected = fixture_body(**kw)
        self.assertEqual(self.assertBody(kw,expected)['messages'], [])
        self.assertEqual(self.assertBody(kw,expected,disabled=True)['messages'], MESSAGES)
    def test_f29_tools_and_section_on_off(self):
        for section in ('', '\nSKILL-DEV\n', ''):
            kw = dict(model='local',messages=[{'role':'system','content':'base é'+section},MESSAGES[1]],
                max_tokens=8,reasoning_effort='medium',stream=False,temperature=0,tool_choice='auto',tools=TOOLS)
            typed = self.assertBody(kw,fixture_body(**kw))
            self.assertEqual((typed['messages'],typed['tools']),([],[]))
            self.assertBody(kw,fixture_body(**kw),disabled=True)
    def test_explicit_empty_tools_not_omitted(self):
        kw = dict(model='local',messages=MESSAGES,stream=False,tools=[])
        self.assertBody(kw,fixture_body(**kw))
        self.assertBody(kw,fixture_body(**kw),disabled=True)
    def test_extra_body_priority_changes_frozen_pin(self):
        base = dict(model='local',messages=MESSAGES,stream=False,tools=TOOLS,tool_choice='auto')
        override = [{'role':'user','content':'other'}]
        kw = dict(base,extra_body={'messages':override,'tools':[]})
        actual = fixture_body(**dict(base,messages=override,tools=[]))
        self.assertNotEqual(hashlib.sha256(actual).digest(),hashlib.sha256(fixture_body(**base)).digest())
        self.assertBody(kw,actual)
        self.assertBody(kw,actual,disabled=True)
    def test_extra_body_changes_stream_pin_not_execution_authority(self):
        base = dict(model='local',messages=MESSAGES,stream=False)
        actual = fixture_body(**dict(base,stream=True))
        self.assertNotEqual(actual,fixture_body(**base))
        self.assertBody(dict(base,extra_body={'stream':True}),actual)
    def test_query_endpoint_mismatch_is_unknown(self):
        result, cap, sent, _ = call(dict(model='local',messages=MESSAGES,stream=False,extra_query={'fixture':'x'}))
        self.assertEqual(result,{'fixture':True})
        self.assertEqual(len(sent),1)
        self.assertEqual(cap['status'],'UNKNOWN')
        self.assertEqual(cap['reason'],'UNSUPPORTED_REQUEST')
    def test_nonfinite_before_send_then_fresh_call(self):
        sent=[]
        def handle(req):
            sent.append(req.content)
            return httpx.Response(200,json={'fixture':True})
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            sdk=SDKShapeDouble(client)
            def run(kw):
                return dispatch_with_observation(native._dispatch_nonstreaming_api_request,AGENT,kw,
                   make_client=lambda *a,**k:sdk,endpoint=ENDPOINT,dedicated=True)
            with patch.dict(os.environ,{ESCAPE_HATCH_ENV:'0'}):
                with self.assertRaises(ValueError):
                    run(dict(model='local',messages=MESSAGES,stream=False,temperature=float('nan')))
                self.assertEqual(sent,[])
                self.assertEqual(client.event_hooks,{'request':[],'response':[]})
                kw=dict(model='local',messages=MESSAGES,stream=False)
                result,cap=run(kw)
                self.assertEqual(sent,[fixture_body(**kw)])
                self.assertEqual(cap['body'],sent[0])
                self.assertEqual(client.event_hooks,{'request':[],'response':[]})

if __name__ == '__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'HTTPX',httpx.__version__,flush=True)
    unittest.main(verbosity=2)
