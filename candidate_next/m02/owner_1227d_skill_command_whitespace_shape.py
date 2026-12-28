"""Truth-table candidate for the ``/jalon`` milestone-command lexical boundary.

Provenance.  The contract under test is ``select()`` in the versioned
``deploy/conversation/skills_runtime.py`` (JARVIS revision
70ea63553e596b8b684aa68582c129e41ea12b55, file sha256
0815c7d2882ef780aaef07c62e6fc23780b7062ebf9289fe4b75798e204275c7).
The reused API is identical: ``select(question)`` returns the exact
routed pair ``(milestone, variant)`` or ``None``.

Lexical boundary preserved.  The versioned command is matched with
``re.fullmatch(r"/jalon (M0[1-6])(?: (bilan|suite|preuves))?")`` applied
to ``question.strip()``.  That regex admits exactly the 24 canonical
strings enumerated in ``TRUTH_TABLE``: six milestones ``M01``-``M06``,
the default form (which routes to ``bilan``) and the three real variants
``bilan``, ``suite``, ``preuves``, each routed to its exact value.  A
table keyed on those canonical strings therefore routes the same
inputs to the same values as the versioned regex and refuses everything
else: added suffixes, unknown roles, unanchored commands, and internal
whitespace or control characters.  Leading and trailing whitespace is
trimmed by ``strip()`` before lookup, identical to the versioned
contract; internal whitespace or control characters survive the trim
and find no table row.

Execution boundary.  This module is data and lookup only: no imports,
no evaluation, no I/O, no side effect.  A refused command is never
executed.  DEV candidate only: not a product qualification, not a
deployment, no live or network effect.
"""

SOURCE_REVISION = "70ea63553e596b8b684aa68582c129e41ea12b55"
SOURCE_SHA256 = "0815c7d2882ef780aaef07c62e6fc23780b7062ebf9289fe4b75798e204275c7"

COMMAND = "/jalon"
MILESTONES = ("M01", "M02", "M03", "M04", "M05", "M06")
VARIANTS = ("bilan", "suite", "preuves")
DEFAULT_VARIANT = "bilan"

# Canonical command string -> exact routed value of the versioned select().
# ``variant is None`` denotes the default form, which the versioned contract
# routes to DEFAULT_VARIANT.  One row per milestone per admitted form:
# 6 milestones x (default + 3 real variants) = 24 rows.
TRUTH_TABLE = {
    COMMAND
    + " "
    + milestone
    + ("" if variant is None else " " + variant): (
        milestone,
        DEFAULT_VARIANT if variant is None else variant,
    )
    for milestone in MILESTONES
    for variant in (None,) + VARIANTS
}


def command(milestone, variant=None):
    """Return the canonical command string routed to (milestone, variant).

    Raises KeyError outside the admitted table; nothing is executed.
    """
    text = COMMAND + " " + milestone + ("" if variant is None else " " + variant)
    if text not in TRUTH_TABLE:
        raise KeyError(text)
    return text


def select(question):
    """Route a /jalon command to its exact (milestone, variant) pair.

    Boundary identical to the versioned contract: ``question.strip()``
    trims leading and trailing whitespace, then only the 24 canonical
    command strings in ``TRUTH_TABLE`` are admitted.  Every other
    shape — added suffixes, unknown roles, unanchored commands,
    internal whitespace or control characters — returns ``None``.
    Non-text input raises at the same boundary as the versioned regex.
    Nothing is ever executed here.
    """
    text = question.strip()
    if not isinstance(text, str):
        raise TypeError("command must be text")
    return TRUTH_TABLE.get(text)
