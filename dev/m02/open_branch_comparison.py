"""Compare two presentations with exactly the same hypothetical information.

No model, launcher, loop, expected-answer access or new authorization. The
flattened control receives the option-to-condition binding explicitly as an
index; it does not sacrifice facts to make grouping look better.
"""
import json

from branch_bound_open import MAX_MODEL_PACKET_CHARS, MAX_MODEL_PACKET_BYTES, make_open_model_packet
from closed_evidence_gate import InvalidEvidence
from open_decision_gate import _unique_pairs


def _compact(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",",":"), allow_nan=False)


def paired_presentations(packet, *, policy):
    grouped_raw=make_open_model_packet(packet, policy=policy)
    grouped=json.loads(grouped_raw, object_pairs_hook=_unique_pairs)
    flat_options, bindings, branch_conditions=[], {}, {}
    for option in grouped["options"]:
        flat_options.append({k:v for k,v in option.items() if k!="conditions"})
        bindings[option["id"]]=list(option["conditions"])
        branch_conditions.update(option["conditions"])
    shared={k:v for k,v in grouped.items() if k!="options"}
    flattened={**shared,"options":flat_options,"branch_conditions":branch_conditions,
               "conditions_by_option":bindings}
    reconstructed={**shared,"options":[
        {**option,"conditions":{condition:branch_conditions[condition] for condition in bindings[option["id"]]}}
        for option in flat_options
    ]}
    if reconstructed != grouped:
        raise InvalidEvidence("TWO_PRESENTATIONS_DO_NOT_HAVE_EQUIVALENT_INFORMATION")
    flat_raw=_compact(flattened)
    if len(flat_raw)>MAX_MODEL_PACKET_CHARS or len(flat_raw.encode("utf-8"))>MAX_MODEL_PACKET_BYTES:
        raise InvalidEvidence("COMPARATOR_TOO_LONG_NEVER_TRUNCATE_OR_REMOVE_FACTS")
    return {"flat":flat_raw,"grouped":grouped_raw,"information_reconstructs_exactly":True,
            "authority_granted":False,"quality_scored":False}
