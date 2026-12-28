#!/usr/bin/env python3
"""M01 candidate: interval report compatible with read_contiguous=False.

Reuse of the versioned contract ``tools/m01_resource_report.interval`` (same
key names: ``elapsed_ns`` and the CUMULATIVE_KEYS deltas, ``read_bytes`` is
``None`` when device identity is not established as contiguous). This module
adds only what the acceptance asks for on top of that contract:

* three spaced observations -> one report distinguishing **window duration**
  (first..last observed timestamps) from **covered duration** (the sum of the
  contiguous pairwise intervals actually observed);
* a gap (an unobserved span) is never interpolated as a measurement: counters
  across a gap yield ``None``/unknown, never an inferred value;
* a future observation (timestamp after the newest observation) is never used
  as current data: it is refused as ``FUTURE_OBSERVATION``.

No network, no process inspection, no qualification claim (``qualified`` is
always ``False``).
"""
from __future__ import annotations

import re

# Contract of the versioned tool; reused verbatim, not redefined differently.
try:  # REUSE first: the real versioned interface when the repo is present.
    from tools.m01_resource_report import CUMULATIVE_KEYS, interval as _interval
except Exception:  # isolated candidate: compatible local re-use, same contract
    CUMULATIVE_KEYS = ('usage_usec', 'throttled_usec', 'workingset_refault_file',
                       'pgmajfault', 'cpu_full_usec', 'io_full_usec',
                       'memory_full_usec')

    def _interval(start, end, *, read_contiguous=True):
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
        if read_contiguous:
            known_a = a.get('read_bytes_known_by_device', {})
            known_b = b.get('read_bytes_known_by_device', {})
            if any(known_b[k] < known_a[k] for k in known_a.keys() & known_b.keys()):
                raise ValueError('decreasing device read counter')
        x, y = a.get('read_bytes_by_device'), b.get('read_bytes_by_device')
        if not read_contiguous or not x or not y or x.keys() != y.keys():
            d['read_bytes'] = None
        else:
            if any(y[k] < x[k] for k in x):
                raise ValueError('decreasing device read counter')
            d['read_bytes'] = sum(y[k] - x[k] for k in x)
        return d


class Refusal(Exception):
    """Local, reversible refusal of an inadmissible observation sequence."""


def _read_identity_lost(step, start, end):
    """True when read device identity cannot be established across a step.

    Present-but-different device sets mean the endpoint identity is not
    established, exactly the case the versioned tool refuses to treat as
    contiguous. Read counters absent on either endpoint are merely unknown,
    not evidence of a sampling gap.
    """
    x = start[1].get('read_bytes_by_device')
    y = end[1].get('read_bytes_by_device')
    return bool(x) and bool(y) and step.get('read_bytes') is None


def report(observations, *, now=None, minimum_gap_ns=0):
    """Build one interval report from >=2 ordered observations.

    ``observations``: list of ``(monotonic_ns, counters)`` tuples, ascending.
    ``now``: optional newest allowed timestamp; an observation strictly after
    it is a future observation and is refused, never used as current data.
    ``minimum_gap_ns``: a step whose elapsed time exceeds it is recorded as a
    gap span even when counters are continuous.

    Returns a dict with:
      ``window_duration_ns``   first..last observed timestamps;
      ``covered_duration_ns``   sum of contiguous steps actually observed;
      ``gap_duration_ns``       window minus covered;
      ``covered``               bool, True only when no gap at all;
      ``steps``                 per-pair detail;
      ``gap_spans``             unobserved spans, values unknown, not filled.
    """
    if not isinstance(observations, list) or len(observations) < 2:
        raise Refusal('NEED_AT_LEAST_TWO_OBSERVATIONS')
    parsed = []
    for obs in observations:
        if not (isinstance(obs, tuple) and len(obs) == 2
                and isinstance(obs[0], int) and isinstance(obs[1], dict)):
            raise Refusal('INVALID_OBSERVATION')
        parsed.append(obs)
    for earlier, later in zip(parsed, parsed[1:]):
        if later[0] <= earlier[0]:
            raise Refusal('NONINCREASING_OBSERVATION')
    if now is not None:
        newest = max(t for t, _ in parsed)
        if newest > now:
            raise Refusal('FUTURE_OBSERVATION')

    steps, gap_spans = [], []
    covered_ns = 0
    for index, (start, end) in enumerate(zip(parsed, parsed[1:])):
        gap_call = False
        try:
            contiguous = _interval(start, end, read_contiguous=True)
        except ValueError:
            # Device counters cannot be established as contiguous here.
            contiguous = None
            gap_call = True
        except (TypeError, RecursionError) as exc:
            raise Refusal('INVALID_COUNTER: ' + str(exc)) from exc
        if contiguous is None:
            try:
                step = _interval(start, end, read_contiguous=False)
            except ValueError as exc:
                # A decreasing cumulative counter is a real discontinuity:
                # refuse instead of reporting a negative delta as a measure.
                raise Refusal('COUNTER_DISCONTINUITY: ' + str(exc)) from exc
            except (TypeError, RecursionError) as exc:
                raise Refusal('INVALID_COUNTER: ' + str(exc)) from exc
            gap_call = True
        else:
            step = dict(contiguous)
            if _read_identity_lost(step, start, end):
                gap_call = True
        elapsed = step['elapsed_ns']
        marked = minimum_gap_ns and elapsed > minimum_gap_ns
        is_gap = gap_call or bool(marked)
        if is_gap:
            # Never interpolate: any counter spanning the gap is unknown.
            for key in CUMULATIVE_KEYS:
                if key in step:
                    step[key] = None
            if 'read_bytes' in step:
                step['read_bytes'] = None
            gap_spans.append({'after_index': index,
                              'gap_ns': elapsed,
                              'reason': 'COUNTERS_ACROSS_GAP_UNKNOWN'})
        else:
            covered_ns += elapsed
        step['gap'] = bool(is_gap)
        steps.append(step)

    window_ns = parsed[-1][0] - parsed[0][0]
    gap_ns = window_ns - covered_ns
    if gap_ns < 0:
        raise Refusal('COVERAGE_EXCEEDS_WINDOW')
    return {
        'scope': 'local_candidate_interval_report',
        'qualified': False,
        'observations': len(parsed),
        'window_duration_ns': window_ns,
        'covered_duration_ns': covered_ns,
        'gap_duration_ns': gap_ns,
        'covered': gap_ns == 0,
        'steps': steps,
        'gap_spans': gap_spans,
    }


def markdown(rep):
    lines = ['# M01 — Rapport d\'intervalles non contigus (candidat local)', '',
              'Observations locales, pas une qualification produit.', '',
              '| Fenêtre (s) | Couverte (s) | Lacune (s) | Couvert ? |',
              '|---:|---:|---:|---|',
              '| {:.6f} | {:.6f} | {:.6f} | {} |'.format(
                  rep['window_duration_ns'] / 1e9,
                  rep['covered_duration_ns'] / 1e9,
                  rep['gap_duration_ns'] / 1e9,
                  'yes' if rep['covered'] else 'no')]
    lines += ['', '## Pas observés', '',
              '| # | Durée (s) | Lacune | usage_usec | read_bytes |',
              '|---:|---:|---|---:|---:|']
    for i, step in enumerate(rep['steps']):
        usage = step.get('usage_usec')
        read = step.get('read_bytes')
        lines.append('| {} | {:.6f} | {} | {} | {} |'.format(
            i, step['elapsed_ns'] / 1e9, 'yes' if step['gap'] else 'no',
            'UNKNOWN' if usage is None else usage,
            'UNKNOWN' if read is None else read))
    lines += ['', 'Une lacune n\'est jamais interpolée comme mesure : les '
              'compteurs au travers d\'une lacune sont UNKNOWN.',
              'Une observation future est refusée, jamais utilisée comme '
              'donnée courante.',
              'qualified = false']
    return '\n'.join(lines)


def main(argv=None):
    import argparse
    import json
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', nargs='?',
                        help='optional JSON lines file of observations')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    # three spaced observations: 1s..3s contiguous, 3s..10s with a gap
    observations = [
        (1_000_000_000, {'usage_usec': 1000, 'throttled_usec': 0,
                         'read_bytes_by_device': {'8:0': 500}}),
        (3_000_000_000, {'usage_usec': 4000, 'throttled_usec': 10,
                         'read_bytes_by_device': {'8:0': 900}}),
        (10_000_000_000, {'usage_usec': 9000, 'throttled_usec': 20,
                          'read_bytes_by_device': {'8:16': 1500}}),
    ]
    if args.archive:
        import pathlib
        observations = []
        with pathlib.Path(args.archive).open('r', encoding='utf-8') as handle:
            for line in handle:
                line = line.strip()
                if line:
                    t, counters = json.loads(line)
                    observations.append((t, counters))
    try:
        rep = report(observations)
    except Refusal as exc:
        print('BLOCK_OBSERVATION: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(rep, sort_keys=True) if args.json else markdown(rep))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
