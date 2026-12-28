"""Probe-phase refusal calibration boundary inclusivity handoff.

Emits a structured boundary handoff for review readback when probe counts
and calibration values satisfy an explicitly-inclusive or explicitly-exclusive
threshold.  Refuses with a reason code on ambiguity or missing data.
"""
import math

BOUNDARY_REASONS = frozenset({
    'MISSING_PROBE_COUNT',
    'NON_FINITE_CALIBRATION',
    'MISSING_INCLUDESIVITY',
    'BOUNDARY_EXCLUSIVE_EQUALITY',
})

HANDOFF_SCHEMA = 'refusal_calibration_boundary.v1'


def calibration_boundary(threshold, *, inclusive=None):
    if inclusive is None:
        return {'threshold': threshold, 'inclusive': None, 'defined': False}
    return {'threshold': threshold, 'inclusive': bool(inclusive), 'defined': True}


def emit_boundary_handoff(probe_count, calibration, boundary):
    if probe_count is None:
        return {'schema': HANDOFF_SCHEMA, 'emitted': False, 'reason': 'MISSING_PROBE_COUNT'}
    if calibration is None or not isinstance(calibration, (int, float)) or not math.isfinite(calibration):
        return {'schema': HANDOFF_SCHEMA, 'emitted': False, 'reason': 'NON_FINITE_CALIBRATION'}
    if not isinstance(boundary, dict) or not boundary.get('defined', False):
        return {'schema': HANDOFF_SCHEMA, 'emitted': False, 'reason': 'MISSING_INCLUDESIVITY'}
    threshold = boundary['threshold']
    inclusive = boundary['inclusive']
    if not isinstance(threshold, (int, float)) or not math.isfinite(threshold):
        return {'schema': HANDOFF_SCHEMA, 'emitted': False, 'reason': 'NON_FINITE_CALIBRATION'}
    meets = calibration >= threshold if inclusive else calibration > threshold
    if not meets:
        return {'schema': HANDOFF_SCHEMA, 'emitted': False, 'reason': 'BOUNDARY_EXCLUSIVE_EQUALITY',
                'threshold': threshold, 'inclusive': inclusive, 'calibration': calibration}
    return {'schema': HANDOFF_SCHEMA, 'emitted': True, 'reason': None,
            'threshold': threshold, 'inclusive': inclusive, 'calibration': calibration,
            'probe_count': probe_count, 'meets': meets}


def evaluate_phase_boundary_receipts(receipts, *, epoch, build, boundaries):
    results = []
    for receipt in receipts:
        probe_count = receipt.get('probe_count')
        calibration = receipt.get('calibration')
        family = receipt.get('family', 'unknown')
        boundary = boundaries.get(family)
        handoff = emit_boundary_handoff(probe_count, calibration, boundary)
        handoff['family'] = family
        handoff['epoch'] = epoch
        handoff['build'] = build
        results.append(handoff)
    return {'schema': HANDOFF_SCHEMA, 'phase': 'probe', 'epoch': epoch, 'build': build,
            'handoffs': results, 'emitted_count': sum(1 for h in results if h['emitted']),
            'refused_count': sum(1 for h in results if not h['emitted'])}
