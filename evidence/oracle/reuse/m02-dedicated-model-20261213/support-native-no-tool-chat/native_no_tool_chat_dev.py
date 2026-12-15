"""Inner M02 DEV fixture only; reuse the separately admitted native envelope.
Not a launcher, authority provider, production chat or cognitive benchmark.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import threading

import httpx

MODEL = 'jarvis-qwen35-4b'
BASE = 'http://127.0.0.1:8081'
QA_SYSTEM = 'You are an isolated synthetic chat canary. Do not call tools. Reply exactly as requested.'
QA_USER = 'Reply with exactly: JARVIS_READY'
EXPECTED = 'JARVIS_READY'
SOUL = 'JARVIS synthetic chat canary. No external actions.'
MARKER = 'PASS_DEV_HERMES_QWEN_NATIVE_NO_TOOL_CHAT_ONLY'


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def decode_object(raw, limit):
    def unique(pairs):
        value = dict(pairs)
        need(len(value) == len(pairs), 'DUPLICATE_JSON_FIELD')
        return value

    def reject_number(_):
        raise ValueError('NONFINITE_JSON')

    need(type(raw) is bytes and 0 < len(raw) <= limit, 'WIRE_SIZE')
    try:
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                         parse_constant=reject_number)
        need(type(obj) is dict, 'WIRE_OBJECT')
        json.dumps(obj, allow_nan=False)
        return obj
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise RuntimeError('INVALID_WIRE_JSON') from exc


def no_tool_request(raw):
    body = decode_object(raw, 1024**2)
    allowed = {'model', 'messages', 'tools', 'tool_choice', 'max_tokens', 'temperature',
               'stream', 'stream_options', 'seed', 'top_p', 'stop', 'presence_penalty',
               'frequency_penalty', 'parallel_tool_calls', 'reasoning_effort'}
    need(body.keys() <= allowed, 'UNRECOGNIZED_WIRE_FIELD')
    need(body.get('model') == MODEL and body.get('stream', False) is False,
         'MODEL_OR_STREAM_DRIFT')
    need(body.get('tools', []) == [] and body.get('tool_choice', 'none') == 'none',
         'UNADMITTED_TOOL_SCHEMA')
    parallel = body.get('parallel_tool_calls')
    need(parallel is None or parallel is False, 'UNADMITTED_PARALLEL_TOOLS')
    need('reasoning_effort' not in body or body['reasoning_effort'] == 'none',
         'REASONING_PROFILE_DRIFT')
    need(type(body.get('max_tokens')) is int and body['max_tokens'] == 384,
         'TOKEN_PROFILE_DRIFT')
    messages = body.get('messages')
    need(type(messages) is list and 2 <= len(messages) <= 64, 'MESSAGE_SCOPE')
    need(all(type(m) is dict and m.keys() == {'role', 'content'} and
             m['role'] in ('system', 'developer', 'user') and type(m['content']) is str
             for m in messages), 'MESSAGE_SCOPE')
    need(messages[-1] == {'role': 'user', 'content': QA_USER} and
         sum(m['role'] == 'user' for m in messages) == 1, 'SESSION_OR_PROMPT_DRIFT')
    system = '\n'.join(m['content'] for m in messages if m['role'] == 'system')
    need(SOUL in system and QA_SYSTEM in system, 'SYSTEM_PROMPT_DRIFT')
    return body


def no_tool_response(raw):
    result = decode_object(raw, 8*1024**2)
    need(result.get('error') is None, 'PROVIDER_ERROR')
    need(result.get('model') == MODEL, 'RESPONSE_MODEL_DRIFT')
    choices = result.get('choices')
    need(type(choices) is list and len(choices) == 1 and type(choices[0]) is dict,
         'RESPONSE_CHOICE_SCOPE')
    choice = choices[0]
    message = choice.get('message')
    need(type(message) is dict and message.get('role') == 'assistant', 'RESPONSE_ROLE')
    need(message.get('refusal') is None, 'MODEL_REFUSAL')
    tools = message.get('tool_calls')
    # Refuse before giving the HTTP response back to Hermes, not merely in a callback.
    need((tools is None or tools == []) and message.get('function_call') is None and
         choice.get('finish_reason') not in ('tool_calls', 'function_call'),
         'UNADMITTED_RESPONSE_TOOL_CALL')
    need(choice.get('finish_reason') == 'stop' and message.get('content') == EXPECTED,
         'SYNTHETIC_REPLY_MISMATCH')
    return result


def accounting_observation(row, raw, request_sha256, expected_prompt, output_budget):
    """Bounded projection for M01 offline checks, not a qualification verdict."""
    def counter(*path):
        value = row
        for key in path:
            if type(value) is not dict:
                return None
            value = value.get(key)
        return value if type(value) is int and 0 <= value < 2**63 else None

    return {
        'scope': 'short_canary_accounting_projection_only', 'qualified': False,
        'request_sha256': request_sha256, 'response_sha256': hashlib.sha256(raw).hexdigest(),
        'response_bytes': len(raw), 'expected_prompt': expected_prompt,
        'output_budget': output_budget,
        'response': {
            'choices': [{'finish_reason': row['choices'][0]['finish_reason']}],
            'usage': {'prompt_tokens': counter('usage', 'prompt_tokens'),
                      'completion_tokens': counter('usage', 'completion_tokens'),
                      'total_tokens': counter('usage', 'total_tokens'),
                      'prompt_tokens_details': {'cached_tokens': counter('usage', 'prompt_tokens_details', 'cached_tokens')}},
            'timings': {key: counter('timings', key) for key in ('prompt_n', 'cache_n', 'predicted_n')},
        },
    }


def make_observer(original_send, rendered_count):
    state = {'attempts': 0, 'responses': 0, 'request_sha256': None}

    attempt_lock = threading.Lock()

    def observe(client, req, *args, **kwargs):
        with attempt_lock:
            need(state['attempts'] == 0, 'WIRE_RETRY_OR_SECOND_TURN')
            state['attempts'] += 1
        need(req.method == 'POST' and str(req.url) == BASE + '/v1/chat/completions',
             'WIRE_DESTINATION')
        body = no_tool_request(req.content)
        state['request_sha256'] = hashlib.sha256(req.content).hexdigest()
        print('NO_TOOL_FIRST_BODY', len(req.content), state['request_sha256'], flush=True)
        expected_prompt = rendered_count(client, body)
        need(hashlib.sha256(req.content).hexdigest() == state['request_sha256'],
             'WIRE_BODY_DRIFT_AFTER_COUNT')
        req.extensions['timeout'] = {'connect': 3.0, 'read': 180.0, 'write': 5.0, 'pool': 3.0}
        kwargs['follow_redirects'] = False
        started = time.monotonic()
        response = original_send(client, req, *args, **kwargs)
        try:
            need(response.status_code == 200, 'WIRE_HTTP_STATUS')
            raw = response.read()
            row = no_tool_response(raw)
        except BaseException:
            response.close()
            raise
        state['responses'] += 1
        print('NO_TOOL_WIRE_RESPONSE', response.status_code, round(time.monotonic()-started, 3),
              'usage', json.dumps(row.get('usage'), ensure_ascii=True), flush=True)
        print('NO_TOOL_ACCOUNTING_OBSERVATION', json.dumps(accounting_observation(
            row, raw, state['request_sha256'], expected_prompt, body['max_tokens']),
            ensure_ascii=True, sort_keys=True), flush=True)
        return response

    return observe, state


def count_json(original_send, client, path, body):
    # Reuse the two historical native count endpoints, never another inference.
    need(path in ('/apply-template', '/tokenize'), 'COUNT_ENDPOINT')
    req = httpx.Request('POST', BASE+path, json=body,
                        extensions={'timeout': {'connect': 3.0, 'read': 10.0, 'write': 5.0, 'pool': 3.0}})
    response = original_send(client, req, follow_redirects=False)
    try:
        need(response.status_code == 200, 'COUNT_HTTP_STATUS')
        return decode_object(response.read(), 8*1024**2)
    finally:
        response.close()


def main():
    root = Path('/input/source')
    need(os.getuid() == 994 and os.getgid() == 987, 'DEDICATED_IDENTITY')
    need(str(Path(sys.prefix)) == '/scratch/app', 'VENV_IDENTITY')
    pins = {
        'run_agent.py': '4a417b77caebaf63cb4801f7a55511697c5a85e1',
        'tools/registry.py': 'cdb33762d9fdf370ddba65d7f7445e7403ab9d7f',
        'uv.lock': '274f123cf618acc6ca87aaa55376dfb6f7abda34',
        'agent/turn_facade.py': 'bdd47d72575e027a9684ac902fc09f273e2c4874',
        'agent/tool_executor.py': 'e94cc397f6688253036b3d2935c7e59bc5f405b1',
        'tools/calls.py': '79bf9a7733e2b3cb90a476aca730400671137bb8',
        'agent/agent_init.py': '36e949741a0578e916cf8b72c6b2dc211fd4ad90',
        'tools/toolsets.py': '883987818575a5d63fae3ec45c0278eefe581282',
        'agent/tool_snapshot.py': '7aae4ac424daef1d64a50f887b9d4688942a1722',
        'agent/model_metadata_http.py': '47a06a9a41757b8a6cefd3b3342271d4277f34c3',
    }
    for rel, expected in pins.items():
        raw = (root/rel).read_bytes()
        need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == expected,
             'SOURCE_DRIFT_'+rel)
    with open(sys.executable, 'rb') as f:
        need(hashlib.file_digest(f, 'sha256').hexdigest() ==
             '9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571', 'PYTHON_PIN')
    print('PASS_NO_TOOL_SOURCE_AND_PYTHON_PINS', len(pins), flush=True)
    home = Path(os.environ['HERMES_HOME'])
    need(home == Path('/scratch/.hermes'), 'PROFILE_PATH')
    home.mkdir(mode=0o700, exist_ok=False)
    (home/'config.yaml').write_text('''tools:
  tool_search:
    enabled: off
model:
  context_length: 65536
  ollama_num_ctx: 0
  streaming: false
agent:
  execution_guidance: false
  task_completion_guidance: false
  parallel_tool_call_guidance: false
  api_max_retries: 1
  tool_use_enforcement: false
  environment_probe: false
  bot_mode_protocol: false
''', encoding='utf-8')
    (home/'SOUL.md').write_text(SOUL+'\n', encoding='utf-8')
    original_send = httpx.Client.send
    original_async = httpx.AsyncClient.send

    def rendered_count(client, body):
        rendered = count_json(original_send, client, '/apply-template', body).get('prompt')
        need(type(rendered) is str and 0 < len(rendered) <= 4*1024**2, 'COUNT_TEMPLATE')
        ids = count_json(original_send, client, '/tokenize', {'content': rendered, 'add_special': True,
                                               'parse_special': True}).get('tokens')
        need(type(ids) is list and bool(ids) and all(type(i) is int and i >= 0 for i in ids), 'COUNT_TOKENS')
        need(len(ids) + body['max_tokens'] < 65536, 'COUNT_CONTEXT_FIT')
        print('NO_TOOL_RENDERED', len(ids), hashlib.sha256(rendered.encode()).hexdigest(), flush=True)
        return len(ids)

    def callback(*args, **kwargs):
        raise RuntimeError('UNADMITTED_NATIVE_CALLBACK')

    async def refuse(*args, **kwargs):
        raise RuntimeError('ASYNC_TRANSPORT_UNADMITTED')

    observe, state = make_observer(original_send, rendered_count)
    httpx.Client.send = observe
    httpx.AsyncClient.send = refuse
    try:
        sys.path.insert(0, str(root))
        from agent import model_metadata_http
        with model_metadata_http.offline():
            need(model_metadata_http.is_offline(), 'METADATA_OFFLINE')
            from run_agent import AIAgent
            from tools.deferral import load_config as load_tool_search_config
            need(load_tool_search_config().enabled == 'off', 'TOOL_SEARCH_CONFIG')
            agent = AIAgent(base_url=BASE+'/v1', api_key='local-fixture-no-secret',
                             provider='custom', api_mode='chat_completions', model=MODEL,
                             max_iterations=3, max_tokens=384, enabled_toolsets=[],
                             disabled_toolsets=['project', 'desktop_ui', 'catalog'], fallback_model={},
                             skip_context_files=True, load_soul_identity=True, skip_memory=True,
                             skip_background_review=True, save_trajectories=False, checkpoints_enabled=False,
                             run_budget_seconds=390, reasoning_config={'enabled': False, 'effort': 'none'},
                             quiet_mode=True, cwd='/scratch', tool_complete_callback=callback)
            need(agent.tools == [] and set(agent.valid_tool_names) == set(), 'NATIVE_TOOL_SCOPE')
            values = (agent._config_context_length, agent._ollama_num_ctx, agent.context_compressor.context_length)
            need(all(type(v) is int for v in values) and values == (65536, 0, 65536), 'NATIVE_CONTEXT')
            need(getattr(agent, '_disable_streaming', False) is True, 'NATIVE_STREAM_CONFIG')
            need(agent._execution_guidance is False and agent._task_completion_guidance is False and
                 agent._parallel_tool_call_guidance is False and agent._tool_use_enforcement is False and
                 agent._environment_probe is False and agent._bot_mode_protocol is False and
                 agent.load_soul_identity is True, 'NATIVE_SLIM_CONFIG')
            result = agent.run_conversation(QA_USER, system_message=QA_SYSTEM,
                                            conversation_history=[], task_id='m02-dev-native-no-tool')
            need(state['attempts'] == state['responses'] == 1, 'NATIVE_WIRE_COUNT')
            need(agent.tools == [] and set(agent.valid_tool_names) == set(), 'NATIVE_TOOL_SCOPE_AFTER')
            need(httpx.Client.send is observe and httpx.AsyncClient.send is refuse, 'TRANSPORT_GUARD_DRIFT')
            need(result.get('completed') is True and result.get('api_calls') == 1 and
                 result.get('final_response') == EXPECTED, 'NATIVE_FINAL')
        print(MARKER, flush=True)
    finally:
        httpx.Client.send = original_send
        httpx.AsyncClient.send = original_async


if __name__ == '__main__':
    main()
