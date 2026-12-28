"""Tool-answer evidence for a synthetic context fixture (DEV candidate).

Reads the versioned ``answer_matches`` contract in
``tools/m01_context_fixture.py`` and adapts a synthetic fixture response to
it, keeping the tool observation as a separate, independently supplied
trace (OWNER-20261227-G-M01).

Scope and limits, mirroring the versioned module:
- Reuses ``Fixture``, ``make_fixture`` and ``answer_matches`` from the
  pinned versioned source; their checks are never reimplemented here.
- Synthetic, local and fixture-only: no network, no model, no inference and
  no production effect. Matching an answer is not a T-CU03 or product
  qualification: every verdict keeps ``qualified`` False.
- A response whose content is correct does not establish the result when
  the independently observed tool value is different or absent.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCOPE = 'synthetic_fixture_tool_answer_evidence_only'
# Mirrors the length bound of the versioned answer_matches contract.
MAX_RESPONSE_CHARS = 4096


def _load_versioned_contract():
    """Import the pinned interface from its versioned location, not a copy."""
    roots = []
    try:
        roots.append(Path(__file__).resolve().parents[2])
    except IndexError:
        pass
    roots.append(Path.cwd())
    for root in roots:
        source = root / 'tools' / 'm01_context_fixture.py'
        if not source.is_file():
            continue
        if str(root) not in sys.path:
            sys.path.append(str(root))
        from tools import m01_context_fixture
        loaded = Path(m01_context_fixture.__file__).resolve()
        if loaded != source.resolve():
            raise ImportError(f'imported {loaded} instead of the versioned {source}')
        return m01_context_fixture
    raise ImportError('versioned tools/m01_context_fixture.py not found')


CONTRACT = _load_versioned_contract()
Fixture = CONTRACT.Fixture
make_fixture = CONTRACT.make_fixture
answer_matches = CONTRACT.answer_matches


def _expected_oracle(fixture):
    """Resolve the fixture oracle, enforcing the make_fixture guarantees.

    make_fixture always emits ordered pairs whose receipt is a non-empty
    string; validating that here turns the versioned contract's late
    KeyError into an early, explicit precondition failure.
    """
    try:
        expected = dict(fixture.oracle)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError('fixture oracle must be ordered key/value pairs') from exc
    receipt = expected.get('receipt')
    if not isinstance(receipt, str) or not receipt:
        raise ValueError('fixture oracle must declare a non-empty receipt string')
    return expected


def adapt_response(fixture):
    """Adapt the synthetic response to the answer_matches contract.

    Produces exactly the JSON object the fixture prompt asks for: string
    fields begin, middle, end and receipt, nothing else, in canonical form.
    The independent tool observation is deliberately not an input here; it
    stays a separate trace supplied later to evaluate_tool_answer.
    Raises ValueError if the adapted text would exceed the versioned
    contract bound or would not satisfy the contract's content check.
    """
    expected = _expected_oracle(fixture)
    text = json.dumps(expected, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'))
    if len(text) > MAX_RESPONSE_CHARS:
        raise ValueError('adapted response exceeds the contract size bound')
    if not response_matches_fixture(fixture, text):
        raise ValueError('adapted response does not satisfy the answer_matches contract')
    return text


def response_matches_fixture(fixture, response_text):
    """Exact fixture<->response content correspondence (content half only).

    Reuses the versioned answer_matches contract, feeding it the fixture's
    own declared receipt as a tautological observation so that only the
    content condition is evaluated. This compares the fixture with the
    response and NEVER establishes the tool-answer result: only
    evaluate_tool_answer with an independent observation does.
    """
    expected = _expected_oracle(fixture)
    return bool(answer_matches(fixture, response_text,
                               observed_tool_value=expected['receipt']))


def evaluate_tool_answer(fixture, response_text, *, observed_tool_value):
    """Verify a fixture response against the versioned contract.

    observed_tool_value must come from the caller's independent tool
    trace; omitting it raises TypeError exactly like the versioned
    answer_matches, so no result can be established silently.
    established is precisely the contract verdict: a correct response
    content with a different or absent tool value is never established.
    Returns local evidence only; qualified stays False.
    """
    expected = _expected_oracle(fixture)
    established = answer_matches(fixture, response_text,
                                 observed_tool_value=observed_tool_value)
    content_matches = response_matches_fixture(fixture, response_text)
    if observed_tool_value is None:
        observation = 'ABSENT'
    elif observed_tool_value == expected['receipt']:
        observation = 'MATCH'
    else:
        observation = 'DIFFERENT'
    if established:
        reason = 'ESTABLISHED'
    elif not content_matches and observation != 'MATCH':
        reason = 'ANSWER_CONTENT_AND_TOOL_OBSERVATION_MISMATCH'
    elif not content_matches:
        reason = 'ANSWER_CONTENT_MISMATCH'
    elif observation == 'ABSENT':
        reason = 'TOOL_OBSERVATION_ABSENT'
    else:
        reason = 'TOOL_OBSERVATION_DIFFERENT'
    return {
        'scope': SCOPE,
        'qualified': False,
        'established': bool(established),
        'answer_content_matches': bool(content_matches),
        'tool_observation': observation,
        'reason': reason,
    }
