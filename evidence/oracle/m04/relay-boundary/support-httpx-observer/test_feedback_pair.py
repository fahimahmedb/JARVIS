"""New B/E caller seam composition. No SDK/model/network or native authority."""
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import os
import sys
import unittest
import httpx
from dispatch_observer import dispatch_with_observation
from exchange_capture import observe_one_http_exchange
from m02_feedback_exchange import IDENTITY, bind_feedback_exchange, check_revision_request
from native_dispatch_excerpt import _dispatch_nonstreaming_api_request

HERE = Path(__file__).parent
for filename, size, expected in (
        ('label_excerpt.py.txt', 84, '2de7497daccd6d2fac324be5bd88528623cdefb20afe9cfd87a569f7e2e79eb3'),
        ('attempt_excerpt.py.txt', 631, '168f44112863788947f3da06a1e3b7f422e0fdc0c3a36bf5ce9a4125c57c4f24')):
    source = (HERE / filename).read_bytes()
    assert len(source) == size and sha256(source).hexdigest() == expected
    exec(compile(source, filename, 'exec'), globals())

URL = 'https://fixture.invalid/v1/chat/completions'
MODEL = 'jarvis-qwen35-4b'
RAW = b'{"model":"jarvis-qwen35-4b","messages":[{"role":"user","content":"fixture"}],"max_tokens":128,"stream":false}'
ENTITY = b'{"object":"chat.completion","model":"jarvis-qwen35-4b","choices":[{"index":0,"finish_reason":"stop","message":{"role":"assistant","content":" [\\"Z\\"]\\n"}}]}'
TEXT = b' ["Z"]\n'
FEEDBACK = 'REVISE: VALUE_BELOW_REFERENCE'
REV_RAW = b'{"model":"jarvis-qwen35-4b","messages":[{"role":"user","content":"fixture"},{"role":"assistant","content":" [\\"Z\\"]\\n"},{"role":"user","content":"REVISE: VALUE_BELOW_REFERENCE"}],"max_tokens":96,"stream":false}'
REV_ENTITY = b'{"object":"chat.completion","model":"jarvis-qwen35-4b","choices":[{"index":0,"finish_reason":"stop","message":{"role":"assistant","content":"[\\"X\\",\\"Y\\"]"}}]}'
REV_TEXT = b'["X","Y"]'


def expected(raw=RAW, text=TEXT, turn=0):
    # Predeclared fixture expectations, never from the observed response.
    return Attempt('fixture-mission', 'fixture-run', 'fixture-attempt', 'E',
                   'a' * 64, turn, digest(raw), digest(text))


def identity(record):
    return tuple(getattr(record, n) for n in IDENTITY)


class CountedStream(httpx.SyncByteStream):
    def __init__(self, data):
        self.data = data
        self.reads = self.closes = 0

    def __iter__(self):
        self.reads += 1
        yield self.data

    def close(self):
        self.closes += 1


class TestFeedbackPair(unittest.TestCase):
    def invoke(self, *, raw=RAW, entity=ENTITY, record=None, pair_mode=True,
               identity_override=None, after_response=None, stream=False,
               extra_post=False, status=200, dedicated=True):
        record = expected() if record is None else record
        trace = dict(factory=[], requests=[], responses=[], streams=[], hook_state=[])
        sentinel = object()

        def handler(req):
            trace['requests'].append(req)
            self.assertEqual(req.content, raw)
            payload = CountedStream(entity)
            trace['streams'].append(payload)
            res = httpx.Response(status, stream=payload)
            trace['responses'].append(res)
            return res

        def existing_response_hook(res):
            # Native HTTPX invokes response hooks before its usual read.
            trace['hook_state'].append((res.is_stream_consumed, res.is_closed))
            if after_response is not None:
                after_response(res)

        client = httpx.Client(transport=httpx.MockTransport(handler),
                              event_hooks={'response': [existing_response_hook]})
        self.addCleanup(client.close)

        class SDKDouble:
            def create(self, **kw):
                request = client.build_request('POST', URL, json=kw,
                                               headers={'authorization': 'Bearer synthetic-secret'})
                response = client.send(request, stream=stream)
                if stream:
                    self.response = response
                    return sentinel
                # Explicit stand-in for SDK parsing, no SDK installed.
                response.json()
                if extra_post:
                    client.post(URL, json=kw).json()
                return sentinel

        sdk = SDKDouble()
        facade = SimpleNamespace(_client=client, chat=SimpleNamespace(completions=sdk))
        agent = SimpleNamespace(api_mode='chat_completions', provider='fixture')

        def factory(*args, **kwargs):
            trace['factory'].append((args, kwargs))
            return facade

        kwargs = dict(make_client=factory, endpoint=URL, dedicated=dedicated)
        if pair_mode:
            kwargs['feedback_identity'] = identity(record) if identity_override is None else identity_override
        result, cap = dispatch_with_observation(_dispatch_nonstreaming_api_request,
                                                agent, json.loads(raw), **kwargs)
        self.assertIs(result, sentinel)
        self.assertEqual(trace['factory'], [(('chat_completion_request',), {})])
        self.assertEqual(client.event_hooks, {'request': [], 'response': [existing_response_hook]})
        self.assertFalse(client.is_closed)
        self.assertEqual(len(trace['requests']), 2 if extra_post else 1)
        if stream:
            self.addCleanup(sdk.response.close)
        return cap, trace

    def bind(self, cap, record=None, entity=ENTITY, **changes):
        self.assertEqual(cap['status'], 'OBSERVED_BUFFERED_FEEDBACK_PAIR')
        pair = cap['pair']
        opts = dict(expected_url=URL, expected_envelope_sha256=digest(entity), model=MODEL,
                    well_formed=well_formed, allowed=True, dispatched=0)
        opts.update(changes)
        return bind_feedback_exchange(pair.request_capture, pair.response,
                                      expected() if record is None else record, **opts)

    def test_existing_request_only_mode_unchanged(self):
        cap, trace = self.invoke(pair_mode=False)
        self.assertEqual(cap, {'status': 'OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE',
                               'body': RAW, 'body_sha256': digest(RAW),
                               'interpretation': 'UNKNOWN', 'authority_granted': False})
        self.assertNotIn('pair', cap)  # legacy seam could not feed B/E adapter
        print('LEGACY_REQUEST_ONLY_NO_RESPONSE_PAIR', flush=True)

    def test_actual_objects_and_native_read_then_bind(self):
        cap, trace = self.invoke()
        pair = cap['pair']
        self.assertIs(pair.request_capture.request, trace['requests'][0])
        self.assertIs(pair.response, trace['responses'][0])
        self.assertIs(pair.response.request, pair.request_capture.request)
        self.assertEqual(trace['hook_state'], [(False, False)])
        self.assertEqual((trace['streams'][0].reads, trace['streams'][0].closes), (1, 1))
        bound = self.bind(cap)
        self.assertEqual(bound['status'], 'BOUND')
        self.assertEqual(bound['text'], TEXT)
        self.assertEqual(bound['delivered'], expected())
        self.assertEqual(bound['envelope_sha256'], digest(ENTITY))
        self.assertFalse(bound['execution_authorized'])
        self.assertNotIn('synthetic-secret', repr(cap))
        self.assertNotIn(URL, repr(cap))
        self.assertNotIn('fixture-mission', repr(cap))
        print('PAIR_ACTUAL_OBJECTS_BOUND_NO_EXTRA_SEND', flush=True)

    def test_two_existing_dispatches_feed_revision_contract(self):
        first, _ = self.invoke()
        r1 = self.bind(first)
        next_record = expected(REV_RAW, REV_TEXT, 1)
        second, _ = self.invoke(raw=REV_RAW, entity=REV_ENTITY, record=next_record)
        r2 = self.bind(second, record=next_record, entity=REV_ENTITY)
        self.assertEqual(r2['status'], 'BOUND')
        match = check_revision_request(first['pair'].request_capture, r1,
                                       second['pair'].request_capture, feedback_text=FEEDBACK,
                                       initial_output_budget=128, final_output_budget=96)
        self.assertEqual(match['status'], 'REVISION_BODY_MATCH')
        self.assertEqual(match['revision_prompt_sha256'], digest(REV_RAW))
        self.assertFalse(match['execution_authorized'])
        # No consume, no evaluator reference, no model dispatch authorization.

    def test_unread_stream_not_read_or_closed_by_observer(self):
        cap, trace = self.invoke(stream=True)
        self.assertEqual(cap, {'status': 'UNKNOWN', 'reason': 'FEEDBACK_PAIR_UNBOUND'})
        self.assertEqual((trace['streams'][0].reads, trace['streams'][0].closes), (0, 0))
        self.assertFalse(trace['responses'][0].is_closed)

    def test_late_response_request_or_status_change(self):
        def swap(res):
            res.request = httpx.Request('POST', URL, content=RAW)
        def status(res):
            res.status_code = 201
        for mutate in (swap, status):
            cap, _ = self.invoke(after_response=mutate)
            self.assertEqual(cap, {'status': 'UNKNOWN', 'reason': 'FEEDBACK_PAIR_UNBOUND'})

    def test_cross_attempt_and_independent_envelope_pin_remain_required(self):
        cap, _ = self.invoke()
        self.assertEqual(self.bind(cap, replace(expected(), attempt='different'))['status'], 'ATTEMPT_DRIFT')
        self.assertEqual(self.bind(cap, expected_envelope_sha256=None)['status'], 'UNBOUND_EXCHANGE')
        self.assertEqual(self.bind(cap, expected_envelope_sha256='0'*64)['status'], 'ENVELOPE_PIN_DRIFT')
        self.assertEqual(self.bind(cap, allowed=False)['status'], 'STOP')

    def test_late_entity_change_not_self_authenticated(self):
        def modify(res):
            res.read()  # existing response hook, not observer
            res._content = ENTITY + b' '
        cap, _ = self.invoke(after_response=modify)
        self.assertEqual(cap['status'], 'OBSERVED_BUFFERED_FEEDBACK_PAIR')
        self.assertEqual(self.bind(cap)['status'], 'ENVELOPE_PIN_DRIFT')

    def test_extra_post_or_bad_identity_does_not_fabricate_pair(self):
        cap, _ = self.invoke(extra_post=True)
        self.assertEqual(cap['status'], 'UNKNOWN')
        self.assertNotIn('pair', cap)
        cap, _ = self.invoke(identity_override=('invalid',))
        self.assertEqual(cap['status'], 'UNKNOWN')
        self.assertNotIn('pair', cap)
        cap, _ = self.invoke(dedicated=False)
        self.assertEqual(cap['status'], 'UNKNOWN')

    def test_single_take_after_scope_and_no_response_reference_left_in_observer(self):
        with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=ENTITY))) as client:
            with observe_one_http_exchange(client, endpoint=URL, dedicated=True,
                                           feedback_identity=identity(expected())) as obs:
                res = client.post(URL, content=RAW, headers={'content-type': 'application/json'})
                self.assertEqual(obs.take()['reason'], 'SCOPE_OPEN')
            cap = obs.take()
            self.assertIs(cap['pair'].response, res)
            self.assertEqual(obs.take()['reason'], 'ALREADY_TAKEN')
            self.assertIsNone(obs._feedback_pair)
            self.assertIsNone(obs._body)

    def test_error_response_no_pair(self):
        cap, _ = self.invoke(status=503)
        self.assertEqual(cap['status'], 'UNKNOWN')
        self.assertNotIn('pair', cap)


if __name__ == '__main__':
    print('PRIMARY', os.getpid(), sys.version.split()[0], 'HTTPX', httpx.__version__, flush=True)
    unittest.main(verbosity=2)
