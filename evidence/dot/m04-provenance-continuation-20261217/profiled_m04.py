"""DEV only: guard the M04 consumer with the selected profiled M03 binding."""
import json
from jarvis.core import Refusal
from jarvis.memory import MAX_DOCUMENT_SEGMENTS
from preflight_m04 import query_plan, PROFILE
from consumer_m04 import consume, can, sha

PROFILE_SHA = "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415"

def need(ok,error):
    if not ok:
        raise Refusal(error)

def exact(x, y):
    return can(x)==can(y)

def keys(x, fields):
    return type(x) is dict and x.keys()==set(fields.split())

def binding(bound, authorization, *, project, task_id, expected_profiled_fence):
    """The expected fence comes separately from the trusted M03 caller's event."""
    actual=bound.describe()
    plan=query_plan(authorization,project=project,task_id=task_id)
    need(exact(plan["profile_sha256"],PROFILE_SHA) and sha(can(PROFILE))==PROFILE_SHA,
         "PROFILE_NOT_SELECTED")
    need("compatibility" in actual and "profiled_fence_sha256" in actual,
         "PROFILED_HANDOFF_REQUIRED")
    proof=actual["compatibility"]
    need(keys(proof,"status profile_sha256 plan_sha256 counts_by_path observations limit authority_granted task_finish envelope_sha256")
         and proof["status"]=="FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED"
         and proof["authority_granted"] is False
         and proof["task_finish"]=="NOT_EXECUTED"
         and proof["profile_sha256"]==PROFILE_SHA
         and proof["plan_sha256"]==sha(can(plan))
         and proof["envelope_sha256"]==actual["envelope_sha256"]==plan["envelope_sha256"]
         and type(proof["observations"]) is int and type(proof["limit"]) is int
         and 0<proof["observations"]<=proof["limit"]==PROFILE["max_observations"],
         "PROFILED_COMPATIBILITY_INVALID")
    compat_sha=sha(can(proof))
    profiled=sha(can(dict(fence_sha256=actual["fence_sha256"],compatibility_sha256=compat_sha)))
    need(profiled==actual["profiled_fence_sha256"]==expected_profiled_fence,
         "PROFILED_FENCE_MISMATCH")
    counts=proof["counts_by_path"]
    need(type(counts) is list and len(counts)==len(plan["sources"]), "PROFILED_COUNT_SET")
    mandatory=[]
    optional=[]
    for item,s in zip(counts,plan["sources"],strict=True):
        searches=bool(s["queries"])
        need(keys(item,"path blob_oid pages search_observations search_status")
             and (item["path"],item["blob_oid"])==(s["path"],s["blob_oid"])
             and type(item["pages"]) is int and 1<=item["pages"]<=MAX_DOCUMENT_SEGMENTS
             and type(item["search_observations"]) is int
             and item["search_observations"]==int(searches)
             and item["search_status"]==("PLANNED" if searches else "NOT_REQUESTED"),
             "PROFILED_COUNTS_INVALID")
        mandatory.extend({"path":s["path"],"index":i} for i in range(item["pages"]))
        if searches:
            optional.append(dict(path=s["path"],find_many=s["queries"]))
    ordered=mandatory+optional
    need(len(ordered)==proof["observations"], "PROFILED_COUNT_TOTAL")
    return plan,actual,compat_sha,ordered

def consume_profiled(bound, authorization, *, project, task_id, expected_profiled_fence, reader):
    opts=dict(project=project,task_id=task_id,expected_profiled_fence=expected_profiled_fence)
    plan,first,compat_sha,ordered=binding(bound,authorization,**opts)
    reads=[]
    def scoped_reader(grant,path):
        need(len(reads)<len(ordered) and ordered[len(reads)]["path"]==path,
             "PROFILED_READ_OUT_OF_PLAN")
        bound.assert_current()
        reads.append(path)
        return reader(grant,path)
    packet=consume(bound,authorization,project=project,task_id=task_id,reader=scoped_reader)
    need(exact(packet["observations"],ordered)
         and reads==[x["path"] for x in ordered]
         and packet["envelope_sha256"]==plan["envelope_sha256"]
         and packet["fence_sha256"]==first["fence_sha256"]
         and packet["task_finish"]=="NOT_EXECUTED" and packet["clearance_granted"] is False,
         "PROFILED_RESULT_OUT_OF_PLAN")
    _,last,seen,_=binding(bound,authorization,**opts)
    need(seen==compat_sha and last["profiled_fence_sha256"]==expected_profiled_fence,
         "PROFILED_RECEIPT_DRIFT")
    return dict(packet,profile_sha256=PROFILE_SHA,compatibility_sha256=compat_sha,
                profiled_fence_sha256=expected_profiled_fence,observed_read_count=len(reads),
                citation="NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED")

def select_current_projection(packet, bound, authorization, *, selection, expected_profiled_fence):
    """Trusted fixture selection only. Emit one unchanged R3 wire, never the bundle."""
    need(keys(selection,"project task_id commit path profiled_fence_sha256")
         and type(selection["path"]) is str and bool(selection["path"])
         and selection["profiled_fence_sha256"]==expected_profiled_fence,
         "EXPLICIT_PROFILED_PATH_REQUIRED")
    opts={k:selection[k] for k in ("project","task_id")}
    plan,desc,csha,schedule=binding(bound,authorization,**opts,
                                   expected_profiled_fence=expected_profiled_fence)
    path=selection["path"]
    need(selection["commit"]==plan["commit"]
         and all(packet[k]==plan[k] for k in ("project","task_id","commit","envelope_sha256"))
         and packet.get("fence_sha256")==desc["fence_sha256"]
         and packet.get("profiled_fence_sha256")==expected_profiled_fence
         and packet.get("compatibility_sha256")==csha
         and packet.get("profile_sha256")==PROFILE_SHA
         and packet.get("citation")=="NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
         and packet.get("task_finish")=="NOT_EXECUTED"
         and packet.get("clearance_granted") is False
         and exact(packet.get("observed_read_count"),len(schedule))
         and exact(packet.get("observations"),schedule),"PROFILED_PROJECTION_SUBJECT")
    choices=[s for s in plan["sources"] if s["path"]==path]
    payload=[r for r in packet["sources"] if r["path"]==path]
    need(len(choices)==len(payload)==1,"SELECTED_PATH_OUT_OF_SCOPE")
    s=choices[0]
    row=payload[0]
    raw=packet["wires"].get(path)
    if not s["queries"]:
        need(raw is None and row.get("search_status")=="NOT_REQUESTED",
             "NO_SEARCH_DOES_NOT_YIELD_PROJECTION")
        receipt={"status":"NOT_REQUESTED","path":path,"projection":None}
    else:
        need(type(raw) is str and sha(raw.encode())==row.get("wire_sha256"),
             "SELECTED_PROJECTION_WIRE_MISMATCH")
        projection=json.loads(raw)
        request=dict(path=path,commit=plan["commit"],find_many=s["queries"])
        need((projection["path"],projection["commit"],projection["source_blob"],
              projection["source_sha256"])==(path,plan["commit"],s["blob_oid"],s["sha256"])
             and [v["query"] for v in projection["searches"]]==s["queries"]
             and sha(can(projection))==row["canonical_sha256"]
             and sha(can(request))==row["request_sha256"],
             "SELECTED_PROJECTION_QUERY_MISMATCH")
        receipt={"status":"ONE_LOCAL_FIXTURE_PROJECTION","path":path,"projection":raw}
    bound.assert_current()
    return dict(receipt,profiled_fence_sha256=expected_profiled_fence,
                task_finish="NOT_EXECUTED",authority_granted=False)
