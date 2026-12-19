"""Fictional DEV: compare word match with sufficiency of typed observations.

No inference, source acquisition or signature verification. Statement rows
are a trusted test transcription of facts explicitly in their pinned quote,
not facts parsed from arbitrary text. Neither arm can authorize or release.
"""
import json
import re
from hashlib import sha256

from closed_evidence_gate import InvalidEvidence, _unique_pairs
from lexical_evidence_reference import _tokens

SCHEMA = "JARVIS-M02-DEV-EVIDENCE-SUFFICIENCY/1"
UNKNOWN = "UNKNOWN"
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_SCOPE = ("subject", "revision", "kind")
_FACT = ("run", "window", "property", "value")
_TARGET = _FACT[:-1]
_MODES = {"OBSERVED", "CONDITIONAL", "PLANNED", "REPORTED"}


def _require(ok, reason):
    if not ok:
        raise InvalidEvidence(reason)


def _keys(x, keys):
    return type(x) is dict and set(x) == set(keys)


def _ids(x, keys):
    return all(type(x[k]) is str and _ID.fullmatch(x[k]) for k in keys)


def _text(x, max_len):
    return (type(x) is str and 0 < len(x) <= max_len and bool(x.strip())
            and all(ord(c) >= 32 and not 0xD800 <= ord(c) <= 0xDFFF for c in x))


def _bounded_list(x, lo, hi):
    return type(x) is list and lo <= len(x) <= hi


def _digest(raw):
    return sha256(raw).hexdigest()


def _case_digest(case):
    return _digest(json.dumps(case, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":"), allow_nan=False).encode("utf-8"))


def _bad_constant(_):
    raise InvalidEvidence("NON_FINITE_JSON")


def _source(row):
    _require(_keys(row, ("id", "excerpt", "statements", *_SCOPE))
             and _ids(row, ("id", *_SCOPE)) and row["id"] != UNKNOWN
             and _text(row["excerpt"], 800) and _bounded_list(row["statements"], 0, 16),
             "INVALID_SOURCE_ROW")
    spans = []
    for st in row["statements"]:
        _require(_keys(st, ("quote", "mode", *_FACT)) and _ids(st, _FACT)
                 and type(st["mode"]) is str and st["mode"] in _MODES
                 and _text(st["quote"], 800), "INVALID_STATEMENT")
        quote, excerpt = st["quote"], row["excerpt"]
        first = excerpt.find(quote)
        _require(first >= 0 and excerpt.find(quote, first + 1) == -1, "QUOTE_NOT_UNIQUE_OR_MISSING")
        end = first + len(quote)
        _require(not any(first < hi and lo < end for lo, hi in spans), "AMBIGUOUS_QUOTE_SPAN")
        spans.append((first, end))


def _load(raw, expected_sha256):
    _require(type(raw) is bytes and 1 <= len(raw) <= 131072 and _digest(raw) == expected_sha256,
             "INPUT_NOT_EXACT_PIN")
    try:
        index = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_bad_constant)
    except (ValueError, RecursionError) as exc:
        raise InvalidEvidence("INVALID_PUBLIC_BYTES") from exc
    _require(_keys(index, ("schema", "cases")) and index["schema"] == SCHEMA
             and _bounded_list(index["cases"], 1, 16), "OUTSIDE_DEV_CASE_SCHEMA")
    seen = set()
    for case in index["cases"]:
        _require(_keys(case, ("id", "question", "sources")) and _ids(case, ("id",))
                 and case["id"] not in seen and _bounded_list(case["sources"], 1, 8),
                 "INVALID_OR_DUPLICATED_CASE")
        seen.add(case["id"])
        q = case["question"]
        _require(_keys(q, ("text", *_SCOPE, *_FACT)) and _ids(q, (*_SCOPE, *_FACT))
                 and _text(q["text"], 420), "INVALID_QUESTION")
        ids = set()
        for row in case["sources"]:
            _source(row)
            _require(row["id"] not in ids, "DUPLICATED_SOURCE")
            ids.add(row["id"])
    return index["cases"]


def _in_exact_scope(question, sources):
    return tuple(s for s in sources if all(question[k] == s[k] for k in _SCOPE))


def _lexical(question, scoped):
    tokens = _tokens(question["text"])
    scores = {s["id"]: len(tokens & _tokens(s["excerpt"])) for s in scoped}
    best = max(scores.values(), default=0)
    top = [source for source, score in scores.items() if score == best]
    unique = len(top) == 1 and best >= 2
    return {"reference": top[0] if unique else UNKNOWN,
            "reason": "UNIQUE_WORD_OVERLAP" if unique else "NO_SINGLE_WORD_MATCH",
            "scores": scores, "statements_examined": 0}


def _sufficient(question, scoped):
    support, against = [], []
    examined = 0
    for src in scoped:
        holds = disagrees = False
        for st in src["statements"]:
            examined += 1
            if st["mode"] != "OBSERVED" or not all(st[k] == question[k] for k in _TARGET):
                continue
            if st["value"] == question["value"]:
                holds = True
            else:
                disagrees = True
        if holds:
            support.append(src["id"])
        if disagrees:
            against.append(src["id"])
    if against:
        reason = "CONTRADICTORY_OBSERVATION" if support else "OPPOSITE_OBSERVATION"
    elif len(support) == 0:
        reason = "NO_SUFFICIENT_OBSERVATION"
    elif len(support) > 1:
        reason = "NO_UNIQUE_SUPPORTING_SOURCE"
    else:
        reason = "UNIQUE_SUFFICIENT_OBSERVATION"
    return {"reference": support[0] if reason == "UNIQUE_SUFFICIENT_OBSERVATION" else UNKNOWN,
            "reason": reason, "support": support, "against": against, "statements_examined": examined}


def compare(raw, *, expected_sha256):
    """Report both first candidate decisions on one identical frozen input."""
    cases = _load(raw, expected_sha256)
    outcomes = []
    for case in cases:
        q = case["question"]
        scoped = _in_exact_scope(q, case["sources"])
        outcomes.append({"case": case["id"], "input_case_sha256": _case_digest(case),
                         "eligible_sources": [r["id"] for r in scoped],
                         "lexical": _lexical(q, scoped), "sufficient": _sufficient(q, scoped)})
    return {"schema": "JARVIS-M02-DEV-EVIDENCE-SUFFICIENCY-RESULT/1",
            "input_sha256": expected_sha256, "outcomes": outcomes,
            "models": 0, "source_reads": 0, "authority_granted": False, "advice_released": False,
            "trusted_annotations_not_extracted": True}
