"""M02 refusal reason code calibration roundtrip handoff.

Emits refusal reason codes and calibration thresholds through the existing
probe receipt path (v30 train_receipt + phase_stdout). Roundtrip readback
preserves exact values; regressions fail explicitly.
"""
import json
import math
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v30_owner_probe_phase_receipt_exact_counts import train_receipt, phase_stdout

VALID_REFUSAL_CODES = frozenset([
    'CALIBRATION_EXCEEDS_TOLERANCE',
    'CALIBRATION_UNSTABLE_DRIFT',
    'CALIBRATION_UNDERFLOW',
    'CALIBRATION_NOISE_CEILING',
    'CALIBRATION_PROVENANCE_MISMATCH',
])

_CALIBRATION_KEYS = frozenset(['reason_code', 'calibration_threshold'])


class RefusalReasonCodeError(ValueError):
    """Raised when an unknown or missing refusal reason code is encountered."""


class CalibrationThresholdError(ValueError):
    """Raised when a calibration threshold is missing or invalid."""


class RoundtripValidationError(ValueError):
    """Raised when roundtrip envelope fields are missing."""


def _validate_threshold(val, context):
    if val is None:
        raise CalibrationThresholdError(
            '{}: calibration_threshold is missing'.format(context))
    if isinstance(val, bool):
        raise CalibrationThresholdError(
            '{}: calibration_threshold must not be bool'.format(context))
    if not isinstance(val, (int, float)):
        raise CalibrationThresholdError(
            '{}: calibration_threshold must be numeric, got {}'.format(
                context, type(val).__name__))
    if math.isnan(val) or math.isinf(val):
        raise CalibrationThresholdError(
            '{}: calibration_threshold must be finite, got {!r}'.format(
                context, val))


def _validate_reason_code(code, context):
    if code not in VALID_REFUSAL_CODES:
        raise RefusalReasonCodeError(
            '{}: unknown refusal reason code: {!r}'.format(context, code))


def make_refusal_receipt(family, *, reason_code, calibration_threshold, epoch,
                         build, lesson_tid, program, seq=0, receipt_id=None,
                         control_tid='ctrl-refusal'):
    """Create a train receipt via existing train_receipt, inject refusal fields."""
    _validate_reason_code(reason_code, 'creation')
    _validate_threshold(calibration_threshold, 'creation')
    receipt = train_receipt(family, epoch=epoch, build=build,
                            lesson_tid=lesson_tid, program=program,
                            control_tid=control_tid, seq=seq,
                            receipt_id=receipt_id)
    receipt['control']['reason_code'] = reason_code
    receipt['control']['calibration_threshold'] = calibration_threshold
    return receipt


def readback_refusal_fields(receipt):
    """Read reason_code and calibration_threshold with strict symmetric validation."""
    control = receipt.get('control')
    if not isinstance(control, dict):
        raise RefusalReasonCodeError(
            'readback: receipt has no control dict')
    if 'reason_code' not in control:
        raise RefusalReasonCodeError(
            'readback: control missing required key: reason_code')
    if 'calibration_threshold' not in control:
        raise CalibrationThresholdError(
            'readback: control missing required key: calibration_threshold')
    rc = control['reason_code']
    threshold = control['calibration_threshold']
    _validate_reason_code(rc, 'readback')
    _validate_threshold(threshold, 'readback')
    return rc, threshold


def verify_roundtrip(receipt):
    """Serialize via phase_stdout, deserialize, confirm strict equality."""
    if 'epoch' not in receipt:
        raise RoundtripValidationError(
            'roundtrip: receipt missing key: epoch')
    if 'build' not in receipt:
        raise RoundtripValidationError(
            'roundtrip: receipt missing key: build')
    control = receipt.get('control')
    if not isinstance(control, dict):
        raise RoundtripValidationError(
            'roundtrip: receipt missing control dict')
    if 'reason_code' not in control:
        raise RefusalReasonCodeError(
            'roundtrip: control missing reason_code')
    if 'calibration_threshold' not in control:
        raise CalibrationThresholdError(
            'roundtrip: control missing calibration_threshold')
    original_rc = control['reason_code']
    original_thr = control['calibration_threshold']
    payload_str = phase_stdout('train', [receipt],
                               epoch=receipt['epoch'], build=receipt['build'])
    payload = json.loads(payload_str)
    deserialized = payload['receipts'][0]
    rb_rc, rb_thr = readback_refusal_fields(deserialized)
    if rb_rc != original_rc:
        raise RefusalReasonCodeError(
            'roundtrip dropped reason_code: {!r} -> {!r}'.format(
                original_rc, rb_rc))
    if rb_thr != original_thr:
        raise CalibrationThresholdError(
            'roundtrip dropped calibration_threshold: {!r} -> {!r}'.format(
                original_thr, rb_thr))
    return {'reason_code': rb_rc,
            'calibration_threshold': rb_thr,
            'roundtrip_intact': True}
