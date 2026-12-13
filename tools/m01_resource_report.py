#!/usr/bin/env python3
"""Offline OWNER pilot: summarize archived M01 cgroup observations.

No service launch, network, process inspection, access to Quant or verdict of
coexistence. Counters are cumulative within one identified invocation; peak
is the largest observed kernel lifetime peak, not a complete run guarantee.
"""
import argparse
import json
import re
import sys
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
EVENT_KEYS = ('max', 'oom', 'oom_kill')


def integer(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,20}', value):
        return int(value)
    raise ValueError('invalid or missing unsigned counter')


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def events(value):
    if not isinstance(value, str):
        raise ValueError('memory.events unavailable')
    parsed = {}
    for line in value.splitlines():
        key, val = line.split()
        if key in parsed:
            raise ValueError('duplicate memory event')
        parsed[key] = integer(val)
    return tuple(parsed[k] for k in EVENT_KEYS)


def normalize(row):
    unit = row['unit']
    if not isinstance(unit, str) or not re.fullmatch(r'jarvis-m02-model-[A-Za-z0-9_-]+\.service', unit):
        raise ValueError('foreign or invalid unit')
    expected = '/system.slice/' + unit
    if row.get('schema') == 'm01-cgroup-snapshot-v1':
        invocation = row['invocation_id']
        device, inode = row['device'], row['inode']
        membership, mono, values = row['membership'], row['end_monotonic_ns'], row['values']
    elif 'schema' not in row:
        invocation = row['properties']['InvocationID']
        device, inode = row['identity']
        membership, mono, values = row['properties']['ControlGroup'], row['monotonic_ns'], row['cgroup']
    else:
        raise ValueError('unsupported snapshot schema')
    if (membership != expected or not isinstance(invocation, str)
            or not re.fullmatch(r'[0-9a-f]{32}', invocation) or invocation == '0'*32):
        raise ValueError('invalid invocation identity')
    peak, cap, current = (integer(values[k]) for k in ('memory.peak', 'memory.max', 'memory.current'))
    if not cap or peak < current or peak > cap:
        raise ValueError('inconsistent finite memory counters')
    return (unit, invocation), (integer(device), integer(inode)), integer(mono), peak, cap, events(values['memory.events'])


def summarize(raw):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('archive exceeds bounded input')
    groups = {}
    for number, line in enumerate(raw.decode('utf-8').splitlines(), 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_pairs)
            key, identity, mono, peak, cap, ev = normalize(row)
            old = groups.get(key)
            if old:
                if (old['identity'] != identity or old['memory_max_bytes'] != cap
                        or mono <= old['last_monotonic_ns'] or peak < old['observed_peak_bytes']
                        or any(a < b for a, b in zip(ev, old['events']))):
                    raise ValueError('identity, limit or counter discontinuity')
                old.update(last_monotonic_ns=mono, observed_peak_bytes=peak,
                           events=ev, samples=old['samples']+1)
            else:
                groups[key] = dict(unit=key[0], invocation_id=key[1], identity=identity,
                                   first_monotonic_ns=mono, last_monotonic_ns=mono,
                                   observed_peak_bytes=peak, memory_max_bytes=cap,
                                   events=ev, samples=1)
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ValueError('invalid snapshot line ' + str(number)) from exc
    if not groups:
        raise ValueError('empty archive')
    for item in groups.values():
        peak, cap = item['observed_peak_bytes'], item['memory_max_bytes']
        item['remaining_bytes'] = cap - peak
        item['events'] = dict(zip(EVENT_KEYS, item['events']))
        ev = item['events']
        item['status'] = ('OOM_OBSERVED' if ev['oom'] or ev['oom_kill'] else
                          'LIMIT_REACHED_OR_RECLAIM_OBSERVED' if peak == cap or ev['max'] else
                          'NO_LIMIT_EVENT_OBSERVED')
    return {'scope': 'archived_partial_observations_only', 'qualified': False,
            'runs': list(groups.values())}


def markdown(report):
    lines = ['# M01 — Diagnostic mémoire (pilote en lecture seule)', '',
             'Observations archivées, pas un état temps réel ni une qualification de coexistence.', '',
             '| Unité | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |',
             '|---|---:|---:|---:|---:|---|---|']
    for row in report['runs']:
        ev = row['events']
        lines.append('| {} | {} | {:.2f} | {:.2f} | {:.2f} | {} / {} / {} | {} |'.format(
            row['unit'], row['samples'], row['observed_peak_bytes']/2**20,
            row['memory_max_bytes']/2**20, row['remaining_bytes']/2**20,
            ev['max'], ev['oom'], ev['oom_kill'], row['status']))
    lines += ['', 'Un événement max signale une rencontre du plafond, pas nécessairement un OOM.',
              'Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.',
              'qualified = false']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        with args.archive.open('rb') as handle:
            report = summarize(handle.read(MAX_BYTES+1))
    except (OSError, ValueError) as exc:
        print('BLOCK_ARCHIVE: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True) if args.json else markdown(report))
    return 0


if __name__ == '__main__':
    sys.exit(main())
