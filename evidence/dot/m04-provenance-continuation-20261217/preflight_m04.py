"""Read-only DEV preflight candidate for the selected D04/M04 projection contract."""
from jarvis.core import Refusal
from jarvis.document_bundle_fixture import verify_description
from jarvis.hermes_document import _request
from jarvis.memory import pinned_document_from_bytes, DOCUMENT_SEGMENT_BYTES
from consumer_m04 import MAX_OBSERVATIONS, can, sha

PROFILE = {
    "profile":"D04-FIND-MANY-4/1",
    "request_context":"D04-v1 fixture only",
    "m04_projection_blob":"0fb21b03a364f84774ef4c25f3697fefb11547b9",
    "m06_citation_blob":"b378c99e4814f1982f9f681756fd27730f98653a",
    "max_queries_per_source":4,
    "query_groups_per_source":1,
    "empty_query_status":"NOT_REQUESTED",
    "mandatory_complete_pages_before_searches":True,
    "max_observations":MAX_OBSERVATIONS,
    "observation_unit":"one local M04 page or FIND_MANY projection, not HTTP GETs",
}

def require(ok,code):
    if not ok:
        raise Refusal(code)

def query_plan(authorization, *, project, task_id):
    """Run before the real producer's prepared-admission/source-read actions."""
    env,g,rows=verify_description(authorization,project=project,task_id=task_id)
    plan=[]
    for s in rows:
        queries=list(s.queries)
        require(len(queries)<=PROFILE["max_queries_per_source"],"M04_QUERY_PROFILE_UNSUPPORTED")
        if queries:
            # Exercise the identical request grammar, not a second parser.
            _request(g,dict(path=s.path,commit=g.commit,find_many=queries))
        plan.append(dict(path=s.path,blob_oid=s.blob_oid,sha256=s.sha256,queries=queries))
    return dict(status="QUERY_PLAN_COMPATIBLE_ONLY", profile_sha256=sha(can(PROFILE)),
                request_digest=env["request_digest"], envelope_sha256=sha(authorization.envelope),
                project=project,task_id=task_id,commit=g.commit,
                objective_version=env["objective_version"],sources=plan,authority_granted=False)

def observation_plan(prior, authorization, *, project, task_id, verified_source_bytes):
    """Count complete canonical pages from the *already locally verified* bytes.

    Passing bytes as data does not grant authorization. The future caller must
    capture them inside its trusted prepare boundary, not from a tool response.
    No extra source reader and no acquisition appear in this function.
    """
    now=query_plan(authorization,project=project,task_id=task_id)
    require(can(prior)==can(now),"M04_PRECLAIM_PLAN_CHANGED")
    _,grant,sources=verify_description(authorization,project=project,task_id=task_id)
    require(type(verified_source_bytes) is dict and list(verified_source_bytes)==[s.path for s in sources],
            "M04_PRECLAIM_COVERAGE_MISSING")
    base=[]
    total=0
    for s in sources:
        raw=verified_source_bytes[s.path]
        require(type(raw) is bytes and sha(raw)==s.sha256,"M04_PRECLAIM_SOURCE_BYTES")
        # Reconstruct a real canonical page layout; integer division on byte
        # length can undercount UTF-8 pages cut before a multibyte character.
        doc=pinned_document_from_bytes(grant,s.path,s.blob_oid,raw)
        pages=max(1,len(doc.segments))
        searches=int(bool(s.queries))
        total+=pages+searches
        base.append(dict(path=s.path,blob_oid=s.blob_oid,pages=pages,search_observations=searches,
                         search_status="PLANNED" if searches else "NOT_REQUESTED"))
    require(total<=PROFILE["max_observations"],"M04_OBSERVATION_PLAN_EXCEEDS_BUDGET")
    return dict(status="FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED",
                plan_sha256=sha(can(now)),profile_sha256=now["profile_sha256"],
                counts_by_path=base,observations=total,limit=PROFILE["max_observations"],
                authority_granted=False,task_finish="NOT_EXECUTED")
