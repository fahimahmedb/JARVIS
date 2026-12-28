#!/usr/bin/env python3
"""Candidate markdown formatter with explicit units (M01, OWNER-20261227-G).

Renders the synthesized quantities of the archived M01 cgroup summaries
produced by ``tools/m01_resource_report.py`` (``summarize``) with one
explicit unit on every scaled cell. The candidate reuses the versioned
summary contract; it adds no network, no live inspection and no verdict.

Guarantees exercised by the paired tests:
* A missing quantity renders UNKNOWN and is never emitted as a zero;
  a sampled zero stays a measured zero.
* Scale factors come only from the canonical unit table; a conversion
  between different dimensions (bytes to seconds, counts to bytes, an
  unknown unit) is refused as an inconsistent scale change.
* ``qualified`` is never promoted: the footer always states false.

Wiring: ``markdown`` is a drop-in replacement for the versioned render
function of ``tools/m01_resource_report.py`` (same call contract
``markdown(summarize(archive))``). ``wire`` performs the single-point
branchement on an imported report module and returns a restore handle;
the paired tests exercise it through the versioned ``main()`` render
path, so no production file needs editing here for the candidate to be
proven branchable.
"""
from __future__ import annotations

import math

UNKNOWN = 'UNKNOWN'


class UnitError(ValueError):
    """Unknown unit, non-numeric quantity or inconsistent scale change."""


# Canonical units: label -> (dimension, factor toward the dimension base).
# Kio/Mio/Gio follow the French labels used by the versioned report.
UNITS = {
    'B': ('bytes', 1),
    'Kio': ('bytes', 1024),
    'Mio': ('bytes', 1024 ** 2),
    'Gio': ('bytes', 1024 ** 3),
    'ns': ('duration', 1e-9),
    'us': ('duration', 1e-6),
    'ms': ('duration', 1e-3),
    's': ('duration', 1.0),
    'n': ('count', 1),
}

# Source unit of every rendered quantity of the archived summary contract.
FIELD_UNITS = {
    'samples': 'n',
    'observed_peak_bytes': 'B',
    'memory_max_bytes': 'B',
    'remaining_bytes': 'B',
    'max_sampled_current_bytes': 'B',
    'current_samples': 'n',
    'limit_samples': 'n',
    'elapsed_ns': 'ns',
    'usage_usec': 'us',
    'throttled_usec': 'us',
    'read_bytes': 'B',
    'workingset_refault_file': 'n',
    'io_full_usec': 'us',
}
EVENT_FIELDS = ('max', 'oom', 'oom_kill')

# Default presentation targets: same dimension, one explicit unit per cell.
DEFAULT_DISPLAY = {
    'observed_peak_bytes': 'Mio',
    'memory_max_bytes': 'Mio',
    'remaining_bytes': 'Mio',
    'max_sampled_current_bytes': 'Mio',
    'read_bytes': 'Mio',
    'elapsed_ns': 's',
    'usage_usec': 's',
    'throttled_usec': 's',
    'io_full_usec': 's',
}


def _precision(precision):
    if type(precision) is not int or not 0 <= precision <= 12:
        raise UnitError('invalid precision: ' + repr(precision))
    return precision


def number(value, field='quantity'):
    """A finite int/float, or refusal. Missing data belongs to UNKNOWN."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise UnitError(field + ': numeric quantity required, got ' + type(value).__name__)
    if isinstance(value, float) and not math.isfinite(value):
        raise UnitError(field + ': non-finite quantity')
    return value


def convert(value, unit, to_unit, field='quantity'):
    """Scale one quantity between canonical units of one same dimension."""
    if unit not in UNITS:
        raise UnitError('unknown source unit: ' + repr(unit))
    if to_unit not in UNITS:
        raise UnitError('unknown target unit: ' + repr(to_unit))
    source_dimension, source_factor = UNITS[unit]
    target_dimension, target_factor = UNITS[to_unit]
    if source_dimension != target_dimension:
        raise UnitError('inconsistent scale change: ' + unit + ' (' + source_dimension
                        + ') -> ' + to_unit + ' (' + target_dimension + ')')
    return number(value, field) * source_factor / target_factor


def format_quantity(value, unit, display=None, precision=3, field='quantity'):
    """One markdown cell: the scaled value with its explicit unit, or UNKNOWN."""
    _precision(precision)
    target = unit if display is None else display
    if unit not in UNITS:
        raise UnitError('unknown source unit: ' + repr(unit))
    if target not in UNITS:
        raise UnitError('unknown target unit: ' + repr(target))
    if value is None:
        # Even for missing data, an incoherent scale change is refused here
        # so a bad override cannot hide behind UNKNOWN.
        convert(1, unit, target, field)
        return UNKNOWN
    scaled = convert(value, unit, target, field)
    if UNITS[target][0] == 'count':
        if not float(scaled).is_integer():
            raise UnitError(field + ': count must be an integer, got ' + repr(value))
        return str(int(scaled))
    return '{:.{p}f} {}'.format(scaled, target, p=precision)


def _display_units(overrides):
    units = dict(DEFAULT_DISPLAY)
    for field, target in (overrides or {}).items():
        if field not in FIELD_UNITS:
            raise UnitError('unknown report field: ' + repr(field))
        # Refuses a cross-dimension override (bytes shown as seconds, ...).
        convert(1, FIELD_UNITS[field], target, field)
        units[field] = target
    return units


def _cell(row, field, display, precision):
    unit = FIELD_UNITS[field]
    return format_quantity(row.get(field), unit, display.get(field, unit), precision, field)


def _events(row):
    events = row['events']
    values = []
    for key in EVENT_FIELDS:
        value = events[key]
        if isinstance(value, bool) or type(value) is not int:
            raise UnitError('events.' + key + ': integer counter required')
        values.append(str(value))
    return ' / '.join(values)


def _limits(swap, display, precision):
    parts = []
    for limit in swap['limits_observed']:
        if limit == 'max':
            parts.append('max')
        else:
            target = display.get('max_sampled_current_bytes', 'Mio')
            parts.append(format_quantity(limit, 'B', target, precision, 'limits_observed'))
    return ', '.join(parts) or UNKNOWN


def render_markdown(report, display_units=None, precision=3):
    """Markdown report of an archived summary; every scaled cell carries its unit."""
    if not isinstance(report, dict):
        raise UnitError('report must be the mapping returned by summarize()')
    runs = report['runs']
    if not isinstance(runs, list) or not runs:
        raise UnitError('report runs must be a non-empty list')
    _precision(precision)
    display = _display_units(display_units)
    lines = [
        '# M01 — Diagnostic mémoire (candidat, unités explicites par cellule)',
        '',
        'Observations archivées synthétisées, pas un état temps réel ni une qualification de coexistence.',
        '',
        '| Unité | InvocationID | Échantillons (nombre) | Pic observé | Plafond | Marge | max / oom / oom_kill (nombre) | Diagnostic |',
        '|---|---|---:|---:|---:|---:|---|---|',
    ]
    for row in runs:
        lines.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            row['unit'], row['invocation_id'],
            _cell(row, 'samples', display, precision),
            _cell(row, 'observed_peak_bytes', display, precision),
            _cell(row, 'memory_max_bytes', display, precision),
            _cell(row, 'remaining_bytes', display, precision),
            _events(row), row['status']))
    lines += ['', '## Swap — valeurs échantillonnées, pas un pic de vie', '',
              '| Unité | InvocationID | Maximum swap échantillonné | Relevés usage / total (nombre) | Limites observées | Relevés limite / total (nombre) |',
              '|---|---|---:|---:|---|---:|']
    for row in runs:
        swap = row['swap_observations']
        samples = _cell(row, 'samples', display, precision)
        lines.append('| {} | {} | {} | {} / {} | {} | {} / {} |'.format(
            row['unit'], row['invocation_id'],
            _cell(swap, 'max_sampled_current_bytes', display, precision),
            _cell(swap, 'current_samples', display, precision), samples,
            _limits(swap, display, precision),
            _cell(swap, 'limit_samples', display, precision), samples))
    lines += ['', '## Activité mesurée entre premier et dernier relevés', '',
              '| Unité | InvocationID | Fenêtre | CPU | Throttling agrégé | Lecture disque | Refaults fichier (nombre) | PSI I/O full |',
              '|---|---|---:|---:|---:|---:|---:|---:|']
    for row in runs:
        interval = row['observed_interval'] or {}
        lines.append('| {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            row['unit'], row['invocation_id'],
            _cell(interval, 'elapsed_ns', display, precision),
            _cell(interval, 'usage_usec', display, precision),
            _cell(interval, 'throttled_usec', display, precision),
            _cell(interval, 'read_bytes', display, precision),
            _cell(interval, 'workingset_refault_file', display, precision),
            _cell(interval, 'io_full_usec', display, precision)))
    lines += ['',
              '- UNKNOWN = donnée absente, jamais rendue comme zéro ; un zéro échantillonné reste une mesure réelle.',
              '- Échelles issues du seul tableau canonique ; une conversion entre dimensions (octets vers secondes, compteurs vers octets) est refusée.',
              '- Fenêtres partielles entre premier et dernier relevés ; compteurs non additionnés entre échantillons.',
              '- Un événement max signale une rencontre du plafond, pas nécessairement un OOM.',
              'qualified = false']
    return '\n'.join(lines)


# Exact header emitted by the versioned tools/m01_resource_report.markdown.
PROD_HEADER = '# M01 — Diagnostic mémoire (pilote en lecture seule)'


def markdown(report, precision=3):
    """Drop-in replacement for the versioned render function.

    Called exactly like ``tools/m01_resource_report.markdown(report)``:
    one positional report from ``summarize``. The production branchement
    is then a single binding, performed by ``wire`` below.
    """
    return render_markdown(report, display_units=None, precision=precision)


def wire(module):
    """Branch the candidate into a report module implementing the pinned contract.

    Replaces ``module.markdown`` (used by its ``main`` render path) with the
    candidate formatter and returns a zero-argument ``restore`` reinstating
    the previous function. Refuses a module without the pinned contract
    instead of silently mis-rendering.
    """
    for name in ('summarize', 'markdown'):
        if not callable(getattr(module, name, None)):
            raise UnitError('module lacks the report contract: ' + name)
    previous = module.markdown
    module.markdown = markdown

    def restore():
        module.markdown = previous

    return restore
