"""Synthetic HTTP transport tests; no native Hermes, server, or network."""
import copy
import json
import unittest
import httpx
import native_no_tool_chat_dev as m


def body():
    return {'model': m.MODEL, 'messages': [{'role': 'system', 'content': m.SOUL+'\n'+m.QA_SYSTEM},
            {'role': 'user', 'content': m.QA_USER}], 'max_tokens': 384, 'tools': [],
            'reasoning_effort': 'none'}


def reply():
    return {'model': m.MODEL, 'choices': [{'finish_reason': 'stop', 'message':
            {'role': 'assistant', 'content': m.EXPECTED}}]}


class WireTests(unittest.TestCase):
    def run_observer(self, request=None, response=None, path='/v1/chat/completions', reason=None):
        seen, counts = [], []
        def handler(req):
            seen.append(req)
            return httpx.Response(200, json=reply() if response is None else response)
        observe, state = m.make_observer(httpx.Client.send, lambda c, b: counts.append(b))
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            req = client.build_request('POST', m.BASE+path, json=body() if request is None else request)
            if reason:
                with self.assertRaisesRegex(RuntimeError, reason):
                    observe(client, req)
            else:
                self.assertEqual(observe(client, req).json(), reply())
            with self.assertRaisesRegex(RuntimeError, 'WIRE_RETRY_OR_SECOND_TURN'):
                observe(client, req)
        return seen, counts, state

    def test_nominal_and_second_turn_denied(self):
        seen, counts, state = self.run_observer()
        self.assertEqual((len(seen), len(counts), state['attempts'], state['responses']), (1,1,1,1))
        self.assertEqual(len(state['request_sha256']),64)

    def test_tool_schema_denied_before_transport(self):
        b=body(); b['tools']=[{'type':'function','function':{'name':'fake'}}]
        seen, counts, state=self.run_observer(request=b,reason='UNADMITTED_TOOL_SCHEMA')
        self.assertEqual((len(seen),len(counts),state['responses']),(0,0,0))

    def test_tool_choice_denied(self):
        b=body(); b['tool_choice']='auto'
        self.assertEqual(len(self.run_observer(request=b,reason='UNADMITTED_TOOL_SCHEMA')[0]),0)

    def test_history_denied(self):
        b=body(); b['messages'].insert(1,{'role':'assistant','content':'old'})
        self.assertEqual(len(self.run_observer(request=b,reason='MESSAGE_SCOPE')[0]),0)

    def test_reasoning_drift_denied(self):
        b=body(); b['reasoning_effort']='medium'
        self.assertEqual(len(self.run_observer(request=b,reason='REASONING_PROFILE_DRIFT')[0]),0)

    def test_tool_response_denied_before_return(self):
        r=reply(); r['choices'][0]['message']['tool_calls']=[{'id':'fake','type':'function'}]
        seen, _, state=self.run_observer(response=r,reason='UNADMITTED_RESPONSE_TOOL_CALL')
        self.assertEqual((len(seen),state['responses']),(1,0))

    def test_legacy_function_call_denied(self):
        r=reply(); r['choices'][0]['message']['function_call']={'name':'fake'}
        self.assertEqual(self.run_observer(response=r,reason='UNADMITTED_RESPONSE_TOOL_CALL')[2]['responses'],0)

    def test_provider_error_denied(self):
        r=reply(); r['error']={'message':'provider error'}
        self.assertEqual(self.run_observer(response=r,reason='PROVIDER_ERROR')[2]['responses'],0)

    def test_response_refusal_denied(self):
        r=reply(); r['choices'][0]['message']['refusal']='refused'
        self.assertEqual(self.run_observer(response=r,reason='MODEL_REFUSAL')[2]['responses'],0)

    def test_wrong_destination_latches(self):
        self.assertEqual(len(self.run_observer(path='/wrong',reason='WIRE_DESTINATION')[0]),0)

    def test_wrong_answer_denied(self):
        r=reply(); r['choices'][0]['message']['content']='WRONG'
        self.assertEqual(self.run_observer(response=r,reason='SYNTHETIC_REPLY_MISMATCH')[2]['responses'],0)

    def test_duplicate_and_nonfinite_json(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}'):
            with self.assertRaises(RuntimeError): m.decode_object(raw,1000)

    def test_count_endpoint_actual_httpx_response(self):
        seen=[]
        def handler(req):
            seen.append(str(req.url)); return httpx.Response(200,json={'tokens':[1,2]})
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(m.count_json(httpx.Client.send,client,'/tokenize',{}),{'tokens':[1,2]})
            with self.assertRaisesRegex(RuntimeError,'COUNT_ENDPOINT'):
                m.count_json(httpx.Client.send,client,'/v1/chat/completions',{})
        self.assertEqual(seen,[m.BASE+'/tokenize'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
