#!/usr/bin/env python3
"""Owner 20261227-G - comparaison candidat / reference du pilote M02.

Composant DEV isole, fixture entierement synthetique. Il reutilise la source
versionnee tools/m02_pilot_reference.py (parse_pilot_json, expected,
reference) sans la dupliquer, et rend un rapport qui distingue :

  - expected    : valeur attendue, calculee par la reference deterministe ;
  - proposed    : valeur proposee, uniquement si elle est strictement typée
                  dans le domaine {A, B, PARK} ;
  - deviation / deviation_class : type d'ecart (valeur, forme de reponse,
                  entree invalide) et verdict compatible reference() ;
  - decision / candidate / scope / mode / execution_authorized / promotion :
                  cles conservees du contrat reference().

Un texte explicatif n'est jamais considere comme une valeur calculee ; une
reponse en doublon ou non typee est refusee avant toute comparaison, comme
une entree fixture portant un doublon (cle JSON repetee ou tache repetee).
execution_authorized et promotion restent False partout.

Aucun modele, reseau, projet reel, ecriture, autorisation d'execution ni
service persistant.
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

CHOICES = ("A", "B", "PARK")

REFERENCE_SOURCE_NAME = "m02_pilot_reference.py"

DEV_NOT_APPLIED = "NOT_APPLIED"
DEV_NONE = "NONE"
DEV_VALUE_MISMATCH = "VALUE_MISMATCH"
DEV_EXPLANATORY_TEXT = "EXPLANATORY_TEXT"
DEV_UNTYPED = "UNTYPED"
DEV_DUPLICATE = "DUPLICATE"
DEV_INVALID_FIXTURE = "INVALID_FIXTURE"
DEVIATIONS = (
    DEV_NOT_APPLIED,
    DEV_NONE,
    DEV_VALUE_MISMATCH,
    DEV_EXPLANATORY_TEXT,
    DEV_UNTYPED,
    DEV_DUPLICATE,
    DEV_INVALID_FIXTURE,
)

CLS_NONE = "NONE"
CLS_VALUE = "VALUE"
CLS_SHAPE = "RESPONSE_SHAPE"
CLS_INPUT = "INPUT"
DEVIATION_CLASSES = (CLS_NONE, CLS_VALUE, CLS_SHAPE, CLS_INPUT)

VER_REFERENCE_ONLY = "REFERENCE_ONLY"
VER_MATCH = "MATCH_REFERENCE_ONLY"
VER_MISMATCH = "BLOCK_MODEL_MISMATCH"
VER_UNTYPED = "BLOCK_UNTYPED_RESPONSE"
VER_DUPLICATE = "BLOCK_DUPLICATE_RESPONSE"
VER_INVALID = "BLOCK_INVALID_INPUT"
VERDICTS = (
    VER_REFERENCE_ONLY,
    VER_MATCH,
    VER_MISMATCH,
    VER_UNTYPED,
    VER_DUPLICATE,
    VER_INVALID,
)

REPORT_KEYS = (
    "scope",
    "mode",
    "decision",
    "candidate",
    "expected",
    "proposed",
    "deviation",
    "deviation_class",
    "verdict",
    "execution_authorized",
    "promotion",
)

_REFERENCE = None


def _versioned_source_path():
    """Locate the versioned reference relative to this file, not the cwd."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "tools" / REFERENCE_SOURCE_NAME
        if candidate.is_file():
            return candidate
    return None


def load_reference():
    """Return the module loaded from the actual versioned reference source.

    Bytecode cache writes are disabled while loading so the component never
    creates files outside its owned paths.
    """
    global _REFERENCE
    if _REFERENCE is not None:
        return _REFERENCE
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        path = _versioned_source_path()
        if path is None:
            from tools import m02_pilot_reference as module  # pragma: no cover

            _REFERENCE = module
            return _REFERENCE
        existing = sys.modules.get("tools.m02_pilot_reference")
        if existing is not None:
            known = getattr(existing, "__file__", None)
            if known and Path(known).resolve() == path:
                _REFERENCE = existing
                return _REFERENCE
        spec = importlib.util.spec_from_file_location(
            "jarvis_m02_pilot_reference_versioned", str(path)
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _REFERENCE = module
        return _REFERENCE
    finally:
        sys.dont_write_bytecode = previous


def _has_duplicate(values):
    """True when a repeated value appears (works for unhashable values)."""
    seen = []
    for value in values:
        for previous in seen:
            if type(previous) is type(value) and previous == value:
                return True
        seen.append(value)
    return False


def classify_candidate(candidate, expected):
    """Classify a candidate value against the expected decision.

    Returns (deviation, deviation_class, proposed, verdict). proposed holds
    the typed value only when the candidate is strictly in the decision
    domain; explanatory text, untyped and duplicate answers never become a
    proposed value.
    """
    if candidate is None:
        return DEV_NOT_APPLIED, CLS_NONE, None, VER_REFERENCE_ONLY
    if type(candidate) is str:
        if candidate in CHOICES:
            if candidate == expected:
                return DEV_NONE, CLS_NONE, candidate, VER_MATCH
            return DEV_VALUE_MISMATCH, CLS_VALUE, candidate, VER_MISMATCH
        return DEV_EXPLANATORY_TEXT, CLS_SHAPE, None, VER_UNTYPED
    if type(candidate) in (list, tuple):
        if _has_duplicate(candidate):
            return DEV_DUPLICATE, CLS_SHAPE, None, VER_DUPLICATE
        return DEV_UNTYPED, CLS_SHAPE, None, VER_UNTYPED
    return DEV_UNTYPED, CLS_SHAPE, None, VER_UNTYPED


def _report(expected, proposed, deviation, deviation_class, verdict, candidate):
    return {
        "scope": "synthetic_only",
        "mode": "deterministic_reference_not_ai",
        "decision": expected,
        "candidate": candidate,
        "expected": expected,
        "proposed": proposed,
        "deviation": deviation,
        "deviation_class": deviation_class,
        "verdict": verdict,
        "execution_authorized": False,
        "promotion": False,
    }


def _invalid(candidate):
    return _report(
        expected=None,
        proposed=None,
        deviation=DEV_INVALID_FIXTURE,
        deviation_class=CLS_INPUT,
        verdict=VER_INVALID,
        candidate=candidate,
    )


def compare(raw_fixture, candidate=None):
    """Compare a candidate answer to the deterministic reference.

    Fully synthetic fixtures only. The fixture is parsed by the versioned
    reference parser (duplicate keys, duplicate tasks, bounds and field
    sets are refused there); an invalid fixture yields BLOCK_INVALID_INPUT
    with no expected value. Returns a report distinguishing expected,
    proposed and the deviation type.
    """
    if not isinstance(raw_fixture, str):
        return _invalid(candidate)
    reference = load_reference()
    try:
        rows = reference.parse_pilot_json(raw_fixture)
    except (ValueError, TypeError):
        return _invalid(candidate)
    expected = reference.expected(rows)
    deviation, deviation_class, proposed, verdict = classify_candidate(
        candidate, expected
    )
    return _report(expected, proposed, deviation, deviation_class, verdict, candidate)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    fixture = parser.add_mutually_exclusive_group(required=True)
    fixture.add_argument("--synthetic-fixture-json")
    fixture.add_argument(
        "--synthetic-fixture-stdin",
        action="store_true",
        help="Read at most 2049 bytes from stdin; synthetic fixtures only.",
    )
    candidate = parser.add_mutually_exclusive_group()
    candidate.add_argument("--candidate", choices=CHOICES)
    candidate.add_argument(
        "--candidate-json",
        help=(
            "JSON-encoded candidate value; untyped, duplicate and "
            "explanatory responses are refused."
        ),
    )
    args = parser.parse_args(argv)
    if args.synthetic_fixture_stdin:
        raw = sys.stdin.buffer.read(2049)
        try:
            raw = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            pass  # non-decodable bytes: refused as invalid fixture
    else:
        raw = args.synthetic_fixture_json
    if args.candidate_json is not None:
        try:
            chosen = json.loads(args.candidate_json)
        except (ValueError, TypeError):
            chosen = args.candidate_json  # text, never a computed value
    else:
        chosen = args.candidate
    report = compare(raw, chosen)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["verdict"] in (VER_REFERENCE_ONLY, VER_MATCH) else 2


if __name__ == "__main__":
    sys.exit(main())
