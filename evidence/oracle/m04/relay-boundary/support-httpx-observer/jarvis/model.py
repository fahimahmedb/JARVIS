import json
from .core import Refusal

def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise Refusal("DUPLICATE_JSON_KEY")
        result[k]=v
    return result

def strict_json(value):
    try:
        return json.loads(value,object_pairs_hook=unique_pairs,parse_constant=lambda x: (_ for _ in ()).throw(Refusal("NONFINITE_JSON")))
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise Refusal("INVALID_JSON") from exc
