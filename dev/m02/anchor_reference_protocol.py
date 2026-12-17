"""Test exactly one checked-fact choice per branch; output never has authority.

The candidates for each branch remain in the common packet. The model must
choose its own support; this comparison does not inject a selected fact,
verified recommendation, hidden score, or new tool. No inference is run here.
"""
import json

from branch_bound_open import review_bound_open_plan
from closed_evidence_gate import InvalidEvidence, _unique_pairs
from native_pair_input import _encode, _hash, prepare as prepare_same_facts

ARMS = ("grouped_baseline", "branch_anchor_candidate")
ANCHOR_RULE = (
    "Pour chaque branche, écris evidence_refs avec exactement [condition_id, fait]. "
    "Choisis un fait qui étaye ce conseil pour la bonne version et le bon périmètre, "
    "pas seulement le choix du contrôle. Si cet appui manque, abstiens-toi sans rien inventer."
)


def prepare_reference_comparison(source, *, source_sha256, policy_bytes, policy_sha256):
    """Same grouped facts, same existing native entry; one instruction delta."""
    from open_retest_decision import frozen_open, public_pins

    prior = prepare_same_facts(source, source_sha256=source_sha256,
                               policy_bytes=policy_bytes, policy_sha256=policy_sha256)
    standard, standard_pins = prior["arms"]["grouped"]
    grouped_doc = json.loads(standard, object_pairs_hook=_unique_pairs)
    candidate_prompt = grouped_doc["prompt"] + "\n\n" + ANCHOR_RULE
    candidate = _encode({**grouped_doc, "prompt":candidate_prompt})
    if len(candidate) > 8192:
        raise InvalidEvidence("ANCHORED_PACKET_ENVELOPE_TOO_LARGE")
    candidate_pins = {**standard_pins, "input_sha256":_hash(candidate),
                      "prompt_sha256":_hash(candidate_prompt.encode("utf-8"))}

    arms = {}
    local = [(standard,standard_pins),(candidate,candidate_pins)]
    rendered = []
    for arm, (wire, explicit_pins) in zip(ARMS,local,strict=True):
        message, facts = frozen_open(wire, public_pins(_encode(explicit_pins)))
        rendered.append((message,facts))
        arms[arm] = {"wire":wire, "pins":explicit_pins,
                     "model_message_sha256":_hash(message.encode("utf-8"))}
    if rendered[0][1] != rendered[1][1] or rendered[1][0] != rendered[0][0]+"\n\n"+ANCHOR_RULE:
        raise InvalidEvidence("FACTS_OR_SHARED_PROMPT_CHANGED_ACROSS_ARMS")
    order = ARMS if int(source_sha256[-1],16)%2 == 0 else ARMS[::-1]
    return {"scope":"synthetic comparison preparation only","order":order,"arms":arms,
            "source_sha256":source_sha256,"policy_sha256":policy_sha256,
            "exact_fact_bytes_shared":True,"model_calls":0,"quality_scored":False,"authority_granted":False}


def review_reference_shape(raw, *, packet, policy):
    """Require the wire to cite its own condition and exactly one fact.

    This cannot decide whether a well-formed fact supports the conclusion,
    represents the right version or is authenticated. M06 scores a distinct
    blinded holdout; a controller still checks its own receipt and permissions.
    """
    base = review_bound_open_plan(raw,packet=packet,policy=policy)
    if base["plan"] is None:
        return base
    for branch in base["plan"]["conditional_plan"]:
        refs = branch["evidence_refs"]
        if len(refs) != 2 or refs[0] != branch["condition_id"] or refs[1] not in packet["facts"]:
            return {"status":"OPEN_PLAN_BLOCKED","plan":None,
                    "errors":["BRANCH_REQUIRES_OWN_CONDITION_AND_EXACTLY_ONE_FACT"],
                    "quality_scored":False,"authority_granted":False}
    return base
