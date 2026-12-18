"""Cheap lexical reference for the narrow evidence-selection experiment.

Compare only the same admitted fictional excerpts, use no action, external
source or expected label. Token overlap can suggest a reference; it does not
understand negation, prove relevance, or grant permission.
"""
import json
import re
import unicodedata

from evidence_choice_profile import CHOICE_UNKNOWN, prepare

_STOP=frozenset(("a","au","aux","avec","ce","ces","cet","cette","dans","de","des","du","elle","en","et",
                "est","il","je","la","le","les","ou","par","pour","que","quel","quelle","quels","quelles",
                "qui","sur","un","une","d","l","the","of","for","in","and","is","what","which","a","an"))
_TOKEN=re.compile(r"[^\W_]+",re.UNICODE)


def _tokens(x):
    return {t for t in _TOKEN.findall(unicodedata.normalize("NFKC",x).casefold())
            if len(t)>=3 and t not in _STOP and not t.isdecimal()}


def lexical_reference(raw, *, expected_sha256):
    profile=prepare(raw,expected_sha256=expected_sha256)
    packet=json.loads(profile["content"])
    question=_tokens(packet["question"])
    scores={row["id"]:len(question & _tokens(row["excerpt"])) for row in packet["candidates"]
            if row["id"] in profile["eligible_for_review"]}
    highest=max(scores.values(),default=0)
    top=[k for k,v in scores.items() if v==highest]
    pick=top[0] if highest>=2 and len(top)==1 else CHOICE_UNKNOWN
    return {"reference":pick,"eligible_scores":scores,"requires_unique_overlap_of_at_least":2,
            "metadata_reference":profile["metadata_reference"],"no_model":True,
            "quality_scored":False,"authority_granted":False}
