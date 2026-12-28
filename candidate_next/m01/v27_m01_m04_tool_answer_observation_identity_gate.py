"""M01 tool-answer evidence admitted only through the M04 observation identity.

DEV candidate for V27-AI-M01-M01-M04-TOOL-ANSWER-OBSERV-36bafa05 (PRODUCT:F01).

This gate sequences two existing DEV candidates without reimplementing or
copying either of them:

- the M01 context-fixture tool-answer evidence
  (``owner_1227g_context_fixture_tool_answer_evidence``), which establishes an
  answer from content plus the independently observed tool value only;
- the M04 verify-observation identity report
  (``owner_1227g_bounded_reader_verify_observation_identity``), which decides
  whether one ``(request, binding, observation)`` triple really is the
  observation of *this* request and *this* lease.

Binding rule: the M04 identity check runs FIRST. The M01 answer evaluation is
executed only when the identity report is CONCORDANT, and the answer evidence
is accepted only then. Every other outcome returns explicit negative evidence
and the answer evaluation is not executed at all:

- ``OBSERVATION_IDENTITY_ABSENT``: request, binding or observation missing;
- ``OBSERVATION_IDENTITY_NOT_CONCORDANT``: the M04 report says NOT_CONCORDANT
  (foreign request, foreign lease, forged or stale observation, content
  mismatch, ...);
- ``OBSERVATION_IDENTITY_UNVERIFIED``: identity dimensions agree but the
  observation cannot be confirmed (no recompute, refused or useless
  recompute, underivable source vector) -- fail closed, never a silent pass;
- ``OBSERVATION_IDENTITY_CHECK_FAILED``: the identity check itself could not
  complete (exploding recompute, malformed report) -- fail closed;
- ``ANSWER_NOT_ESTABLISHED``: identity CONCORDANT but the M01 contract does
  not establish the answer.

An identity failure is never decided by byte or row equality: the M04 content
dimension is skipped as soon as any identity dimension mismatches, so a
replayed observation whose bytes or rows equal its own origin still fails the
gate with explicit negative evidence.

Scope and limits, mirroring both referenced candidates:
- synthetic, local and fixture-only: no network, no model, no inference, no
  filesystem write, no production mutation and no secrets;
- ``qualified`` is always False: this is local DEV evidence, not a T-CU03 nor
  any product qualification;
- ``observed_tool_value`` stays required and keyword-only exactly like the
  versioned ``answer_matches`` contract, so no result can be established when
  the independent tool trace is omitted.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_CANDIDATE_NEXT = _HERE.parent
_ROOT = _CANDIDATE_NEXT.parent

EVIDENCE_MODULE = 'owner_1227g_context_fixture_tool_answer_evidence'
M04_MODULE = 'owner_1227g_bounded_reader_verify_observation_identity'
EVIDENCE_PATH = _HERE / (EVIDENCE_MODULE + '.py')
M04_PATH = _CANDIDATE_NEXT / 'm04' / (M04_MODULE + '.py')

SCOPE = 'm01_tool_answer_bound_to_m04_observation_identity'

# Identity statuses: the three M04 verdicts plus two gate-only fail-closed
# states for an absent or un-completable check.
IDENTITY_ABSENT = 'ABSENT'
IDENTITY_FAILED = 'FAILED'
IDENTITY_CONCORDANT = 'CONCORDANT'
IDENTITY_NOT_CONCORDANT = 'NOT_CONCORDANT'
IDENTITY_UNVERIFIED = 'UNVERIFIED'

REASON_ESTABLISHED = 'ESTABLISHED'
REASON_ANSWER_NOT_ESTABLISHED = 'ANSWER_NOT_ESTABLISHED'
REASON_IDENTITY_ABSENT = 'OBSERVATION_IDENTITY_ABSENT'
REASON_IDENTITY_NOT_CONCORDANT = 'OBSERVATION_IDENTITY_NOT_CONCORDANT'
REASON_IDENTITY_UNVERIFIED = 'OBSERVATION_IDENTITY_UNVERIFIED'
REASON_IDENTITY_CHECK_FAILED = 'OBSERVATION_IDENTITY_CHECK_FAILED'

GATE_REASON_BY_STATUS = {
    IDENTITY_ABSENT: REASON_IDENTITY_ABSENT,
    IDENTITY_NOT_CONCORDANT: REASON_IDENTITY_NOT_CONCORDANT,
    IDENTITY_UNVERIFIED: REASON_IDENTITY_UNVERIFIED,
    IDENTITY_FAILED: REASON_IDENTITY_CHECK_FAILED,
}

RESULT_KEYS = frozenset({'scope', 'qualified', 'established', 'reason',
                          'observation_identity', 'answer'})
IDENTITY_KEYS = frozenset({'status', 'verdict', 'reason', 'checks', 'detail'})


def _preload(directory):
    """Expose one dependency directory without importing it yet."""
    text = str(directory)
    if text not in sys.path:
        sys.path.append(text)


_preload(_HERE)
_preload(_CANDIDATE_NEXT / 'm04')
_preload(_ROOT)

if not EVIDENCE_PATH.is_file():
    raise ImportError(f'M01 tool-answer evidence target not found: {EVIDENCE_PATH}')
if not M04_PATH.is_file():
    raise ImportError(f'M04 verify-observation identity target not found: {M04_PATH}')

import owner_1227g_context_fixture_tool_answer_evidence as EVIDENCE  # noqa: E402
import owner_1227g_bounded_reader_verify_observation_identity as M04_VERIFY  # noqa: E402

if Path(EVIDENCE.__file__).resolve() != EVIDENCE_PATH.resolve():
    raise ImportError(f'imported {EVIDENCE.__file__} instead of the M01 evidence target')
if Path(M04_VERIFY.__file__).resolve() != M04_PATH.resolve():
    raise ImportError(f'imported {M04_VERIFY.__file__} instead of the M04 identity target')
if (M04_VERIFY.CONCORDANT, M04_VERIFY.NOT_CONCORDANT, M04_VERIFY.UNVERIFIED) != (
        IDENTITY_CONCORDANT, IDENTITY_NOT_CONCORDANT, IDENTITY_UNVERIFIED):
    raise ImportError('M04 verdict vocabulary drifted from this gate')


def _identity_result(status, reason, *, verdict=None, checks=None, detail=None):
    """One stable identity evidence object; every gate outcome carries it."""
    return {'status': status, 'verdict': verdict, 'reason': reason,
            'checks': checks, 'detail': detail}


def _verify_identity(request, binding, observation, rescan):
    """Run the M04 verify-observation identity; never raises, never passes alone."""
    if request is None or binding is None or observation is None:
        missing = [name.upper() for name, value in
                   (('request', request), ('binding', binding),
                    ('observation', observation)) if value is None]
        return _identity_result(
            IDENTITY_ABSENT, REASON_IDENTITY_ABSENT,
            detail='MISSING_' + '_AND_'.join(missing))
    try:
        report = M04_VERIFY.concordance_report(request, binding, observation,
                                                rescan=rescan)
    except Exception as exc:  # fail closed: an un-checkable identity never passes
        return _identity_result(IDENTITY_FAILED, REASON_IDENTITY_CHECK_FAILED,
                                detail=type(exc).__name__)
    if type(report) is not dict:
        return _identity_result(IDENTITY_FAILED, REASON_IDENTITY_CHECK_FAILED,
                                detail='REPORT_NOT_OBJECT')
    verdict = report.get('verdict')
    if M04_VERIFY.is_concordant(report):
        status = IDENTITY_CONCORDANT
    elif verdict == M04_VERIFY.NOT_CONCORDANT:
        status = IDENTITY_NOT_CONCORDANT
    elif verdict == M04_VERIFY.UNVERIFIED:
        status = IDENTITY_UNVERIFIED
    else:
        return _identity_result(IDENTITY_FAILED, REASON_IDENTITY_CHECK_FAILED,
                                detail='UNEXPECTED_VERDICT')
    checks = report.get('checks')
    if status == IDENTITY_CONCORDANT and type(checks) is not dict:
        return _identity_result(IDENTITY_FAILED, REASON_IDENTITY_CHECK_FAILED,
                                detail='REPORT_CHECKS_INVALID')
    return _identity_result(status, report.get('reason'), verdict=verdict,
                            checks=checks)


def evaluate_bound_tool_answer(fixture, response_text, *, observed_tool_value,
                               request=None, binding=None, observation=None,
                               rescan=None):
    """Accept tool-answer evidence only through a CONCORDANT observation identity.

    The M04 identity check always runs first: on any identity status other
    than CONCORDANT the M01 answer evaluation is not executed and the result is
    explicit negative evidence (``answer`` stays None). Only a CONCORDANT
    identity lets the M01 ``evaluate_tool_answer`` contract decide, and its
    verdict is embedded verbatim under ``answer``.

    ``observed_tool_value`` is required and keyword-only exactly like the
    versioned contract: omitting it raises TypeError before anything is
    established. ``request``, ``binding`` and ``observation`` default to None,
    which means an absent identity and therefore never a pass.

    Returns local evidence only; ``qualified`` is always False. This function
    never raises on adversarial identity input or a hostile recompute.
    """
    identity = _verify_identity(request, binding, observation, rescan)
    if identity['status'] != IDENTITY_CONCORDANT:
        return {'scope': SCOPE, 'qualified': False, 'established': False,
                'reason': GATE_REASON_BY_STATUS[identity['status']],
                'observation_identity': identity, 'answer': None}
    answer = EVIDENCE.evaluate_tool_answer(
        fixture, response_text, observed_tool_value=observed_tool_value)
    established = bool(answer.get('established'))
    return {'scope': SCOPE, 'qualified': False, 'established': established,
            'reason': REASON_ESTABLISHED if established
            else REASON_ANSWER_NOT_ESTABLISHED,
            'observation_identity': identity, 'answer': answer}


def is_established(result):
    """True only for an accepted result with a CONCORDANT identity."""
    return (type(result) is dict and result.get('established') is True
            and set(result) == set(RESULT_KEYS)
            and type(result.get('observation_identity')) is dict
            and result['observation_identity'].get('status')
            == IDENTITY_CONCORDANT)


def format_result(result):
    """Human-readable gate decision; the evidence itself stays in the dict."""
    identity = result.get('observation_identity')
    identity = identity if type(identity) is dict else {}
    lines = [f'gate {result.get("scope")}',
             f'established: {result.get("established")}',
             f'reason: {result.get("reason")}',
             f'observation_identity: {identity.get("status")} '
             f'verdict={identity.get("verdict")} '
             f'm04_reason={identity.get("reason")}']
    answer = result.get('answer')
    if answer is None:
        lines.append('answer: NOT_EVALUATED (identity not CONCORDANT)')
    else:
        lines.append(f'answer: established={answer.get("established")} '
                     f'reason={answer.get("reason")}')
    return '\n'.join(lines)
