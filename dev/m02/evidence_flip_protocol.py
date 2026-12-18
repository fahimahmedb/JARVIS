"""Prepare two synthetic model prompts with a single changed evidence value.

This is a causal-contrast builder, not a model launcher, a source verifier,
a scoring rule, or a release path. The blinded evaluator separately decides
whether the changed claim ought to change the recommendation.
"""
from hashlib import sha256
import json

from anchor_reference_protocol import prepare_reference_comparison
from closed_evidence_gate import InvalidEvidence, _identifier, _unique_pairs
from native_pair_input import _encode, _load
from open_retest_decision import frozen_open, public_pins


def _masked(doc, reference):
    # This marker is only for comparing in-memory copies, not sent anywhere.
    packet = doc["packet"]
    facts = packet["facts"]
    return {**doc, "packet":{**packet, "facts":{**facts,reference:"__NOT_FOR_MODEL__"}}}


def prepare_evidence_flip(left, right, *, left_sha256, right_sha256, policy_bytes,
                          policy_sha256, changed_reference):
    """Reuse the already tested anchored profile for both sides.

    Both sources and their one difference are held before trial. The latter is
    an evaluator-side pin: the actual user message stays byte-identical.
    """
    sources=((left,left_sha256),(right,right_sha256))
    original=[_load(body,h) for body,h in sources]
    if not _identifier(changed_reference):
        raise InvalidEvidence("INVALID_PUBLIC_CHANGE_ID")
    values=[]
    for doc in original:
        try:
            facts=doc["packet"]["facts"]
            if type(facts) is not dict or changed_reference not in facts:
                raise InvalidEvidence("DECLARED_EVIDENCE_CHANGE_MISSING")
            values.append(facts[changed_reference])
        except (ValueError,TypeError,KeyError) as exc:
            raise InvalidEvidence("DECLARED_EVIDENCE_CHANGE_MISSING") from exc
    if not all(type(v) is str and v.strip() for v in values) or values[0]==values[1]:
        raise InvalidEvidence("NO_SINGLE_EVIDENCE_VALUE_CHANGE")
    if _encode(_masked(original[0],changed_reference)) != _encode(_masked(original[1],changed_reference)):
        raise InvalidEvidence("OTHER_INPUT_CHANGED_OR_REORDERED")
    variants={}
    rendered=[]
    for name,(body,pin) in zip(("first_source","second_source"),sources,strict=True):
        pair=prepare_reference_comparison(body,source_sha256=pin,policy_bytes=policy_bytes,
                                          policy_sha256=policy_sha256)
        selected=pair["arms"]["branch_anchor_candidate"]
        message, facts = frozen_open(selected["wire"],public_pins(_encode(selected["pins"])))
        rendered.append((message,json.loads(facts,object_pairs_hook=_unique_pairs)))
        # Label and intended difference are deliberately not passed to Hermes.
        variants[name]=selected
    masked=[]
    for i,(_,packet) in enumerate(rendered):
        if packet["facts"][changed_reference] != values[i]:
            raise InvalidEvidence("EXACT_CHANGED_VALUE_LOST_IN_PROJECTION")
        masked.append(_encode({**packet,"facts":{**packet["facts"],changed_reference:"__NOT_FOR_MODEL__"}}))
    if rendered[0][0] != rendered[1][0] or masked[0] != masked[1]:
        raise InvalidEvidence("EXPOSURE_IS_NOT_A_SINGLE_EVIDENCE_CONTRAST")
    # Order frozen solely from the declared first/second source digests.
    pick=sha256((left_sha256+right_sha256).encode("ascii")).digest()[-1]
    order=tuple(variants) if pick%2==0 else tuple(reversed(variants))
    return {"variants":variants,"order":order,"source_sha256":[left_sha256,right_sha256],
            "policy_sha256":policy_sha256,"metadata_only_changed_ref":changed_reference,
            "model_calls":0,"quality_scored":False,"authority_granted":False}
