import hashlib
import json
import unittest
import httpx
from tools import m01_context_fixture as f

PROMPT = 'Synthetic été / 雪'
VALUE = 'SYNTH-ONLY-042'
MODEL = 'fixture'


def body():
    return {'model': MODEL, 'stream': False, 'max_tokens': 1024,
            'messages': [{'role': 'system', 'content': 'Fixture only'},
                         {'role': 'user', 'content': PROMPT}],
            'tools': [{'type': 'function', 'function': {'name': 'lookup',
                       'parameters': {'type': 'object'}}}]}


def pair():
    first = body()
    second = json.loads(json.dumps(first))
    second['max_tokens'] = 512
    second['messages'] += [
        {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'call_1', 'type': 'function', 'function': {
                'name': 'lookup', 'arguments': '{"lot":"TEST-042"}'}}]},
        {'role': 'tool', 'tool_call_id': 'call_1', 'content': VALUE}]
    return first, second


def expected(b):
    return f._chat_body(b, prompt=PROMPT, expected_model=MODEL,
                        output_budget=1024, tool_value=VALUE)[1]


def raw_hash(raw):
    return hashlib.sha256(raw).hexdigest()


class CountBodyPinTests(unittest.TestCase):
    def test_exact_two_count_requests_and_raw_inference_pin(self):
        first, second = pair()
        captured = []
        def serve(req):
            self.assertEqual(req.url.path, f.COUNT_PATH)
            captured.append(req.content)
            return httpx.Response(200, json={'object': 'response.input_tokens',
                                             'input_tokens': 64000+100*(len(captured)-1)})
        with httpx.Client(base_url='http://fixture.invalid', transport=httpx.MockTransport(serve)) as client:
            result = f.check_tool_turn_budget(lambda path, b: client.post(path, json=b).json(),
                first, second, prompt=PROMPT, expected_model=MODEL, tool_name='lookup',
                tool_value=VALUE, slot=65536, initial_output_budget=1024,
                final_output_budget=512, guard=128)
        self.assertEqual(result['status'], 'TWO_TURN_BUDGET_FITS_UNQUALIFIED')
        self.assertEqual(len(captured), 2)
        for b, raw, key in zip((first, second), captured, ('initial_body_sha256','continuation_body_sha256')):
            p = f.pin_observed_chat_count_body(raw, expected_body_sha256=result[key])
            self.assertEqual(p['body_sha256'], result[key])
            self.assertEqual(p['wire_body_sha256'], raw_hash(raw))
            self.assertFalse(p['qualified'])
            request = httpx.Request('POST','http://fixture.invalid/v1/chat/completions', json=json.loads(raw))
            self.assertEqual(raw_hash(request.content), p['wire_body_sha256'])
        with self.assertRaises(ValueError):
            f.pin_observed_chat_count_body(captured[1], expected_body_sha256=result['initial_body_sha256'])

    def test_canonical_equality_does_not_replace_raw_pin(self):
        b=body(); pin=expected(b)
        a=json.dumps(b,ensure_ascii=False,separators=(',',':')).encode()
        c=json.dumps(b,ensure_ascii=True,sort_keys=True,indent=2).encode()
        x=f.pin_observed_chat_count_body(a,expected_body_sha256=pin)
        y=f.pin_observed_chat_count_body(c,expected_body_sha256=pin)
        self.assertEqual(x['body_sha256'],y['body_sha256'])
        self.assertNotEqual(x['wire_body_sha256'],y['wire_body_sha256'])

    def test_final_overrides_not_hidden_by_pretransform_pin(self):
        b=body(); pin=expected(b)
        for changed in (dict(b,stream=True),dict(b,tools=[]),
                        dict(b,messages=[{'role':'user','content':'changed'}]),
                        dict(b,max_tokens=1),dict(b,temperature=0.1)):
            with self.subTest(changed=changed), self.assertRaisesRegex(ValueError,'differs'):
                f.pin_observed_chat_count_body(httpx.Request('POST','http://fixture.invalid',json=changed).content,
                                              expected_body_sha256=pin)

    def test_duplicate_keys_cannot_collapse_to_expected_object(self):
        b=body(); pin=expected(b)
        raw=json.dumps(b,separators=(',',':')).encode()
        for bad in (b'{"stream":true,'+raw[1:],
                    raw.replace(b'"role":"system"',b'"role":"other","role":"system"'),
                    raw.replace(b'"stream":false',b'"stre\\u0061m":true,"stream":false')):
            self.assertEqual(json.loads(bad),b)
            with self.assertRaisesRegex(ValueError,'invalid captured'):
                f.pin_observed_chat_count_body(bad,expected_body_sha256=pin)

    def test_malformed_nonfinite_and_nonobjects_refused(self):
        pin=expected(body())
        for bad in (b'[]',b'{',b'\xff',b'{"x":NaN}',b'{"x":1e309}',
                    b'{"x":"\\ud800"}',b'{"x":Infinity}'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                f.pin_observed_chat_count_body(bad,expected_body_sha256=pin)

    def test_bounds_and_pin_required(self):
        raw=json.dumps(body()).encode(); pin=expected(body())
        for bad in (b'',bytearray(raw),b' '* (f.MAX_CHAT_BYTES+1)):
            with self.assertRaises(ValueError):
                f.pin_observed_chat_count_body(bad,expected_body_sha256=pin)
        for invalid in (None,'',pin.upper(),'0'*64):
            with self.assertRaises(ValueError):
                f.pin_observed_chat_count_body(raw,expected_body_sha256=invalid)

    def test_no_body_or_authority_in_result(self):
        b=body(); result=f.pin_observed_chat_count_body(json.dumps(b).encode(),expected_body_sha256=expected(b))
        self.assertEqual(set(result),{'scope','qualified','body_sha256','wire_body_sha256'})
        self.assertFalse(result['qualified'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
