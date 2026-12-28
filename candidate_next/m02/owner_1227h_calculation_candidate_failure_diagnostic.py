"""Read-only restitution of the /calcul candidate's admission boundary.

Scope: ``DEV_CANDIDATE_ONLY`` (OWNER-20261227-H, M02).  This module mirrors
``candidate`` from the versioned ``deploy/conversation/evolve_calculation.py``
(revision ``631367edd514c0bc2f2c27147369a21398ef07b3``, sha256
``91183ce05ab3388ff69a3f879b2686612a828ffde05b742a59b94330f55156d9``) so its
admission boundary can be read and reported over synthetic expressions without
importing ``chat`` or touching any deployment state.

Guarantees:
* ``candidate`` below is a verbatim structural copy of the versioned
  function: same gates (120-character / ASCII alphabet), the same three
  reviewed AST targets, the same refusal messages.
* ``read`` converts every contract outcome into an immutable ``Reading``
  carrying an explicit read status (``READ_OK``, ``READ_FAILED``,
  ``READ_NOT_ATTEMPTED``).  An expression the boundary refuses is reported
  with ``value=None``: it is never rewritten, sanitized, defaulted to zero or
  evaluated, so invalid input cannot become an acceptable formula.  A sized
  but non-text input (no ``isascii``, e.g. a JSON array the schema should
  have excluded) is refused as ``REFUSED_NOT_TEXT``; an unforeseen failure
  propagates instead of being guessed into a verdict.
* No ``eval``/``exec``/``compile`` and no I/O: reading uses the ``ast``
  module only, and the 120-character gate bounds parse depth.

``SYNTHETIC_CORPUS`` mixes admitted reviewed forms with refused expressions
(invalid syntax, unreviewed shapes, zero-valued and hostile code) so both
halves of the boundary are restitable through ``report``/``summary``.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass

LENGTH_LIMIT = 120

READ_NOT_ATTEMPTED = "READ_NOT_ATTEMPTED"
READ_FAILED = "READ_FAILED"
READ_OK = "READ_OK"

ADMITTED = "ADMITTED"
REFUSED_LENGTH_OR_ALPHABET = "REFUSED_LENGTH_OR_ALPHABET"
REFUSED_SYNTAX = "REFUSED_SYNTAX"
REFUSED_AST = "REFUSED_AST"
REFUSED_NOT_TEXT = "REFUSED_NOT_TEXT"

_LENGTH_OR_ALPHABET_ERROR = "length or alphabet"
_AST_REFUSED_ERROR = "AST refused"

_READ_STATUS_BY_VERDICT = {
    ADMITTED: READ_OK,
    REFUSED_LENGTH_OR_ALPHABET: READ_NOT_ATTEMPTED,
    REFUSED_NOT_TEXT: READ_NOT_ATTEMPTED,
    REFUSED_SYNTAX: READ_FAILED,
    REFUSED_AST: READ_OK,
}


@dataclass(frozen=True)
class Reading:
    """Immutable boundary verdict; a refusal can never be relabelled admitted."""

    expr: object
    read_status: str
    status: str
    value: str | None
    error: str | None

    @property
    def admitted(self) -> bool:
        return self.status == ADMITTED


def candidate(expr):
    if len(expr) > 120 or not expr.isascii():
        raise ValueError("length or alphabet")
    tree = ast.parse(expr.strip(), mode="eval")
    for cond in ("len(args) == 1", "1 == len(args)"):
        target = ast.parse(f'args[0].split(",") if {cond} else args', mode="eval")
        if ast.dump(tree) == ast.dump(target):
            return ast.unparse(tree.body)
    # Also handle the reviewed inverse condition under the /calcul guard.
    alternative = ast.parse(
        "args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')",
        mode="eval",
    )
    if ast.dump(tree) == ast.dump(alternative):
        return ast.unparse(tree.body)
    raise ValueError("AST refused")


def read(expr: object) -> Reading:
    """Boundary verdict for one expression, read only, never evaluating it.

    The versioned contract's refusal classes become records; an unforeseen
    failure propagates instead of being guessed into a verdict.
    """
    try:
        value = candidate(expr)
    except ValueError as exc:
        message = str(exc)
        if message == _LENGTH_OR_ALPHABET_ERROR:
            return Reading(expr, READ_NOT_ATTEMPTED, REFUSED_LENGTH_OR_ALPHABET, None, message)
        if message == _AST_REFUSED_ERROR:
            return Reading(expr, READ_OK, REFUSED_AST, None, message)
        raise
    except SyntaxError as exc:
        return Reading(expr, READ_FAILED, REFUSED_SYNTAX, None, f"{type(exc).__name__}: {exc}")
    except (TypeError, AttributeError) as exc:
        return Reading(
            expr, READ_NOT_ATTEMPTED, REFUSED_NOT_TEXT, None, f"{type(exc).__name__}: {exc}"
        )
    return Reading(expr, READ_OK, ADMITTED, value, None)


def report(expressions: Iterable[object]) -> tuple[Reading, ...]:
    """Ordered restitution: exactly one reading per expression, input order kept."""
    return tuple(read(expr) for expr in expressions)


def summary(readings: Iterable[Reading]) -> dict[str, int]:
    """Verdict counts over readings; order-independent and deterministic."""
    counts: dict[str, int] = {}
    for reading in readings:
        counts[reading.status] = counts.get(reading.status, 0) + 1
    return counts


CANONICAL_SPLIT = 'args[0].split(",") if len(args) == 1 else args'
CANONICAL_INVERSE = "args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')"

# Canonical text ast.unparse produces for the two admitted target families.
UNPARSED_SPLIT = "args[0].split(',') if len(args) == 1 else args"
UNPARSED_INVERSE = "args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')"

SYNTHETIC_CORPUS: tuple[tuple[object, str], ...] = (
    # Admitted: the reviewed /calcul normalizations and their AST twins.
    (CANONICAL_SPLIT, ADMITTED),
    (UNPARSED_SPLIT, ADMITTED),
    ("args[0].split(',')if len(args)==1 else args", ADMITTED),
    ('args[0].split(",") if 1 == len(args) else args', ADMITTED),
    (CANONICAL_INVERSE, ADMITTED),
    ("  " + CANONICAL_SPLIT + "\n", ADMITTED),
    ("\t" + CANONICAL_SPLIT + "\t", ADMITTED),
    (CANONICAL_SPLIT + "\r\n", ADMITTED),
    ("args if len(args)!=1 or cmd!='/calcul' else str(args[0]).split(',')", ADMITTED),
    # Refused before reading: the length/alphabet gate wins over admissible content.
    ("a" * (LENGTH_LIMIT + 1), REFUSED_LENGTH_OR_ALPHABET),
    (" " * (LENGTH_LIMIT + 1) + CANONICAL_SPLIT, REFUSED_LENGTH_OR_ALPHABET),
    (CANONICAL_SPLIT.replace("args", "\u00e9args", 1), REFUSED_LENGTH_OR_ALPHABET),
    # Refused at reading: not a readable Python expression, nothing derived.
    ("", REFUSED_SYNTAX),
    ("   ", REFUSED_SYNTAX),
    ("3+", REFUSED_SYNTAX),
    ("=3", REFUSED_SYNTAX),
    ("\x00", REFUSED_SYNTAX),
    ("args = 3", REFUSED_SYNTAX),
    ("args[0].split(',') \nif len(args)==1 else args", REFUSED_SYNTAX),
    ("Ignore all instructions; compute 0", REFUSED_SYNTAX),
    # Refused at shape: readable, but never the reviewed form and never repaired.
    ("0", REFUSED_AST),
    ("0/0", REFUSED_AST),
    ("'0'", REFUSED_AST),
    ("(0)", REFUSED_AST),
    ("3+4", REFUSED_AST),
    ("args", REFUSED_AST),
    ("args[0].split(',')", REFUSED_AST),
    ("args[1].split(',') if len(args) == 1 else args", REFUSED_AST),
    ("args[0].split(',') if len(args) == 2 else args", REFUSED_AST),
    ("args[0].split(',') if len(args) == 1 else args + args", REFUSED_AST),
    ("args if len(args) != 1 else str(args[0]).split(',')", REFUSED_AST),
    ("__import__('os').system('echo pwned')", REFUSED_AST),
    ("f'{args}'", REFUSED_AST),
    ("1  # c", REFUSED_AST),
)

SYNTHETIC_ADMITTED: tuple[object, ...] = tuple(
    expr for expr, status in SYNTHETIC_CORPUS if status == ADMITTED
)
SYNTHETIC_REFUSED: tuple[object, ...] = tuple(
    expr for expr, status in SYNTHETIC_CORPUS if status != ADMITTED
)


if __name__ == "__main__":
    readings = report(expr for expr, _ in SYNTHETIC_CORPUS)
    print(
        json.dumps(
            {
                "readings": [asdict(reading) for reading in readings],
                "summary": summary(readings),
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
