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
CUMULATIVE_KEYS = ('usage_usec', 'throttled_usec', 'workingset_refault_file',
                   'pgmajfault', 'cpu_full_usec', 'io_full_usec', 'memory_full_usec')


def integer(value):
    if type(value) is int and 0 <= value < 10**20:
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


def metrics(values, *, include_write=False):
    """Optional raw counters. Missing data remains unknown, never zero."""
    out = {}
    current, limit = values.get('memory.swap.current'), values.get('memory.swap.max')
    if current is not None:
        out['swap_current_bytes'] = integer(current)
    if limit is not None:
        out['swap_limit'] = 'max' if limit == 'max' else integer(limit)
    for filename, names in (
        ('cpu.stat', ('usage_usec', 'throttled_usec')),
        ('memory.stat', ('workingset_refault_file', 'pgmajfault')),
    ):
        raw = values.get(filename)
        if raw is None:
            continue
        if not isinstance(raw, str):
            raise ValueError('invalid metric text')
        parsed = {}
        for line in raw.splitlines():
            key, val = line.split()
            if key in parsed:
                raise ValueError('duplicate metric')
            parsed[key] = integer(val)
        for name in names:
            if name in parsed:
                out[name] = parsed[name]
    raw = values.get('io.stat')
    if raw is not None:
        if not isinstance(raw, str):
            raise ValueError('invalid io.stat text')
        fields = {'read_bytes': 'rbytes'}
        if include_write:
            fields['write_bytes'] = 'wbytes'
        devices = {field: {} for field in fields}
        seen = set()
        for line in raw.splitlines():
            dev, *parts = line.split()
            if not re.fullmatch(r'\d+:\d+', dev) or dev in seen:
                raise ValueError('invalid io.stat device')
            seen.add(dev)
            counters = {}
            for part in parts:
                key, value = part.split('=')
                if key in counters:
                    raise ValueError('duplicate io.stat counter')
                counters[key] = integer(value)
            for field, counter in fields.items():
                if counter in counters:
                    devices[field][dev] = counters[counter]
        # Check continuity independently per counter, even if a total is unknown.
        for field, observed in devices.items():
            out[field + '_known_by_device'] = observed
            if observed.keys() == seen:
                out[field + '_by_device'] = observed
    for name in ('cpu', 'io', 'memory'):
        raw = values.get(name + '.pressure')
        if raw is None:
            continue
        if not isinstance(raw, str):
            raise ValueError('invalid pressure text')
        full = [line for line in raw.splitlines() if line.startswith('full ')]
        if len(full) != 1:
            raise ValueError('invalid full pressure counter')
        totals = re.findall(r'(?:^| )total=(\d+)(?: |$)', full[0])
        if len(totals) != 1:
            raise ValueError('invalid full pressure total')
        out[name + '_full_usec'] = integer(totals[0])
    return out


def interval(start, end, *, read_contiguous=True, write_contiguous=None):
    """Deltas between observations of one invocation, not whole-run totals."""
    t0, a = start
    t1, b = end
    elapsed = t1 - t0
    if elapsed <= 0:
        raise ValueError('nonpositive interval')
    d = {'elapsed_ns': elapsed}
    for key in CUMULATIVE_KEYS:
        if key not in a or key not in b:
            d[key] = None
        elif b[key] < a[key]:
            raise ValueError('decreasing cumulative counter: ' + key)
        else:
            d[key] = b[key] - a[key]
    # Adjacent observations must not hide a known decrease just because
    # another device is incomplete. Across a known gap, identity continuity
    # is not established by matching endpoint device numbers alone.
    for field, contiguous in (('read_bytes', read_contiguous), ('write_bytes', write_contiguous)):
        if contiguous is None:
            continue
        error = 'decreasing device ' + field.removesuffix('_bytes') + ' counter'
        if contiguous:
            known_a = a.get(field + '_known_by_device', {})
            known_b = b.get(field + '_known_by_device', {})
            if any(known_b[k] < known_a[k] for k in known_a.keys() & known_b.keys()):
                raise ValueError(error)
        x, y = a.get(field + '_by_device'), b.get(field + '_by_device')
        if not contiguous or not x or not y or x.keys() != y.keys():
            d[field] = None
        else:
            if any(y[k] < x[k] for k in x):
                raise ValueError(error)
            d[field] = sum(y[k] - x[k] for k in x)
    return d


def normalize(row, *, include_write=False):
    unit = row['unit']
    if not isinstance(unit, str) or not re.fullmatch(r'jarvis-m02-model-[A-Za-z0-9_-]+\.service', unit):
        raise ValueError('foreign or invalid unit')
    expected = '/system.slice/' + unit
    if row.get('schema') == 'm01-cgroup-snapshot-v1':
        invocation = row['invocation_id']
        device, inode = row['device'], row['inode']
        membership, mono, values = row['membership'], row['end_monotonic_ns'], row['values']
        if 'start_monotonic_ns' in row and integer(row['start_monotonic_ns']) > integer(mono):
            raise ValueError('inverted monotonic snapshot bounds')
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
    # memory.max may be exceeded temporarily; preserve the adverse observation.
    if not cap or peak < current:
        raise ValueError('inconsistent finite memory counters')
    return (unit, invocation), (integer(device), integer(inode)), integer(mono), peak, cap, events(values['memory.events']), metrics(values, include_write=include_write)


def collect_cumulative(known, counters):
    """Retain continuity of scalar counters across missing observations."""
    for key in CUMULATIVE_KEYS:
        if key in counters:
            if key in known and counters[key] < known[key]:
                raise ValueError('decreasing cumulative counter: ' + key)
            known[key] = counters[key]


def collect_swap(summary, counters):
    """Sampled gauges, not a lifetime peak or a no-swap guarantee."""
    if 'swap_current_bytes' in counters:
        value = counters['swap_current_bytes']
        previous = summary['max_sampled_current_bytes']
        summary['current_samples'] += 1
        summary['max_sampled_current_bytes'] = value if previous is None else max(previous, value)
    if 'swap_limit' in counters:
        limit = counters['swap_limit']
        summary['limit_samples'] += 1
        if limit not in summary['limits_observed']:
            summary['limits_observed'].append(limit)


def summarize(raw, *, include_write=False):
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError('archive exceeds bounded input')
    groups = {}
    for number, line in enumerate(raw.decode('utf-8').splitlines(), 1):
        try:
            row = json.loads(line, object_pairs_hook=unique_pairs)
            key, identity, mono, peak, cap, ev, counters = normalize(row, include_write=include_write)
            old = groups.get(key)
            if old:
                if (old['identity'] != identity or old['memory_max_bytes'] != cap
                        or mono <= old['last_monotonic_ns'] or peak < old['observed_peak_bytes']
                        or any(a < b for a, b in zip(ev, old['events']))):
                    raise ValueError('identity, limit or counter discontinuity')
                point = (mono, counters)
                previous = old['observed_interval']
                old['latest_interval'] = interval(old['_last'], point,
                                                  write_contiguous=True if include_write else None)
                # A known gap or device change cannot disappear when the
                # endpoint device set happens to match again.
                read_contiguous = (old['latest_interval']['read_bytes'] is not None
                                   and (previous is None or previous['read_bytes'] is not None))
                write_contiguous = None
                if include_write:
                    write_contiguous = (old['latest_interval']['write_bytes'] is not None
                                        and (previous is None or previous['write_bytes'] is not None))
                old['observed_interval'] = interval(old['_first'], point,
                                                    read_contiguous=read_contiguous,
                                                    write_contiguous=write_contiguous)
                collect_cumulative(old['_known_cumulative'], counters)
                collect_swap(old['swap_observations'], counters)
                old.update(last_monotonic_ns=mono, observed_peak_bytes=peak,
                           events=ev, samples=old['samples']+1, _last=point)
            else:
                swap = dict(current_samples=0, max_sampled_current_bytes=None,
                            limit_samples=0, limits_observed=[])
                collect_swap(swap, counters)
                known = {}
                collect_cumulative(known, counters)
                groups[key] = dict(swap_observations=swap, _known_cumulative=known, unit=key[0], invocation_id=key[1], identity=identity,
                                   first_monotonic_ns=mono, last_monotonic_ns=mono,
                                   observed_peak_bytes=peak, memory_max_bytes=cap,
                                   events=ev, samples=1, _first=(mono, counters), _last=(mono, counters),
                                   latest_interval=None, observed_interval=None)
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ValueError('invalid snapshot line ' + str(number)) from exc
    if not groups:
        raise ValueError('empty archive')
    for item in groups.values():
        item.pop('_first')
        item.pop('_last')
        item.pop('_known_cumulative')
        peak, cap = item['observed_peak_bytes'], item['memory_max_bytes']
        item['remaining_bytes'] = cap - peak
        item['events'] = dict(zip(EVENT_KEYS, item['events']))
        ev = item['events']
        item['status'] = ('OOM_OBSERVED' if ev['oom'] or ev['oom_kill'] else
                          'LIMIT_REACHED_OR_RECLAIM_OBSERVED' if peak >= cap or ev['max'] else
                          'NO_LIMIT_EVENT_OBSERVED')
    return {'scope': 'archived_partial_observations_only', 'qualified': False,
            'runs': list(groups.values())}


def markdown(report, *, include_write=False):
    lines = ['# M01 — Diagnostic mémoire (pilote en lecture seule)', '',
             'Observations archivées, pas un état temps réel ni une qualification de coexistence.', '',
             '| Unité | InvocationID | Échantillons | Pic observé (Mio) | Plafond (Mio) | Marge (Mio) | max / oom / oom_kill | Diagnostic |',
             '|---|---|---:|---:|---:|---:|---|---|']
    for row in report['runs']:
        ev = row['events']
        lines.append('| {} | {} | {} | {:.2f} | {:.2f} | {:.2f} | {} / {} / {} | {} |'.format(
            row['unit'], row['invocation_id'], row['samples'], row['observed_peak_bytes']/2**20,
            row['memory_max_bytes']/2**20, row['remaining_bytes']/2**20,
            ev['max'], ev['oom'], ev['oom_kill'], row['status']))
    lines += ['', '## Swap — valeurs échantillonnées, pas pic de vie', '',
              '| Unité | InvocationID | Maximum swap observé (octets) | Relevés usage / total | Limites observées (octets ou max) | Relevés limite / total |',
              '|---|---|---:|---:|---|---:|']
    for row in report['runs']:
        swap = row['swap_observations']
        maximum = swap['max_sampled_current_bytes']
        limits = ', '.join(map(str, swap['limits_observed'])) or 'UNKNOWN'
        lines.append('| {} | {} | {} | {} / {} | {} | {} / {} |'.format(
            row['unit'], row['invocation_id'], 'UNKNOWN' if maximum is None else maximum,
            swap['current_samples'], row['samples'], limits,
            swap['limit_samples'], row['samples']))
    lines += ['', 'Un maximum échantillonné nul ne prouve pas une absence de swap entre les relevés. ',
              '', '## Activité mesurée entre premier et dernier relevés', '',
              '| Unité | InvocationID | Fenêtre (s) | CPU-s | Throttling (s agrégées) | Lecture disque (Mio) | Refaults fichier | PSI I/O full (s) |',
              '|---|---|---:|---:|---:|---:|---:|---:|']
    if include_write:
        lines[-2] = lines[-2].replace('Lecture disque (Mio) |', 'Lecture disque (Mio) | Écriture disque (Mio) |')
        lines[-1] += '---:|'
    def fmt(x, scale=1):
        return 'UNKNOWN' if x is None else f'{x/scale:.3f}'
    for row in report['runs']:
        d = row['observed_interval'] or {}
        cells = [row['unit'], row['invocation_id'], fmt(d.get('elapsed_ns'), 1e9),
                 fmt(d.get('usage_usec'), 1e6), fmt(d.get('throttled_usec'), 1e6),
                 fmt(d.get('read_bytes'), 2**20)]
        if include_write:
            cells.append(fmt(d.get('write_bytes'), 2**20))
        cells += [d.get('workingset_refault_file') if d.get('workingset_refault_file') is not None else 'UNKNOWN',
                  fmt(d.get('io_full_usec'), 1e6)]
        lines.append('| ' + ' | '.join(map(str, cells)) + ' |')
    lines += ['', 'Fenêtres partielles : le throttling agrégé ne constitue pas un temps mural perdu. '
              'Une lecture nulle dans une fenêtre ne prouve pas une absence de contention globale. '
              'Les compteurs de tokens natifs et les phases sont nécessaires pour attribuer la latence.',
              'Un événement max signale une rencontre du plafond, pas nécessairement un OOM.',
              'Les compteurs ne sont pas additionnés entre échantillons. Aucun résultat agentique déduit.',
              'qualified = false']
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--include-write', action='store_true',
                        help='include independently observed cgroup write-byte deltas')
    args = parser.parse_args()
    try:
        with args.archive.open('rb') as handle:
            report = summarize(handle.read(MAX_BYTES+1), include_write=args.include_write)
    except (OSError, ValueError) as exc:
        print('BLOCK_ARCHIVE: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True) if args.json else markdown(report, include_write=args.include_write))
    return 0


if __name__ == '__main__':
    sys.exit(main())
