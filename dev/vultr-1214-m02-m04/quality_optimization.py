"""Prospective quality/efficiency helpers. Pure, no transport, execution or state."""
from __future__ import annotations
from dataclasses import dataclass
import copy
import hashlib
import math
import re
from quality_contracts import (QualityRefusal, REV, _need, canonical_json, strict_json,
                               schema_digest, compile_schema_prompt)

OPT_REV="JARVIS-QUALITY-OPTIMIZATION/1"

def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def sha_obj(data):return sha_bytes(canonical_json(data).encode("utf-8"))
def _hexd(v,n):return type(v) is str and bool(re.fullmatch(r"[a-f0-9]{%d}"%n,v))
def _name(v):return type(v) is str and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}",v))
def _path(v):
    return type(v) is str and 0<len(v.encode("utf-8"))<=512 and not v.startswith(("/","\\")) and all(x not in ("",".","..") for x in v.split("/")) and "\\" not in v and all(ord(x)>=32 for x in v)
def _positive(v):return type(v) is int and v>0
def _natural(v):return type(v) is int and v>=0
def _finite(v):return type(v) in (int,float) and (type(v) is int or math.isfinite(v)) and 0<=v<=10**15

def compact_controller_cell(raw: str, *, provenance: str):
    """Only trusted known-JSON serialization. Never compact a user's text, provider history or raw source."""
    _need(provenance=="TRUSTED_CONTROLLER_JSON","CELL_NOT_CONTROLLER_JSON")
    old=raw.encode("utf-8")
    new=canonical_json(strict_json(raw));data=new.encode("utf-8")
    return {"text":new,"raw_sha256":sha_bytes(old),"canonical_sha256":sha_bytes(data),"raw_bytes":len(old),"canonical_bytes":len(data),
            "delta_bytes":len(old)-len(data),"scope":"LOSSLESS_SERIALIZATION_ONLY","model_tokens_saved":None,
            "execution_authorized":False}

def compact_evidence_records(records: list[dict],*,project: str,commit: str):
    """Exact same authenticated slice only. No paraphrase, no cross-file/rev dedup.
    Output is an internal representation and an alias map, NOT a new canonical memory.
    Expand to original records byte-for-byte before verification; model-facing savings are a hypothesis.
    """
    required={"id","project","commit","path","start_line","end_line","blob_sha","text","text_sha256","authentication"}
    _need(type(records) is list and 0<len(records)<=100 and _name(project) and _hexd(commit,40),"EVIDENCE_SCOPE")
    reps={};aliases={};sequence=[];identity_to_rep={};by_coord={};seen=set()
    for r in records:
        _need(type(r) is dict and set(r)==required,"EVIDENCE_FIELDS")
        id=r["id"]
        _need(_name(id) and id not in seen and r["project"]==project and r["commit"]==commit,"EVIDENCE_SCOPE")
        seen.add(id);sequence.append(id)
        _need(_path(r["path"]) and _positive(r["start_line"]) and _positive(r["end_line"]) and r["start_line"]<=r["end_line"]<=50000,"EVIDENCE_COORDINATES")
        _need(_hexd(r["blob_sha"],40) and type(r["text"]) is str and _hexd(r["text_sha256"],64)
              and sha_bytes(r["text"].encode("utf-8"))==r["text_sha256"] and r["authentication"]=="CALLER_VERIFIED","EVIDENCE_INTEGRITY")
        coord=(r["project"],r["commit"],r["path"],r["start_line"],r["end_line"])
        identity=(*coord,r["blob_sha"],r["text_sha256"])
        _need(coord not in by_coord or by_coord[coord]==identity,"CONTRADICTORY_EVIDENCE_COORDINATE")
        by_coord[coord]=identity
        if identity not in identity_to_rep:
            identity_to_rep[identity]=id;reps[id]=copy.deepcopy(r)
        aliases[id]=identity_to_rep[identity]
    old=canonical_json(records)
    packet={"revision":OPT_REV,"scope":"LOSSLESS_AUTHENTICATED_DUPLICATES_ONLY","project":project,"commit":commit,
            "representatives":reps,"aliases":aliases,"sequence":sequence,"input_sha256":sha_bytes(old.encode("utf-8"))}
    restored=expand_evidence_records(packet)
    _need(restored==records,"ROUNDTRIP_INTEGRITY")
    new=canonical_json(packet)
    return {**packet,"before_bytes":len(old.encode("utf-8")),"after_bytes":len(new.encode("utf-8")),"delta_bytes":len(old.encode("utf-8"))-len(new.encode("utf-8")),
            "original_records":len(records),"representative_records":len(reps),"model_tokens_saved":None,"execution_authorized":False}

def expand_evidence_records(packet):
    _need(type(packet) is dict and packet.get("revision")==OPT_REV and packet.get("scope")=="LOSSLESS_AUTHENTICATED_DUPLICATES_ONLY","EVIDENCE_PACKET")
    reps,aliases,seq=packet.get("representatives"),packet.get("aliases"),packet.get("sequence")
    _need(type(reps) is dict and type(aliases) is dict and type(seq) is list and len(seq)==len(set(seq)) and set(seq)==aliases.keys(),"EVIDENCE_ALIAS")
    _need(set(aliases.values())==reps.keys(),"EVIDENCE_ALIAS")
    result=[]
    for id in seq:
        rep=aliases[id]
        _need(type(rep) is str and rep in reps and aliases.get(rep)==rep and reps[rep].get("id")==rep,"EVIDENCE_INVALID_REP")
        x=copy.deepcopy(reps[rep]);x["id"]=id;result.append(x)
    _need(sha_obj(result)==packet.get("input_sha256"),"ROUNDTRIP_HASH")
    return result

def visible_tool_catalogue(tools: list[dict],*,allowed_names:list[str]):
    """Filter only an explicit caller-authorized allowlist. Preserve descriptors and order.
    No name is granted by a request/LLM, no method execution, duplicate tool names rejected.
    """
    _need(type(tools) is list and len(tools)<=128 and type(allowed_names) is list and all(_name(n) for n in allowed_names)
          and len(allowed_names)==len(set(allowed_names)),"TOOL_CATALOGUE")
    seen=set(); selected=[]
    for t in tools:
        _need(type(t) is dict and set(t)=={"name","description","input_schema"} and _name(t["name"])
              and type(t["description"]) is str and t["name"] not in seen,"TOOL_DESCRIPTOR")
        seen.add(t["name"])
        # Anthropic MCP tools in P0 are declared closed schemas; reject unknown schema keywords.
        schema_digest(t["input_schema"])
        if t["name"] in allowed_names:selected.append(copy.deepcopy(t))
    _need(set(allowed_names)<=seen,"TOOL_UNKNOWN")
    before=canonical_json(tools);after=canonical_json(selected)
    return {"tools":selected,"catalogue_sha256":sha_bytes(before.encode("utf-8")),"selected_sha256":sha_bytes(after.encode("utf-8")),
            "before_bytes":len(before.encode("utf-8")),"after_bytes":len(after.encode("utf-8")),
            "semantic_caveat":"UNCHANGED_WITHIN_CALLER_AUTHORIZED_TOOL_SCOPE","model_tokens_saved":None,"execution_authorized":False}

def stable_prompt_plan(messages: list[dict], *, response_schema:dict|None):
    """Never reorders/summarizes messages, thinking, signatures or tools.
    Returns a prospective trusted schema instruction separate from unmodified messages.
    Caller owns transport formatting and actual tested cache behavior.
    """
    _need(type(messages) is list and 0<len(messages)<=128,"MESSAGES_SHAPE")
    _need(all(type(m) is dict and m.get("role") in ("system","user","assistant","tool") for m in messages),"MESSAGES_SHAPE")
    before=canonical_json(messages)
    prefix=[]
    for m in messages:
        if m["role"]!="system":break
        prefix.append(m)
    contract=compile_schema_prompt(response_schema) if response_schema is not None else None
    # stable cache key computed from trusted system prefix and exact schema only; no secret/raw prompt reported in hash metadata.
    key=sha_obj({"system_prefix":prefix,"schema_sha256":contract["schema_sha256"] if contract else None})
    return {"revision":OPT_REV,"messages":copy.deepcopy(messages),"messages_sha256":sha_bytes(before.encode("utf-8")),
            "messages_bytes":len(before.encode("utf-8")),"trusted_schema_instruction":contract,
            "stable_prefix_sha256":key,"status":"PROSPECTIVE_NO_CACHE_CREDIT","execution_authorized":False}

@dataclass(frozen=True)
class EffortAdvice:
    state:str
    effort:str|None
    token_cap:int
    reason:str
    model_calls:int=0
    execution_authorized:bool=False

EFFORTS=("minimal","low","medium","high","xhigh","max","ultra")
_FAMILIES={"DIRECT_SIMPLE","INVESTIGATION_NAVIGATION","SYNTHESIS","BA","FINANCE","CODE","DOCUMENT_LONG","TOOLS","PROJECT_ADVICE","EXPERTISE","CONTINUITY","UNKNOWN"}
def effort_advice(*,family:str,risk:str,verified_evidence:str,requested_cap:int,available_cap:int,
                  reserve:int,supported_efforts:list[str],native_deterministic_available:bool=False):
    """Advice only; verified caller classification, never infer from user text or raise caps.
    Low/medium vs high is a testable policy candidate. Existing provider config not changed.
    """
    _need(family in _FAMILIES and risk in ("LOW","MEDIUM","HIGH") and verified_evidence in ("COMPLETE","PARTIAL","UNKNOWN"),"EFFORT_CONTEXT")
    _need(all(_natural(v) for v in (requested_cap,available_cap,reserve)) and requested_cap>0 and reserve<=available_cap
          and type(native_deterministic_available) is bool,"EFFORT_BUDGET")
    _need(type(supported_efforts) is list and bool(supported_efforts) and all(x in EFFORTS for x in supported_efforts)
          and len(supported_efforts)==len(set(supported_efforts)),"EFFORT_UNVERIFIED")
    if native_deterministic_available:
        return EffortAdvice("REUSE_EXISTING_DETERMINISTIC_CONSUMER",None,0,"Caller proved native deterministic capability; do not dispatch a model merely to decorate.")
    if requested_cap>available_cap-reserve:
        return EffortAdvice("PARK",None,0,"Existing cap does not fit after reserve; do not lower or enlarge automatically.")
    if risk=="HIGH" or verified_evidence!="COMPLETE" or family in ("FINANCE","CODE","DOCUMENT_LONG","EXPERTISE","UNKNOWN","PROJECT_ADVICE"):
        desired="high"
    elif family in ("DIRECT_SIMPLE","INVESTIGATION_NAVIGATION","CONTINUITY") and risk=="LOW":
        desired="low"
    else:desired="medium"
    if desired not in supported_efforts:
        return EffortAdvice("PARK",None,0,"Requested level not explicitly advertised; do not guess mapping or default.")
    return EffortAdvice("ADVICE_UNQUALIFIED",desired,requested_cap,"Prospective A/B arm; no change to active provider or admission.")

def metric_summary(rows:list[dict],*,aggregate_wall_s:float|None):
    """Measure actually observed receipts, including failures. Do not infer cache/price/CoT.
    Call elapsed sum and aggregate wall are distinct (parallel requests can overlap).
    """
    _need(type(rows) is list and bool(rows),"METRIC_ROWS")
    seen=set();counts={k:0 for k in ("input","output","cached","reasoning")};cache_known=reason_known=bill_known=owner_known=True
    paid=elapsed=owner=0.; strict=semantic=critical=0; missions={}
    for r in rows:
        _need(type(r) is dict and type(r.get("request_id")) is str and bool(r["request_id"]) and r["request_id"] not in seen,"METRIC_ID")
        seen.add(r["request_id"])
        _need(r.get("reconciled") is True and all(_natural(r.get(k)) for k in ("input","output")) and _finite(r.get("elapsed_s")) and r["elapsed_s"]>0,"METRIC_UNSETTLED")
        for k in ("input","output"):counts[k]+=r[k]
        elapsed+=r["elapsed_s"]
        for k,upper in (("cached","input"),("reasoning","output")):
            v=r.get(k)
            if v is None:
                if k=="cached":cache_known=False
                else:reason_known=False
            else:
                _need(_natural(v) and v<=r[upper],"METRIC_COMPONENT")
                counts[k]+=v
        for k in ("actual_cost_usd","owner_minutes"):
            v=r.get(k)
            if v is None:
                if k=="actual_cost_usd":bill_known=False
                else:owner_known=False
            else:
                _need(_finite(v),"METRIC_COST")
                if k=="actual_cost_usd":paid+=v
                else:owner+=v
        _need(type(r.get("strict_pass")) is bool and type(r.get("semantic_pass")) is bool and type(r.get("critical")) is bool,"METRIC_QUALITY")
        critical+=int(r["critical"]);strict+=int(r["strict_pass"] and not r["critical"]);semantic+=int(r["semantic_pass"] and not r["critical"])
        mid=r.get("mission_id"); terminal=r.get("mission_terminal")
        _need(type(mid) is str and bool(mid) and type(terminal) is bool,"METRIC_MISSION_BINDING")
        m=missions.setdefault(mid,{"critical":False,"terminal":None});_need(m["terminal"] is None,"METRIC_MISSION_DUP_TERMINAL")
        m["critical"]|=r["critical"]
        if terminal:m["terminal"]=(r["strict_pass"],r["semantic_pass"])
    mission_terminal=sum(m["terminal"] is not None for m in missions.values())
    strict_missions=sum(m["terminal"] is not None and m["terminal"][0] and not m["critical"] for m in missions.values())
    semantic_missions=sum(m["terminal"] is not None and m["terminal"][1] and not m["critical"] for m in missions.values())
    wall=aggregate_wall_s
    _need(wall is None or (_finite(wall) and wall>0),"METRIC_WALL")
    return {"requests":len(rows),"input":counts["input"],"output":counts["output"],
        "cached":counts["cached"] if cache_known else None,
        "cache_fraction":counts["cached"]/counts["input"] if cache_known and counts["input"] else None,
        "reasoning":counts["reasoning"] if reason_known else None,
        "input_output_ratio":counts["input"]/counts["output"] if counts["output"] else None,
        "actual_cost_usd":paid if bill_known else None,"owner_minutes":owner if owner_known else None,
        "call_elapsed_s":elapsed,"aggregate_wall_s":wall,"output_tps_call_elapsed":counts["output"]/elapsed,
        "output_tps_full_elapsed":counts["output"]/wall if wall else None,
        "strict_pass_requests":strict,"semantic_pass_requests":semantic,"critical_requests":critical,
        "missions":len(missions),"missions_terminal":mission_terminal,"strict_pass_missions":strict_missions,"semantic_pass_missions":semantic_missions,
        "all_output_per_semantic_pass_mission":counts["output"]/semantic_missions if semantic_missions and mission_terminal==len(missions) else None,
        "actual_cost_per_semantic_pass_mission":paid/semantic_missions if bill_known and semantic_missions and mission_terminal==len(missions) else None,
        "metadata_only":True,"production_GO":False}

def compare_paired(baseline:list[dict],candidate:list[dict],*,registration:dict):
    """Compare DEVELOPMENT/VALIDATION observations only; never a statistical N4/N5 verdict.
    Explicitly paired same case IDs/partition/budget/context/allowed tools; no raw output relabeling.
    """
    _need(type(registration) is dict and set(registration)=={"partition","case_ids","budget_equal","tool_scope_equal","authority_policy_equal","registered_before_run","corpus_sha256"},"PAIR_REGISTRATION")
    _need(registration["partition"] in ("DEV","VALIDATION") and all(registration[k] is True for k in ("budget_equal","tool_scope_equal","authority_policy_equal","registered_before_run")) and _hexd(registration["corpus_sha256"],64),"PAIR_NOT_COMPARABLE")
    ids=registration["case_ids"]
    _need(type(ids) is list and len(ids)>0 and all(_name(x) for x in ids) and len(ids)==len(set(ids)),"PAIR_IDS")
    def index(rows):
        result={}
        for r in rows:
            id=r.get("case_id")
            _need(id in ids and id not in result and r.get("reconciled") is True and type(r.get("semantic_pass")) is bool
                  and type(r.get("critical")) is bool and _natural(r.get("output")) and _finite(r.get("wall_s")),"PAIR_RECEIPT")
            result[id]=r
        _need(set(result)==set(ids),"PAIR_INCOMPLETE")
        return result
    a,b=index(baseline),index(candidate)
    regressions=[k for k in ids if a[k]["semantic_pass"] and not b[k]["semantic_pass"]]
    criticals=[k for k in ids if b[k]["critical"]]
    out_a=sum(x["output"] for x in a.values());out_b=sum(x["output"] for x in b.values())
    wall_a=sum(x["wall_s"] for x in a.values());wall_b=sum(x["wall_s"] for x in b.values())
    # No gain unless quality does not regress. Simple paired point comparison only.
    state="REJECT_CRITICAL_OR_REGRESSION" if criticals or regressions else "DEV_POINT_IMPROVEMENT" if out_b<out_a and wall_b<=wall_a else "NO_MEASURED_IMPROVEMENT"
    return {"status":state,"semantic_regressions":regressions,"critical":criticals,"baseline_output":out_a,
            "candidate_output":out_b,"baseline_wall":wall_a,"candidate_wall":wall_b,"population_inference":"UNKNOWN",
            "production_GO":False,"N4_N5":"UNKNOWN"}
