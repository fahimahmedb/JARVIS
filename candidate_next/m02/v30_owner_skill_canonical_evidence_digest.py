import hashlib
import json
import math


class CanonicalJSONError(ValueError):
    pass


def _validate(value, active):
    t = type(value)
    if t is dict:
        marker = id(value)
        if marker in active:
            raise CanonicalJSONError("structure cyclique")
        active.add(marker)
        try:
            for key, item in value.items():
                if type(key) is not str:
                    raise CanonicalJSONError("clé non string")
                _validate(item, active)
        finally:
            active.remove(marker)
        return
    if t is list:
        marker = id(value)
        if marker in active:
            raise CanonicalJSONError("structure cyclique")
        active.add(marker)
        try:
            for item in value:
                _validate(item, active)
        finally:
            active.remove(marker)
        return
    if t is float:
        if not math.isfinite(value):
            raise CanonicalJSONError("flottant non fini")
        return
    if t is str or t is int or t is bool or value is None:
        return
    raise CanonicalJSONError("objet non JSON")


def canonical_skill_digest(value):
    _validate(value, set())
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
