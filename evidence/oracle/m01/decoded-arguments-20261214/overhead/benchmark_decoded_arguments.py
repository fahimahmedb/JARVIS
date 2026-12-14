"""Bounded local A/B overhead, synthetic count, no model/network."""
import hashlib
import importlib.util
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import time

PINS = {'baseline.py': 'c2e571ccd6be8ce4da541a648ae98ae5d6c9b637',
        'candidate.py': '9347eb8914fa4506017dc4bd4b7867c4e5fda5d3'}


def blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def child(name, case):
    raw = Path(name).read_bytes()
    assert blob(raw) == PINS[name]
    spec = importlib.util.spec_from_file_location('measured_fixture', name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    value = 'TOOL-ONLY-4b25f7'
    fixture = mod.make_fixture('a'*64, 504, 'Use the permitted synthetic lookup.', value)
    first = {'model': 'jarvis-qwen35-4b', 'stream': False, 'max_tokens': 1024,
             'messages': [{'role': 'system', 'content': 'Synthetic test only'},
                          {'role': 'user', 'content': fixture.prompt}],
             'tools': [{'type': 'function', 'function': {'name': 'lookup_receipt'}}]}
    args = '{"lot":"TEST-042"}' if case == 'nominal' else '{"items":[' + '0,'*1900000 + '0]}'
    second = json.loads(json.dumps(first))
    second['max_tokens'] = 512
    second['messages'] += [{'role': 'assistant', 'content': None, 'tool_calls': [
        {'id': 'call_1', 'type': 'function', 'function': {'name': 'lookup_receipt', 'arguments': args}}]},
        {'role': 'tool', 'tool_call_id': 'call_1', 'content': value}]
    body_sizes = [len(canonical(x)) for x in (first, second)]
    assert all(0 < size <= mod.MAX_CHAT_BYTES for size in body_sizes)
    if case == 'near-cap': assert body_sizes[1] > 0.9*mod.MAX_CHAT_BYTES
    calls = []
    def post(path, body):
        assert path == mod.COUNT_PATH
        calls.append(hashlib.sha256(canonical(body)).hexdigest())
        return {'object': 'response.input_tokens', 'input_tokens': 64000+110*(len(calls)-1)}
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    t0 = time.perf_counter_ns(); c0 = time.process_time_ns()
    report = mod.check_tool_turn_budget(post, first, second, prompt=fixture.prompt,
        expected_model=first['model'], tool_name='lookup_receipt', tool_value=value,
        slot=65536, initial_output_budget=1024, final_output_budget=512, guard=128,
        expected_initial_count=64000)
    cpu = time.process_time_ns()-c0; wall = time.perf_counter_ns()-t0
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert report['qualified'] is False and len(calls)==2
    assert calls == [report['initial_body_sha256'], report['continuation_body_sha256']]
    print(json.dumps({'source':PINS[name],'case':case,'sizes':body_sizes,'calls':calls,
        'report_sha256':hashlib.sha256(canonical(report)).hexdigest(),
        'wall_ns':wall,'cpu_ns':cpu,'pre_ru_maxrss_kib':before,'peak_ru_maxrss_kib':peak,
        'status':report['status']},sort_keys=True))


def main():
    assert sys.platform.startswith('linux')
    print('PYTHON',sys.version.split()[0], 'scope synthetic local only',flush=True)
    for case in ('nominal','near-cap'):
        data={name:[] for name in PINS}
        for order in (('baseline.py','candidate.py'),('candidate.py','baseline.py'),('baseline.py','candidate.py')):
            for name in order:
                x=subprocess.run([sys.executable,'-I','-B',__file__,'--child',name,case],capture_output=True,check=True)
                assert not x.stderr
                r=json.loads(x.stdout); data[name].append(r); print(json.dumps(r,sort_keys=True),flush=True)
        rows=[r for v in data.values() for r in v]
        for field in ('sizes','calls','report_sha256','status'):
            assert all(r[field]==rows[0][field] for r in rows)
        for name,rs in data.items():
            print('SUMMARY',case,name,json.dumps({key:{'min':min(r[key] for r in rs),'median':statistics.median(r[key] for r in rs),'max':max(r[key] for r in rs)} for key in ('wall_ns','cpu_ns','peak_ru_maxrss_kib')},sort_keys=True),flush=True)
    print('PASS_SCOPE_M01_DECODED_ARGUMENTS_LOCAL_OVERHEAD_ONLY: 12 fresh subprocesses, two matched synthetic body pairs; no native inference or capacity admission')

if __name__ == '__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--child': child(*sys.argv[2:])
    else: main()
