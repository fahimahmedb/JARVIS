#!/usr/bin/env python3
"""Dated projection of swap counter discontinuities onto the M01 resource report.

REUSE: reads exactly the archive format consumed by the versioned
``tools/m01_resource_report.py`` (``normalize`` / ``metrics`` /
``collect_swap`` / ``summarize``), keeps the versioned report intact and
attaches, for every run, a dated per-observation classification built from the
same counters ``collect_swap`` consumes:

* value axis: ``OBSERVED_ZERO``, ``COUNTER_ABSENT``, ``OBSERVED_VALUE``;
* continuity axis: ``NO_PRIOR_OBSERVATION``, ``CONTINUOUS``,
  ``COUNTER_RESET_OBSERVED``, ``NOT_EVALUABLE_COUNTER_ABSENT``.

Guarantees enforced by construction:

* ``delta_bytes`` exists only between two present samples and is never
  negative; a lower later sample yields ``delta_bytes = None`` plus a dated
  reset event, so a decrease is never presented as a negative delta or as a
  gain;
* every observation and every reset event keeps the monotonic date of its
  source row (plus the wall date only when the row provides it); the instant
  of the reset itself stays ``NOT_ESTABLISHED_IN_ARCHIVE`` — no date is ever
  invented;
* offline pilot artifact: only the caller-supplied archive is read (no
  network, no host file read, no external process) and ``qualified`` stays
  false.

Scope note: ``memory.swap.current`` is a sampled gauge, so a decrease observed
in the archive may be a counter reset or a genuine decrease of the gauge; the
archive alone does not distinguish them, and this projection reports both as
one dated reset observation without asserting which one happened.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

VALUE_ZERO = 'OBSERVED_ZERO'
VALUE_PRESENT = 'OBSERVED_VALUE'
VALUE_ABSENT = 'COUNTER_ABSENT'
CONTINUITY_FIRST = 'NO_PRIOR_OBSERVATION'
CONTINUITY_CONTINUOUS = 'CONTINUOUS'
CONTINUITY_RESET = 'COUNTER_RESET_OBSERVED'
CONTINUITY_ABSENT = 'NOT_EVALUABLE_COUNTER_ABSENT'
RESET_DATE_UNKNOWN = 'NOT_ESTABLISHED_IN_ARCHIVE'
SWAP_SOURCE = 'tools/m01_resource_report.py::collect_swap'
SWAP_PROJECTION_SCOPE = 'dated_archived_swap_observations_only'

NOTES = [
    "Projection datée : chaque observation et chaque événement de "
    "réinitialisation porte la date monotone de sa ligne source, jamais une "
    "date inventée.",
    "delta_bytes n'est calculé qu'entre deux relevés présents et ne peut être "
    "négatif ; une valeur qui diminue produit delta_bytes UNKNOWN et un "
    "événement de réinitialisation daté de l'observation qui l'a révélée.",
    "memory.swap.current est une jauge échantillonnée : une diminution "
    "observée peut être une remise à zéro du compteur ou une vraie baisse ; "
    "l'archive seule ne les distingue pas.",
    "COUNTER_ABSENT signale un compteur non relevé, jamais une valeur zéro "
    "mesurée.",
    "Aucune mesure système réelle : seul l'archive fourni est lu, sans "
    "réseau, sans accès hôte ni processus externe.",
]


def _load_versioned_report():
    """Load the exact versioned module whose contract this projection reuses."""
    path = Path(__file__).resolve().parents[2] / 'tools' / 'm01_resource_report.py'
    if path.is_file():
        spec = importlib.util.spec_from_file_location(
            'jarvis_versioned_m01_resource_report', path)
        if spec is None or spec.loader is None:
            raise ImportError('versioned resource report not loadable: ' + str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    from tools import m01_resource_report  # repository package fallback
    return m01_resource_report


REPORT = _load_versioned_report()
MAX_BYTES = REPORT.MAX_BYTES


def _wall_date(row):
    """Wall date taken from the row only; missing stays unknown, never invented."""
    for key in ('end_wall_ns', 'wall_ns'):
        value = row.get(key)
        if value is not None:
            return REPORT.integer(value)
    return None


def _observation(counters, mono, wall, prior):
    """One dated sample with separated value and continuity axes."""
    present = 'swap_current_bytes' in counters
    value = counters['swap_current_bytes'] if present else None
    if not present:
        state, continuity = VALUE_ABSENT, CONTINUITY_ABSENT
    else:
        state = VALUE_ZERO if value == 0 else VALUE_PRESENT
        if prior is None:
            continuity = CONTINUITY_FIRST
        elif value < prior[1]:
            continuity = CONTINUITY_RESET
        else:
            continuity = CONTINUITY_CONTINUOUS
    delta = None
    if continuity == CONTINUITY_CONTINUOUS:
        delta = value - prior[1]  # non-negative by construction
    return {
        'observed_at_monotonic_ns': mono,
        'observed_at_wall_ns': wall,
        'value_bytes': value,
        'value_state': state,
        'continuity': continuity,
        'delta_bytes': delta,
    }


def _dated_swap_pass(raw):
    """Dated swap observations extracted with the versioned normalizer."""
    groups = {}
    for number, line in enumerate(raw.decode('utf-8').splitlines(), 1):
        try:
            row = json.loads(line, object_pairs_hook=REPORT.unique_pairs)
            key, _identity, mono, _peak, _cap, _events, counters = REPORT.normalize(row)
            wall = _wall_date(row)
        except (KeyError, TypeError, ValueError, IndexError, RecursionError) as exc:
            raise ValueError('invalid snapshot line ' + str(number)) from exc
        group = groups.get(key)
        if group is None:
            group = {'observations': [], 'value_state_counts': {},
                     'continuity_counts': {}, 'reset_events': [],
                     'reset_count': 0, '_last_present': None}
            groups[key] = group
        prior = group['_last_present']
        observation = _observation(counters, mono, wall, prior)
        group['observations'].append(observation)
        for field, name in (('value_state_counts', 'value_state'),
                            ('continuity_counts', 'continuity')):
            counts = group[field]
            counts[observation[name]] = counts.get(observation[name], 0) + 1
        if observation['continuity'] == CONTINUITY_RESET:
            group['reset_events'].append({
                'observed_at_monotonic_ns': mono,
                'previous_observed_at_monotonic_ns': prior[0],
                'previous_value_bytes': prior[1],
                'value_bytes': observation['value_bytes'],
                'delta_bytes': None,
                'reset_date': RESET_DATE_UNKNOWN,
            })
            group['reset_count'] += 1
        if 'swap_current_bytes' in counters:
            group['_last_present'] = (mono, counters['swap_current_bytes'])
    for group in groups.values():
        group.pop('_last_present')
    return groups


def project(raw):
    """Versioned resource report plus the dated swap discontinuity projection.

    ``REPORT.summarize`` performs the structural contract checks (identity,
    dates, limits, counters) on the archive; this function then projects the
    swap discontinuities of the very same lines onto that report.
    """
    report = REPORT.summarize(raw)
    dated = _dated_swap_pass(raw)
    for run in report['runs']:
        key = (run['unit'], run['invocation_id'])
        if key not in dated:
            raise ValueError('dated swap projection unavailable for run')
        run['swap_discontinuity'] = dated.pop(key)
    if dated:
        raise ValueError('dated swap observations without matching run')
    report['swap_projection'] = {
        'scope': SWAP_PROJECTION_SCOPE,
        'qualified': False,
        'source': SWAP_SOURCE,
        'notes': list(NOTES),
    }
    return report


def markdown(report):
    """Versioned markdown report plus the dated swap discontinuity section."""
    lines = [REPORT.markdown(report), '',
             '## Swap — observations datées et discontinuités (projection)', '',
             '| Unité | InvocationID | Date monotone (ns) | Date murale (ns) '
             '| État du compteur | Continuité | Valeur (octets) | Delta (octets) |',
             '|---|---|---:|---:|---|---|---:|---:|']

    def cell(value):
        return 'UNKNOWN' if value is None else str(value)

    for run in report['runs']:
        discontinuity = run['swap_discontinuity']
        for observation in discontinuity['observations']:
            lines.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
                run['unit'], run['invocation_id'],
                observation['observed_at_monotonic_ns'],
                cell(observation['observed_at_wall_ns']),
                observation['value_state'], observation['continuity'],
                cell(observation['value_bytes']), cell(observation['delta_bytes'])))
    lines += ['', '### Événements de réinitialisation observés '
              '(date du reset non établie par l\'archive)', '',
              '| Unité | InvocationID | Observation (ns monotone) '
              '| Observation précédente (ns monotone) | Valeur précédente (octets) '
              '| Valeur observée (octets) | Delta (octets) | Date du reset |',
              '|---|---|---:|---:|---:|---:|---|---|']
    for run in report['runs']:
        for event in run['swap_discontinuity']['reset_events']:
            lines.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
                run['unit'], run['invocation_id'],
                event['observed_at_monotonic_ns'],
                event['previous_observed_at_monotonic_ns'],
                event['previous_value_bytes'], event['value_bytes'],
                cell(event['delta_bytes']), event['reset_date']))
    lines += ['', '### Limites de la projection', '']
    lines += ['- ' + note for note in report['swap_projection']['notes']]
    lines += ['qualified = false']
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        with args.archive.open('rb') as handle:
            report = project(handle.read(MAX_BYTES + 1))
    except (OSError, ValueError) as exc:
        print('BLOCK_ARCHIVE: ' + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True) if args.json else markdown(report))
    return 0


if __name__ == '__main__':
    sys.exit(main())
