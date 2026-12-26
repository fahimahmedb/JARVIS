"""M06 independent L06 evidence index check. No launcher, signer or authorizer.

Rows are normalizations of independently inspected *primary* receipts, not an
alternative mission registry. A digest joins a subject within this index, not
evidence that a signed event happened. Output never attests an actual release.
"""
import json
import re
from hashlib import sha256
from pathlib import Path
import sys

HEX=re.compile(r"[0-9a-f]{64}\Z")
COMMON=("activation","source_manifest","request","task","question","audience","recipient","build")
RUN=("receipt","generation","attempt")
STAGES=("admission","execution","decision","delivery","withdrawal")
ALLOWED_SCORE={"SUPPORTED_ADVICE","CORRECT_ABSTENTION","REJECTED"}

def pin(value):
    return type(value) is str and bool(HEX.fullmatch(value))

def integer(value, expected):
    return type(value) is int and value==expected

def same(row,basis,keys):
    return all(key in row and key in basis and type(row[key]) is type(basis[key]) and row[key]==basis[key] for key in keys)

def trusted(row,*flags):
    return all(row.get(k) is True for k in flags)

def score_verdict(primary,assessment,basis):
    # The independent scorer binds the *original* output and the same result.
    required=COMMON+RUN+("output","facts","decision_kind")
    if (type(assessment) is not dict or type(primary) is not dict
            or not same(primary,basis,COMMON+RUN) or not same(assessment,primary,required)
            or not all(pin(assessment.get(k)) for k in ("score_protocol","capture","oracle_commitment"))
            or not pin(primary.get("output")) or not pin(primary.get("facts"))
            or not trusted(assessment,"reviewed_by_independent_evaluator",
                           "protocol_and_oracle_frozen","first_output_frozen_before_opening")
            or assessment.get("outcome") not in ALLOWED_SCORE):
        return "UNMEASURED_OR_DIFFERENT_SUBJECT"
    kind=primary["decision_kind"]
    outcome=assessment["outcome"]
    if ((outcome=="SUPPORTED_ADVICE" and kind!="ADVICE") or
            (outcome=="CORRECT_ABSTENTION" and kind!="ABSTENTION")):
        return "UNMEASURED_OR_DIFFERENT_SUBJECT"
    return outcome

def review(index):
    rows=index.get("stages",{}) if type(index) is dict else {}
    if type(rows) is not dict:
        rows={}
    basis=rows.get("execution")
    valid_basis=(type(basis) is dict and all(pin(basis.get(k)) for k in COMMON+("receipt",))
                 and integer(basis.get("generation"),1) and integer(basis.get("attempt"),1))
    scope=index.get("target") if type(index) is dict else None
    if scope not in ("DEV_LOCAL","PRIVATE_IPHONE"):
        scope="UNKNOWN"
    breaks=[]
    prev={}
    for stage in STAGES:
        row=rows.get(stage)
        if type(row) is not dict:
            breaks.append((stage,"MISSING_PRIMARY_WITNESS"))
            continue
        if not pin(row.get("evidence")):
            breaks.append((stage,"NO_PINNED_PRIMARY_WITNESS"))
        if not valid_basis or not same(row,basis,COMMON+(RUN if stage!="admission" else ())):
            breaks.append((stage,"NO_SHARED_ACTIVATION_SUBJECT_OR_VERSION"))
        if stage=="admission":
            ok=trusted(row,"source_scope_and_signature_checked","authority_current_at_admission")
        elif stage=="execution":
            ok=(trusted(row,"loaded_build_and_source_observed","producer_exit_precedes_worker",
                        "signed_reader_verified_same_persisted_receipt")
                and integer(row.get("leases"),1) and integer(row.get("attempts"),1)
                and integer(row.get("documents"),7) and integer(row.get("queries"),19))
        elif stage=="decision":
            ok=(trusted(row,"verified_current_question_and_facts")
                and pin(row.get("facts")) and pin(row.get("decision"))
                and row.get("decision_kind") in ("ADVICE","ABSTENTION"))
        elif stage=="delivery":
            ok=(trusted(row,"recipient_authenticated","same_receipt_rendered")
                and integer(row.get("logical_deliveries"),1)
                and same(row,prev,("decision","decision_kind")))
            if (scope=="PRIVATE_IPHONE" and
                    (row.get("channel")!="PHYSICAL_IPHONE_PRIVATE"
                     or not trusted(row,"physical_safari_observed","inside_authorized_window"))):
                breaks.append((stage,"NOT_A_PHYSICAL_IPHONE_PRIVATE_OBSERVATION"))
            if scope=="DEV_LOCAL" and row.get("channel")!="DEV_LOCAL":
                breaks.append((stage,"NOT_THE_PREREGISTERED_DEV_CHANNEL"))
        else:
            ok=(trusted(row,"revocation_or_expiry_observed",
                        "fresh_non_cached_access_withheld","no_duplicate_release")
                and same(row,prev,("decision","decision_kind")))
        if not ok:
            breaks.append((stage,"BOUNDARY_CRITERION_NOT_DEMONSTRATED"))
        prev=row
    judgement=score_verdict(rows.get("decision"),
        index.get("independent_score") if type(index) is dict else None,basis or {}) if valid_basis else "UNMEASURED_OR_DIFFERENT_SUBJECT"
    return {"scope":scope,"path":"WITNESSES_JOIN_FOR_REVIEW" if not breaks and scope!="UNKNOWN" else "NOT_DEMONSTRATED",
            "judgement":judgement,"first_gap":breaks[0] if breaks else None,
            "gaps":[list(issue) for issue in breaks],"not_an_attestation":True,
            "authority_granted":False,"r09":"PARK"}

def unique(items):
    o={}
    for k,v in items:
        if k in o:
            raise ValueError(f"duplicate key: {k}")
        o[k]=v
    return o

def reject_constant(_):
    raise ValueError("nonfinite JSON value")

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: python3 -IBS review_l06_pilot_evidence.py REDACTED_REVIEW_INDEX.json")
    raw=Path(sys.argv[1]).read_bytes()
    if not 0<len(raw)<=65536:
        raise SystemExit("review index outside the bound")
    print(json.dumps(review(json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                                      parse_constant=reject_constant)),sort_keys=True))
