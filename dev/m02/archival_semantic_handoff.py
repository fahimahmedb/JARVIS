"""DEV handoff of the existing private, source-pinned archived-test facts.

No resolver, file, new scope, signature, second read or delivery. One permitted
signed question supplies all its pinned archival references for one declared
condition; a caller cannot discard an opposing counted reference or distribute
one question's results across invented sibling conditions.
"""
import re

from dev.m04.private_test_source_pins import ArchiveTestSource
from semantic_branch_consumer import Fact, _fresh, _hex, _scope
from closed_evidence_gate import _identifier

_BLOB=re.compile(r"[0-9a-f]{40}\Z")
_COORD=re.compile(r"E0[1-4]\Z")
ARCHIVED_PROPERTY="archived_test_outcome"


def _coord(x):
    return (type(x) is tuple and len(x)==2 and type(x[0]) is str and _COORD.fullmatch(x[0]) is not None
            and type(x[1]) is int and 1 <= x[1] <= 99999)


def bind_one_archival_condition(pins, *, scope, condition, aliases, current):
    """Adapt already authenticated typed M04 objects, never JSON browser output.

    Adapter None = not a bound input; empty tuple = valid but no archive proof
    with source pin available. Alias/condition and expected receipt remain
    supplied by the controller independently of the model and of the pins.
    """
    if (not _scope(scope) or not _identifier(condition) or not _fresh(current,scope)
            or type(pins) is not tuple or len(pins)>24 or type(aliases) is not dict or len(aliases)>24):
        return None
    if not all(_coord(k) and _identifier(v) for k,v in aliases.items()) or len(set(aliases.values()))!=len(aliases):
        return None
    if not pins:
        return () if _fresh(current,scope) else None
    for p in pins:
        if (type(p) is not ArchiveTestSource or not _coord(p.ref) or type(p.kind) is not str
                or p.kind!="ARCHIVED_TEST" or type(p.outcome) is not str or p.outcome not in {"PASS","FAIL"}
                or p.receipt_sha256!=scope.receipt_sha256 or p.request_sha256!=scope.request_sha256
                or p.commit!=scope.source_version or not _hex(p.source_sha256)
                or type(p.source_blob_oid) is not str or _BLOB.fullmatch(p.source_blob_oid) is None):
            return None
    # The controller must account for every pin in the single scoped question.
    # Dropping one side of a conflict would be an undeclared observation change.
    if len({p.ref for p in pins})!=len(pins) or {p.ref for p in pins}!=set(aliases):
        return None
    facts=tuple(Fact(aliases[p.ref],scope,condition,ARCHIVED_PROPERTY,p.outcome,
                     "OBSERVED",p.source_sha256) for p in pins)
    return facts if _fresh(current,scope) else None
