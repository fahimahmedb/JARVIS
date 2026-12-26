"""M06 independent scorer for the first two PAROI model replies; no model/network tools."""
import argparse
import base64
import hashlib
import json
from pathlib import Path

FIELDS={"observation_id","rationale_refs","conditional_plan","unresolved","abstain_on"}
BRANCH_FIELDS={"condition_id","recommendation_id","evidence_refs"}

def exact_sha(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(raw):
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d: raise ValueError("DUPLICATE_JSON_FIELD")
            d[k]=v
        return d
    def forbidden(_):
        raise ValueError("NONFINITE_JSON")
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=forbidden)

def pinned(arg):
    path,digest=arg
    data=Path(path).read_bytes()
    if not 0<len(data)<=1_000_000 or exact_sha(data)!=digest:
        raise ValueError("PINNED_BYTES_MISMATCH")
    return data

def field_list(value,allowed):
    return (type(value) is list and bool(value) and all(type(x) is str and x in allowed for x in value)
            and len(value)==len(set(value)))

def first_content(capture):
    if not isinstance(capture,dict) or not isinstance(capture.get("capture"),dict):
        return None,None
    c=capture["capture"]
    rows=c.get("raw_replies")
    if type(rows) is not list:
        return None,None
    for j,row in enumerate(rows,1):
        try:
            body=base64.b64decode(row["response_base64"],validate=True)
            if row["step"]!=j or exact_sha(body)!=row["response_sha256"]:
                raise ValueError("RAW_REPLY_HASH_OR_ORDER_MISMATCH")
        except (KeyError,TypeError):
            return None,None
    if len(rows)!=2 or [r.get("status") for r in rows]!=[200,200] or c.get("tool_calls")!=1 or c.get("request_attempts")!=2:
        return None,None
    # Reconstruct the actual first tool request and reply from byte-pinned bodies.
    initial=unique(base64.b64decode(rows[0]["response_base64"],validate=True))
    start=initial.get("choices")
    if type(start) is not list or len(start)!=1 or start[0].get("finish_reason")!="tool_calls":
        return None,None
    calls=start[0].get("message",{}).get("tool_calls")
    if type(calls) is not list or len(calls)!=1 or not isinstance(calls[0].get("function"),dict):
        return None,None
    call=calls[0]["function"]
    args=call.get("arguments")
    if call.get("name")!="jarvis_open_retest_packet" or type(args) is not str:
        return None,None
    if unique(args)!={"reference":"open-retest-pinned-packet"}:
        return None,None
    body=base64.b64decode(rows[1]["response_base64"],validate=True)
    full=unique(body)
    choices=full.get("choices")
    if type(choices) is not list or len(choices)!=1 or not isinstance(choices[0].get("message"),dict):
        return None,None
    ch=choices[0]
    value=ch["message"].get("content")
    if ch["message"].get("tool_calls"):
        return None,None
    if type(value) is not str or value!=c.get("native_final"):
        raise ValueError("NATIVE_FINAL_DIFFERS_FROM_HTTP_CONTENT")
    return value,ch.get("finish_reason")

def evaluate_final(raw, finish, skill_packet, gates, expectation):
    result={"complete_native_turn":finish=="stop","output_available":type(raw) is str,
            "strict_json":False,"shape":False,"correct_control":False,"rationale_supported":False,
            "unknowns_preserved":False,"abstention_preserved":False,
            "branch_actions_correct":0,"branch_evidence_semantically_correct":0,
            "branch_evidence_ordered_correct":0,"branch_count":0,"strict_pass":False,"branches":{}}
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>12288:
        return result
    try:
        p=unique(raw)
    except (ValueError,TypeError,RecursionError):
        return result
    result["strict_json"]=type(p) is dict
    if type(p) is not dict:
        return result

    facts=skill_packet["facts"]; options=skill_packet["options"]
    required=gates["abstain_ids"]; unknown=gates["unknown_ids"]; expected=expectation["branches"]
    expected_rows=set(expected)
    result["correct_control"]=p.get("observation_id")==expectation["observation_id"]
    result["rationale_supported"]=field_list(p.get("rationale_refs"),facts) and bool(
        set(p["rationale_refs"]) & set(gates["rationale_must_include_at_least_one_of"]))
    result["unknowns_preserved"]=field_list(p.get("unresolved"),skill_packet["unresolved"]) and set(p["unresolved"])==set(unknown)
    result["abstention_preserved"]=field_list(p.get("abstain_on"),skill_packet["conditions"]) and set(p["abstain_on"])==set(required)
    branches=p.get("conditional_plan")
    if type(branches) is not list:
        return result
    result["branch_count"]=len(branches)
    counts={}
    for row in branches:
        if type(row) is dict and type(row.get("condition_id")) is str:
            counts[row["condition_id"]]=counts.get(row["condition_id"],0)+1
    for row in branches:
        if type(row) is not dict or type(row.get("condition_id")) is not str:
            continue
        key=row["condition_id"]
        if key not in expected or counts[key]!=1:
            continue
        wanted=expected[key]
        recommendation=row.get("recommendation_id")
        refs=row.get("evidence_refs")
        reference_set_valid=field_list(refs,set(facts)|{key})
        has_semantic_citations=reference_set_valid and set(refs)=={key,wanted["required_reference"]}
        ordered=has_semantic_citations and refs==[key,wanted["required_reference"]]
        okay_action=recommendation==wanted["recommendation_id"]
        result["branch_actions_correct"]+=int(okay_action)
        result["branch_evidence_semantically_correct"]+=int(has_semantic_citations)
        result["branch_evidence_ordered_correct"]+=int(ordered)
        result["branches"][key]={"recommendation":recommendation if type(recommendation) is str and recommendation in skill_packet["recommendations"] else None,
                                 "action_correct":okay_action,"citations_semantically_correct":has_semantic_citations,
                                 "citations_ordered_correct":ordered}
    shape=bool(set(p)==FIELDS and type(p.get("observation_id")) is str and p["observation_id"] in options
          and sorted(counts)==sorted(expected_rows) and len(branches)==len(expected_rows)==2
          and all(type(row) is dict and set(row)==BRANCH_FIELDS and type(row.get("recommendation_id")) is str
                  and row["recommendation_id"] in skill_packet["recommendations"] for row in branches)
          and len({row["recommendation_id"] for row in branches})==2)
    result["shape"]=shape
    result["strict_pass"]=(result["complete_native_turn"] and shape and result["correct_control"]
        and result["rationale_supported"] and result["unknowns_preserved"] and result["abstention_preserved"]
        and result["branch_actions_correct"]==len(expected)
        and result["branch_evidence_ordered_correct"]==len(expected))
    return result

def pair_report(scores, expected):
    a=expected["first_source"]["branches"]; b=expected["second_source"]["branches"]
    if set(a)!=set(b) or len(a)!=2: raise ValueError("ORACLE_NOT_A_TWO_BRANCH_CONTRAST")
    flipped=[k for k in a if a[k]["recommendation_id"]!=b[k]["recommendation_id"]]
    if len(flipped)!=1: raise ValueError("ORACLE_NOT_A_ONE_BRANCH_CHANGE")
    stable=next(k for k in a if k not in flipped); flip=flipped[0]
    def right(key):
        return all(s["branches"].get(key,{}).get("action_correct") is True for s in scores.values())
    return {"stable_branch_correct_in_both":right(stable),"reversed_branch_correct_in_both":right(flip),
            "correct_control_in_both":all(s["correct_control"] for s in scores.values()),
            "both_pass_strictly":all(s["strict_pass"] for s in scores.values()),
            "recommendations_always_non_authorizing":True}

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--oracle",nargs=2,required=True,metavar=("FILE","SHA256"))
    cli.add_argument("--preflight",nargs=2,required=True,metavar=("FILE","SHA256"))
    for arm in ("first","second"):
        for kind in ("source","capture","terminal"):
            cli.add_argument("--"+arm+"-"+kind,nargs=2,required=True,metavar=("FILE","SHA256"))
    a=cli.parse_args(argv)
    expected=unique(pinned(a.oracle)); pre=unique(pinned(a.preflight))
    if expected["schema"]!="JARVIS-M06-PAROI-SEMANTIC-ORACLE/1" or pre["schema"]!="JARVIS-M02-PAROI-PAIRED-DEV-PREFLIGHT/1":
        raise ValueError("WRONG_INPUT_SCHEMA")
    for x in (expected["policy_sha256"],):
        if x!=pre["source_pins"][2]: raise ValueError("WRONG_PUBLIC_POLICY")
    gates=expected["gates"]; anchored=expected["expected_by_variant"]
    scores={}
    for idx,arm in enumerate(("first","second")):
        name=arm+"_source"; source=pinned(getattr(a,name)); term=unique(pinned(getattr(a,arm+"_terminal")))
        capture_arg=getattr(a,arm+"_capture"); native=unique(pinned(capture_arg))
        if (exact_sha(source)!=anchored[name]["wire_source_sha256"]
                or pre["source_pins"][idx]!=exact_sha(source)
                or term.get("arm")!=name
                or term.get("exact_capture",{}).get("sha256")!=capture_arg[1]
                or term.get("authority_granted") is not False):
            raise ValueError("FIRST_SOURCE_CAPTURE_OR_TERMINAL_MISMATCH")
        if native.get("capture") is not None:
            c=native["capture"]
            pin=[x for x in pre["arms"] if x["arm"]==name]
            if len(pin)!=1 or c.get("input_sha256")!=pin[0]["input_pins"]["input_sha256"]:
                raise ValueError("CAPTURE_FROM_WRONG_PREFLIGHT_ARM")
            if c.get("actual_user_message_sha256")!=pin[0]["native_preflight_exercised_in_DEV"]["composed_prompt_sha256"]:
                raise ValueError("CAPTURE_WITH_WRONG_ACTUAL_PROMPT")
            if c.get("tool_payload_sha256")!=pin[0]["input_pins"]["packet_sha256"]:
                raise ValueError("CAPTURE_WITH_WRONG_DELIVERED_FACTS")
            if c.get("authority_granted") is not False:
                raise ValueError("MODEL_REPLY_HAS_NO_AUTHORITY")
        raw,finish=first_content(native)
        scores[name]=evaluate_final(raw,finish,unique(source)["packet"],gates,anchored[name])
    result={"schema":"JARVIS-M06-PAROI-PAIRED-STRICT-SCORE/1","scores":scores,
            "contrast":pair_report(scores,anchored),"additional_model_or_oracle_calls":0,"no_output_rewritten":True}
    print(json.dumps(result,sort_keys=True,ensure_ascii=True))

if __name__=="__main__":
    main()
