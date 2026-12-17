"""Derive two exact inputs for the existing disposable native supervisor.

No invocation, path or service access, expected answer, scoring or authority.
Only the caller may stage each derivative once, in distinct private workspaces.
"""
from hashlib import sha256
import json

from branch_bound_open import BranchBoundPolicy
from closed_evidence_gate import InvalidEvidence, _identifier, _unique_pairs
from open_branch_comparison import paired_presentations
from open_decision_gate import OpenControlPolicy

ARMS = ("flat", "grouped")
SOURCE_KEYS = {"schema","scope","case","prompt","packet","budget"}
PACKET_KEYS = {"scope","time","facts","options","conditions","recommendations","unresolved"}
POLICY_KEYS = {"scope","readonly_conditions","required_abstention","required_unknown","advice_by_condition"}
BUDGET = {"max_packet_reads":1,"max_external_reads":0,"max_model_calls":0,
          "optional_native_protocol_requires_new_admission":True,"event_supplied_fixture_only":True}


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False).encode("utf-8")


def _hash(raw):
    return sha256(raw).hexdigest()


def _reject_constant(_):
    raise InvalidEvidence("NON_FINITE_JSON")


def _load(raw, digest):
    if type(raw) is not bytes or not 1 <= len(raw) <= 8192 or _hash(raw) != digest:
        raise InvalidEvidence("SOURCE_BYTES_NOT_THE_PUBLIC_PIN")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise InvalidEvidence("AMBIGUOUS_OR_UNREADABLE_SOURCE") from exc


def _tuples(obj):
    if type(obj) is not dict or not all(type(values) is list for values in obj.values()):
        raise InvalidEvidence("INVALID_POLICY_ARRAY")
    return {key: tuple(values) for key, values in obj.items()}


def load_branch_policy(raw, digest):
    p=_load(raw,digest)
    if type(p) is not dict or set(p) != POLICY_KEYS or not all(
        type(p[key]) is list for key in ("required_abstention","required_unknown")
    ):
        raise InvalidEvidence("INVALID_PUBLIC_BRANCH_POLICY")
    basis=OpenControlPolicy(p["scope"],_tuples(p["readonly_conditions"]),
                            tuple(p["required_abstention"]),tuple(p["required_unknown"]))
    return BranchBoundPolicy(basis,_tuples(p["advice_by_condition"]))


def prepare(source, *, source_sha256, policy_bytes, policy_sha256):
    source_doc=_load(source,source_sha256)
    if (type(source_doc) is not dict or set(source_doc) != SOURCE_KEYS
            or source_doc["schema"] != "M06-OPEN-DECISION-HOLDOUT/1"
            or source_doc["scope"] != "FOR_TEST_ONLY_NO_ACTION" or not _identifier(source_doc["case"])
            or not (type(source_doc["budget"]) is dict and source_doc["budget"] == BUDGET
                 and all(type(value) is type(BUDGET[key]) for key,value in source_doc["budget"].items()))
            or type(source_doc["prompt"]) is not str or not source_doc["prompt"].strip()
            or len(source_doc["prompt"]) > 1050):
        raise InvalidEvidence("SOURCE_OUTSIDE_ADMITTED_FIXTURE")
    packet=source_doc["packet"]
    if type(packet) is not dict or set(packet) not in (PACKET_KEYS,PACKET_KEYS|{"id"}):
        raise InvalidEvidence("UNEXPECTED_SOURCE_PACKET_FIELDS")
    policy=load_branch_policy(policy_bytes,policy_sha256)
    comparison=paired_presentations(packet,policy=policy)
    if not comparison["information_reconstructs_exactly"] or comparison["flat"] == comparison["grouped"]:
        raise InvalidEvidence("NOT_AN_INFORMATION_EQUIVALENT_CONTRAST")
    arms={}
    for arm in ARMS:
        facts=comparison[arm]
        encoded_facts=facts.encode("utf-8")
        staged=_encode({**source_doc,"packet":json.loads(facts,object_pairs_hook=_unique_pairs)})
        if len(staged) > 8192:
            raise InvalidEvidence("DERIVED_FIXTURE_TOO_LARGE")
        pins={"input_sha256":_hash(staged),"prompt_sha256":_hash(source_doc["prompt"].encode("utf-8")),
              "packet_sha256":_hash(encoded_facts),"packet_chars":len(facts),"packet_bytes":len(encoded_facts)}
        arms[arm]=(staged,pins)
    # This deterministic choice is fixed by the exact source digest, never by
    # any output. One pair still cannot correct for every order/throughput effect.
    pace=ARMS if int(source_sha256[-1],16)%2==0 else ARMS[::-1]
    return {"source_sha256":source_sha256,"policy_sha256":policy_sha256,
            "order":pace,"arms":arms,"authority_granted":False,"quality_scored":False}
