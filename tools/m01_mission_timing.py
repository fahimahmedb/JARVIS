#!/usr/bin/env python3
"""Offline companion to m01_resource_report: one M02 outer log, no execution."""
import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

MAX_BYTES = 2 * 1024**2
PHASE = re.compile(r'M02_PHASE ([a-z_]+) (START|END|FAIL) wall_ns (\d+) monotonic_ns (\d+)')
WIRE = re.compile(r'DEV_WIRE_RESPONSE (\d+) (\d{3}) ([0-9.]+) (.+)')
SHORT_WIRE = re.compile(r'NO_TOOL_WIRE_RESPONSE (\d{3}) ([0-9.]+) usage (.+)')
UNIT = re.compile(r'Running as unit: (jarvis-m02-[A-Za-z0-9_-]+\.service)(?:; invocation ID: ([0-9a-f]{32}))?')
ROOT = ('preflight', 'copy_inputs', 'prepare_envelope', 'transient_execution', 'cleanup')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pairs(items):
    obj = {}
    for key, value in items:
        need(key not in obj, 'duplicate JSON key')
        obj[key] = value
    return obj


def number(value):
    need(type(value) in (int, float) and math.isfinite(value) and value >= 0,
         'invalid time')
    return value


def count(value):
    need(type(value) is int and value >= 0, 'invalid token count')
    return value


def response(match):
    index, status, wall, payload = match.groups()
    row = json.loads(payload, object_pairs_hook=pairs, parse_constant=lambda _: number(float('nan')))
    need(isinstance(row, dict), 'invalid response object')
    item = {'index': int(index), 'http_status': int(status),
            'wall_s': number(float(wall)), 'native': None}
    timing = row.get('timings')
    if timing is not None:
        need(isinstance(timing, dict) and isinstance(row.get('usage'), dict), 'invalid timings')
        u = row['usage']
        fresh, cached, generated = (count(timing[k]) for k in ('prompt_n','cache_n','predicted_n'))
        need(fresh+cached == count(u['prompt_tokens']) and generated == count(u['completion_tokens'])
             and count(u['total_tokens']) == fresh+cached+generated,
             'native timing and usage disagree')
        details = u.get('prompt_tokens_details')
        if details is not None:
            need(count(details['cached_tokens']) == cached, 'cache count disagreement')
        prefill, decode = (number(timing[k])/1000 for k in ('prompt_ms','predicted_ms'))
        need(prefill+decode <= item['wall_s']+0.002, 'native durations exceed HTTP duration')
        item['native'] = dict(fresh_tokens=fresh, cached_tokens=cached, generated_tokens=generated,
                              prefill_s=prefill, decode_s=decode)
    return item


def summarize(raw, expected_blob=None, *, allow_partial_failed=False):
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'archive size')
    blob = hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    need(expected_blob is None or expected_blob == blob, 'archive blob mismatch')
    stack, phases, roots, requests = [], {}, [], []
    incomplete = []
    unit, invocation, exit_code, previous = None, None, None, None
    cleanup_marker = False
    short_wire = False
    try:
        for line in raw.decode('utf-8').splitlines():
            if line.startswith('M02_PHASE '):
                m = PHASE.fullmatch(line)
                need(m is not None and exit_code is None, 'invalid phase marker')
                name, event, _, ns = m.groups(); ns = int(ns)
                need(previous is None or ns >= previous, 'monotonic reversal')
                previous = ns
                if event == 'START':
                    if name == 'model_child':
                        need([n for n, _ in stack] == ['transient_execution'],
                             'model child outside transient execution')
                    if name == 'hermes_dev':
                        need([n for n, _ in stack] == ['transient_execution', 'model_child'],
                             'hermes dev outside model child')
                    need(name not in phases and all(name != n for n, _ in stack), 'duplicate phase')
                    if not stack:
                        need(name in ROOT and (not roots or ROOT.index(name)>ROOT.index(roots[-1])),
                             'unexpected root phase')
                        roots.append(name)
                    stack.append((name, ns))
                else:
                    if (allow_partial_failed and expected_blob is not None
                            and event == 'FAIL' and name == 'transient_execution'
                            and [n for n, _ in stack] == ['transient_execution', 'model_child', 'hermes_dev']):
                        # Only the observed parent-abort shape: never invent child terminals.
                        incomplete = [n for n, _ in stack[1:]]
                        for n, start in stack[1:]:
                            phases[n] = dict(start_ns=start, end_ns=None, duration_s=None,
                                             terminal='UNKNOWN')
                        del stack[1:]
                    need(stack and stack[-1][0] == name, 'unbalanced phase')
                    _, start = stack.pop()
                    phases[name] = dict(start_ns=start, end_ns=ns, duration_s=(ns-start)/1e9,
                                        terminal=event)
            elif line.startswith('Running as unit: '):
                m = UNIT.fullmatch(line)
                need(m is not None and unit is None and stack and stack[-1][0]=='transient_execution',
                     'invalid unit identity')
                unit, invocation = m.groups()
            elif line == 'NO_TOOL_WIRE_RESPONSE' or line.startswith('NO_TOOL_WIRE_RESPONSE '):
                m = SHORT_WIRE.fullmatch(line)
                need(m is not None and [n for n, _ in stack] == ['transient_execution', 'model_child', 'hermes_dev'],
                     'short wire outside Hermes phase or malformed')
                need(not requests, 'duplicate or mixed short wire')
                status, wall, payload = m.groups()
                need(status == '200', 'invalid short wire status')
                # Usage is not a timing observation; keep native durations unknown.
                json.loads(payload, object_pairs_hook=pairs, parse_constant=lambda _: number(float('nan')))
                requests.append(dict(index=1, http_status=200, wall_s=number(float(wall)),
                                     native=None, wire_kind='short_canary'))
                short_wire = True
            elif line.startswith('DEV_WIRE_RESPONSE '):
                need(not short_wire, 'duplicate or mixed short wire')
                m = WIRE.fullmatch(line)
                need(m is not None and any(n=='model_child' for n,_ in stack), 'wire outside model phase')
                item = response(m)
                need(item['index']==len(requests)+1, 'nonsequential wire response')
                requests.append(item)
            elif line == 'PASS_OWN_TRANSIENT_CLEANUP':
                need(not cleanup_marker and stack and stack[-1][0]=='cleanup', 'invalid cleanup marker')
                cleanup_marker = True
            elif line.startswith('M02_MODEL_ROUTE_EXIT '):
                need(exit_code is None and not stack and roots and roots[-1]=='cleanup', 'invalid terminal exit')
                value = line.removeprefix('M02_MODEL_ROUTE_EXIT ')
                need(re.fullmatch(r'\d{1,3}', value) is not None, 'invalid exit code')
                exit_code = int(value)
        need(not stack and roots and roots[0]=='preflight' and roots[-1]=='cleanup'
             and exit_code is not None, 'incomplete outer log')
        if exit_code == 0:
            need(roots == list(ROOT) and cleanup_marker and all(p['terminal']=='END' for p in phases.values()),
                 'inconsistent zero exit')
        if incomplete:
            need(exit_code != 0 and roots == list(ROOT) and unit is not None
                 and cleanup_marker and phases['cleanup']['terminal'] == 'END'
                 and phases['transient_execution']['terminal'] == 'FAIL'
                 and all(phases[n]['terminal'] == 'END' for n in ROOT[:3]),
                 'incomplete failed archive lacks terminal/cleanup evidence')
        total = (phases['cleanup']['end_ns']-phases['preflight']['start_ns'])/1e9
        gaps = total-sum(phases[n]['duration_s'] for n in roots)
        need(gaps >= -1e-9, 'overlapping root phases')
        http = sum(r['wall_s'] for r in requests) if requests else None
        if http is not None:
            if incomplete and short_wire:
                # Upper bound only: the missing Hermes terminal remains UNKNOWN.
                window = (phases['transient_execution']['end_ns']-phases['hermes_dev']['start_ns'])/1e9
                need(http<=window+0.002, 'HTTP time exceeds observed Hermes window')
            else:
                bound = 'transient_execution' if incomplete else ('hermes_dev' if short_wire else 'model_child')
                need(bound in phases and http<=phases[bound]['duration_s']+0.002,
                     'HTTP time exceeds observed parent phase' if incomplete else
                     'HTTP time exceeds Hermes phase' if short_wire else 'HTTP time exceeds model child')
        native = None
        if requests and not incomplete and all(r['native'] is not None and r['http_status']==200 for r in requests):
            native = {k:sum(r['native'][k] for r in requests) for k in requests[0]['native']}
    except (KeyError, TypeError, IndexError, OverflowError, RecursionError) as exc:
        raise ValueError('invalid outer log') from exc
    result = dict(scope='archived_phase_and_wire_metrics_only', qualified=False,
                source_blob=blob, unit=unit, invocation_id=invocation, route_exit=exit_code,
                cleanup_marker=cleanup_marker, wall_s=total, outside_root_phases_s=max(0,gaps),
                phases=phases, http_wall_s=http, requests=requests, native_totals=native,
                human_time_s=None, energy_j=None, independent_quality_verdict=None)
    if incomplete:
        result.update(status='PARTIAL_FAILED_ARCHIVE', incomplete_phases=incomplete,
                      request_coverage='partial_observations_only', http_wall_s=None,
                      native_totals=None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--expected-blob')
    parser.add_argument('--allow-partial-failed', action='store_true',
                        help='Report only verified roots of a pinned failed parent-abort archive; exit 3.')
    args = parser.parse_args()
    try:
        with args.archive.open('rb') as f:
            report = summarize(f.read(MAX_BYTES+1), args.expected_blob,
                               allow_partial_failed=args.allow_partial_failed)
    except (OSError, ValueError) as exc:
        print('BLOCK_ARCHIVE: '+str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 3 if report.get('status') == 'PARTIAL_FAILED_ARCHIVE' else 0


if __name__ == '__main__':
    sys.exit(main())
