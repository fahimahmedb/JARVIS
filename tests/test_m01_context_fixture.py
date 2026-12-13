import json
import unittest
from tools import m01_context_fixture as fixture

SEED = 'a' * 64
TOOL_INSTRUCTION = 'Use the permitted synthetic receipt lookup for TEST-042.'
TOOL_VALUE = 'TOOL-ONLY-4b25f7'


def build(rows=10, seed=SEED):
    return fixture.make_fixture(seed, rows, TOOL_INSTRUCTION, TOOL_VALUE)


def surrogate(prompt):
    # Synthetic test counter only, NOT Qwen tokenization.
    return 40 * prompt.count('\nCASE ') + 200


class ContextFixtureTests(unittest.TestCase):
    def test_repeatable_distinct_facts_and_tool_oracle_hidden(self):
        a, b = build(), build(seed='b'*64)
        self.assertEqual(a, build())
        self.assertNotEqual(a.prompt_sha256, b.prompt_sha256)
        self.assertEqual(len(set(dict(a.oracle).values())), 4)
        for k, v in a.oracle[:-1]:
            self.assertEqual(a.prompt.count('FACT '+k.upper()+' = '+v), 1)
        self.assertNotIn(TOOL_VALUE, a.prompt)

    def test_facts_are_separated_in_records_not_token_positions(self):
        a = build(100)
        positions = [a.prompt.index('FACT '+k.upper()+' = '+v)/len(a.prompt)
                     for k, v in a.oracle[:-1]]
        for actual, expected in zip(positions, (1/6, 1/2, 5/6)):
            self.assertLess(abs(actual-expected), 0.03)

    def test_native_counter_contract_uses_measured_value_only(self):
        a, p, calls = fixture.calibrate(surrogate, seed=SEED,
            tool_instruction=TOOL_INSTRUCTION, tool_value=TOOL_VALUE,
            slot=65536, output_budget=1024, guard=128)
        self.assertEqual(p, surrogate(a.prompt))
        self.assertGreaterEqual(p, 64000)
        self.assertLess(p+1024+128, 65536)
        self.assertLessEqual(len(calls), fixture.MAX_CALLS)
        self.assertGreater(len(a.prompt), 100000)

    def test_impossible_budget_never_calls_counter(self):
        def forbidden(_):
            self.fail('counter called despite impossible budget')
        with self.assertRaises(ValueError):
            fixture.calibrate(forbidden, seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=2048, guard=0)

    def test_invalid_or_unreachable_counts_fail(self):
        for counter in (lambda _: None, lambda _: 20, lambda _: 1000000):
            with self.subTest(counter=counter), self.assertRaises(ValueError):
                fixture.calibrate(counter, seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                                  tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_nonmonotonic_samples_fail(self):
        vals = iter((60000, 59000))
        with self.assertRaisesRegex(ValueError, 'nonmonotonic'):
            fixture.calibrate(lambda _: next(vals), seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_unstable_final_count_blocks(self):
        vals = iter((64001, 64002))
        with self.assertRaisesRegex(ValueError, 'changed on identical prompt'):
            fixture.calibrate(lambda _: next(vals), seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_answer_needs_actual_tool_and_all_facts(self):
        a = build()
        correct = dict(a.oracle)
        self.assertTrue(fixture.answer_matches(a, json.dumps(correct), observed_tool_value=TOOL_VALUE))
        self.assertFalse(fixture.answer_matches(a, json.dumps(correct), observed_tool_value=None))
        for key in correct:
            bad = dict(correct, **{key: 'wrong'})
            self.assertFalse(fixture.answer_matches(a, json.dumps(bad), observed_tool_value=TOOL_VALUE))

    def test_no_duplicate_extra_or_unparsed_answer(self):
        a = build()
        raw = json.dumps(dict(a.oracle))
        for bad in (raw[:-1]+', "begin": "duplicate"}', raw[:-1]+', "extra": 1}',
                    '```json\n'+raw+'\n```', '[]'):
            self.assertFalse(fixture.answer_matches(a, bad, observed_tool_value=TOOL_VALUE))

    def test_tool_oracle_must_not_be_in_instruction(self):
        with self.assertRaises(ValueError):
            fixture.make_fixture(SEED, 1, 'Return '+TOOL_VALUE, TOOL_VALUE)


class NativeChatBridgeTests(unittest.TestCase):
    def body(self, prompt):
        return {'model': 'jarvis-qwen35-4b', 'stream': False, 'max_tokens': 1024,
                'messages': [{'role': 'system', 'content': 'Synthetic test only'},
                             {'role': 'user', 'content': prompt}],
                'tools': [{'type': 'function', 'function': {'name': 'lookup_receipt',
                           'parameters': {'type': 'object'}}}]}

    def run_bridge(self, post, build=None):
        return fixture.calibrate_chat(post, build or self.body, seed=SEED,
            tool_instruction=TOOL_INSTRUCTION, tool_value=TOOL_VALUE,
            expected_model='jarvis-qwen35-4b', slot=65536, output_budget=1024, guard=128)

    def test_exact_native_count_route_and_complete_body(self):
        calls = []
        def post(path, body):
            self.assertEqual(path, '/v1/chat/completions/input_tokens')
            self.assertEqual(body['tools'][0]['function']['name'], 'lookup_receipt')
            self.assertEqual(body['messages'][0]['content'], 'Synthetic test only')
            calls.append(body)
            return {'object': 'response.input_tokens',
                    'input_tokens': surrogate(body['messages'][1]['content'])}
        f, body, count, digest, trace = self.run_bridge(post)
        self.assertEqual(body, calls[-1])
        self.assertEqual(body, calls[-2])
        self.assertEqual(body['messages'][1]['content'], f.prompt)
        self.assertEqual(count, surrogate(f.prompt))
        self.assertEqual(len(digest), 64)
        self.assertEqual(len(trace), len(calls))

    def test_invalid_body_is_rejected_before_transport(self):
        def forbidden(*_):
            self.fail('unexpected transport call')
        for change in ({'model': 'wrong'}, {'stream': True}, {'max_tokens': 512},
                       {'tools': []}, {'max_completion_tokens': 512},
                       {'messages': [{'role': 'user', 'content': 'not the fixture'}]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_bridge(forbidden, lambda p: dict(self.body(p), **change))
        def leaked(prompt):
            body = self.body(prompt)
            body['messages'][0]['content'] = TOOL_VALUE
            return body
        with self.assertRaises(ValueError):
            self.run_bridge(forbidden, leaked)

    def test_wrong_native_response_is_not_a_count(self):
        for value in ({'input_tokens': 64000}, {'object': 'response.input_tokens', 'input_tokens': True},
                      {'object': 'response.input_tokens', 'input_tokens': 0}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_bridge(lambda *_: value)

    def test_same_fixture_with_changed_chat_body_is_refused(self):
        n = 0
        def build(prompt):
            nonlocal n
            n += 1
            body = self.body(prompt)
            body['messages'][0]['content'] += str(n)
            return body
        with self.assertRaisesRegex(ValueError, 'chat body changed on identical fixture'):
            self.run_bridge(lambda *_: {'object': 'response.input_tokens', 'input_tokens': 64000}, build)

    def test_transport_mutation_is_refused(self):
        def post(_, body):
            body['messages'][0]['content'] += ' changed'
            return {'object': 'response.input_tokens', 'input_tokens': 64000}
        with self.assertRaisesRegex(ValueError, 'chat body changed during native counting'):
            self.run_bridge(post)


class PreambleComparisonTests(unittest.TestCase):
    body = NativeChatBridgeTests.body
    def compare(self, a, b, post):
        return fixture.compare_chat_preambles(post, a, b, prompt='same synthetic task',
            expected_model='jarvis-qwen35-4b', output_budget=1024, tool_value=TOOL_VALUE)

    def test_only_preamble_differs_and_counts_are_native_values(self):
        a,b = self.body('same synthetic task'),self.body('same synthetic task')
        b['messages'][0]['content'] = 'compact'
        calls=[]
        def post(path, body):
            self.assertEqual(path,fixture.COUNT_PATH)
            calls.append(body)
            return {'object':'response.input_tokens','input_tokens':400 if len(calls)==1 else 120}
        r=self.compare(a,b,post)
        self.assertEqual(r['tokens_saved'],280)
        self.assertNotEqual(r['baseline_body_sha256'],r['candidate_body_sha256'])
        self.assertFalse(r['qualified'])

    def test_change_in_tools_or_sampling_blocks_before_call(self):
        a=self.body('same synthetic task')
        for change in ({'temperature':0.5},{'tools':[{'type':'function','function':{'name':'other'}}]}):
            b=dict(self.body('same synthetic task'),**change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.compare(a,b,lambda *_:self.fail('transport called'))

    def test_missing_native_count_blocks(self):
        a=self.body('same synthetic task')
        with self.assertRaises(ValueError):
            self.compare(a,a,lambda *_:{'input_tokens':123})


class ToolTurnBudgetTests(unittest.TestCase):
    body = NativeChatBridgeTests.body

    def pair(self):
        first = self.body('synthetic task')
        second = json.loads(json.dumps(first))
        second['max_tokens'] = 512
        second['messages'] += [
            {'role': 'assistant', 'content': None, 'tool_calls': [
                {'id': 'call_1', 'type': 'function', 'function': {
                    'name': 'lookup_receipt', 'arguments': '{"lot":"TEST-042"}'}}]},
            {'role': 'tool', 'tool_call_id': 'call_1', 'content': TOOL_VALUE}]
        return first, second

    def check(self, a, b, post, **kwargs):
        return fixture.check_tool_turn_budget(
            post, a, b, prompt='synthetic task', expected_model='jarvis-qwen35-4b',
            tool_name='lookup_receipt', tool_value=TOOL_VALUE, slot=65536,
            initial_output_budget=1024, final_output_budget=512, guard=128, **kwargs)

    def test_exact_two_turn_native_count_contract(self):
        a,b = self.pair()
        calls=[]
        def post(path, body):
            self.assertEqual(path,fixture.COUNT_PATH)
            calls.append(body)
            return {'object':'response.input_tokens','input_tokens':64000+110*(len(calls)-1)}
        r=self.check(a,b,post,expected_initial_count=64000)
        self.assertEqual(r['status'],'TWO_TURN_BUDGET_FITS_UNQUALIFIED')
        self.assertFalse(r['qualified'])
        self.assertEqual(calls,[a,b])
        self.assertEqual(r['initial_residual_tokens'],384)
        self.assertEqual(r['continuation_residual_tokens'],786)
        self.assertNotEqual(r['initial_body_sha256'],r['continuation_body_sha256'])

    def test_first_turn_fits_but_second_overflows(self):
        a,b=self.pair()
        counts=iter((64000,64900))
        r=self.check(a,b,lambda *_:{'object':'response.input_tokens','input_tokens':next(counts)})
        self.assertEqual(r['status'],'BLOCK_TOOL_TURN_CONTEXT_BUDGET')
        self.assertEqual(r['continuation_residual_tokens'],-4)
        self.assertFalse(r['qualified'])

    def test_short_first_turn_cannot_pass_even_if_second_is_long(self):
        a,b=self.pair()
        counts=iter((63999,64010))
        self.assertEqual(self.check(a,b,lambda *_:{
            'object':'response.input_tokens','input_tokens':next(counts)})['status'],
            'INSUFFICIENT_INITIAL_CONTEXT')

    def test_history_tool_id_or_budget_change_blocks_before_counting(self):
        def forbidden(*_):
            self.fail('unexpected native counter call')
        changes=(
            lambda b:b.update(max_tokens=511),
            lambda b:b['messages'][0].update(content='changed'),
            lambda b:b['messages'][-1].update(tool_call_id='other'),
            lambda b:b['messages'][-1].update(content='forged'),
            lambda b:b['messages'][-2]['tool_calls'][0]['function'].update(name='other'),
            lambda b:b['messages'][-2]['tool_calls'][0]['function'].update(arguments='[]'),
            lambda b:b.update(temperature=0.1),
            lambda b:b['messages'].append({'role':'user','content':'new instruction'}),
        )
        for change in changes:
            a,b=self.pair()
            change(b)
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.check(a,b,forbidden)

    def test_mutation_and_count_change_refused(self):
        a,b=self.pair()
        def mutate(_,body):
            body['messages'][0]['content']='changed'
            return {'object':'response.input_tokens','input_tokens':64000}
        with self.assertRaisesRegex(ValueError,'changed during'):
            self.check(a,b,mutate)
        with self.assertRaisesRegex(ValueError,'initial count changed'):
            self.check(a,b,lambda *_:{'object':'response.input_tokens','input_tokens':64001},
                       expected_initial_count=64000)

    def test_malformed_native_count_blocks(self):
        a,b=self.pair()
        for value in (True,0,'64000',None):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.check(a,b,lambda *_:{'object':'response.input_tokens','input_tokens':value})


    def test_shrinking_continuation_does_not_pass(self):
        a,b=self.pair()
        for p2 in (63999,63000,20):
            counts=iter((64000,p2))
            r=self.check(a,b,lambda *_:{'object':'response.input_tokens',
                                      'input_tokens':next(counts)})
            self.assertEqual(r['status'],'BLOCK_CONTINUATION_COUNT_SHRANK')

    def test_decoded_oracle_and_ambiguous_arguments_rejected(self):
        # The oracle can be hidden behind JSON escapes in the wire arguments.
        for args in ('{"lot":"TOOL-ONLY-4b25\\u00667"}',
                     '{"lot":"TEST-042","lot":"other"}',
                     '{"lot":NaN}'):
            a,b=self.pair()
            b['messages'][-2]['tool_calls'][0]['function']['arguments']=args
            with self.subTest(args=args),self.assertRaises(ValueError):
                self.check(a,b,lambda *_:self.fail('transport called'))

    def test_unexpected_receipt_fields_and_oracle_in_call_id_rejected(self):
        a,b=self.pair()
        b['messages'][-1]['metadata']='unapproved'
        with self.assertRaises(ValueError):
            self.check(a,b,lambda *_:self.fail('transport called'))
        a,b=self.pair()
        b['messages'][-2]['tool_calls'][0]['id']=TOOL_VALUE
        b['messages'][-1]['tool_call_id']=TOOL_VALUE
        with self.assertRaises(ValueError):
            self.check(a,b,lambda *_:self.fail('transport called'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
