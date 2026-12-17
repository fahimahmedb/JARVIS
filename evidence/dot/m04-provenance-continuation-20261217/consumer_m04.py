"""M04 DEV handoff for the selected M03 Bound prototype, not a runtime hook."""
import hashlib
import json
from jarvis.core import LeaseScope, Refusal
from jarvis.document_bundle_fixture import Authorization, Bound, verify_description
from jarvis.hermes_document import document_result, _checked_projection
from jarvis.memory import MAX_DOCUMENT_SEGMENTS, document_matches, verify_document_pages

MAX_OBSERVATIONS = 128

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def can(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def check(ok,code):
    if not ok:
        raise Refusal(code)

def consume(bound, authority, *, project, task_id, reader):
    """Build a local non-authoritative receipt; caller gives the frozen original.

    Bind a single-use handoff once. Do not let caller-supplied result fields or
    the LeaseScope alone pick the request. Both remain with the controller.
    No side effects through this function other than the supplied read callback.
    """
    check(type(bound) is Bound and type(authority) is Authorization and callable(reader),
          "M04_FIXTURE_INPUT")
    envelope,expected_grant,expected_specs = verify_description(
        authority, project=project, task_id=task_id)
    desc=bound.describe()
    check(desc["sources"]==expected_specs and
          desc["objective_version"]==envelope["objective_version"] and
          desc["envelope_sha256"]==sha(authority.envelope),
          "M04_AUTHORITY_MISMATCH")
    # M03 prototype admits up to six. One M04 result currently admits four.
    # An empty *plan* means pages only; a nonempty plan is never silently cut.
    check(all(len(s.queries)<=4 for s in expected_specs),"M04_UNSUPPORTED_QUERY_COUNT")
    grant,(lease,running)=bound.adapter_inputs()
    scope=getattr(running,"__self__",None)
    check(grant==expected_grant and type(scope) is LeaseScope
          and getattr(running,"__func__",None) is LeaseScope.is_running
          and scope.task_id==lease["id"]==task_id and scope.project==lease["project"]==project
          and scope._owner==lease["owner"] and scope._generation==lease["generation"],
          "M04_LEASE_IDENTITY")
    fence = dict(id=task_id,project=project,owner=lease["owner"],generation=lease["generation"],
                 envelope_sha256=desc["envelope_sha256"])
    check(sha(can(fence))==desc["fence_sha256"],"M04_FENCE_IDENTITY")
    observations=[]

    def current():
        # Bound includes resolver/original bytes, HEAD, root provenance, one
        # persisted binding and the same LeaseScope. Do not feed this wrapper to
        # the stricter native adapter that expects the original method object.
        try:
            bound.assert_current()
            return True
        except Exception:
            return False

    def call(path, **argument):
        check(current(),"M04_DOCUMENT_HANDOFF_REVOKED")
        check(len(observations)<MAX_OBSERVATIONS,"M04_OBSERVATION_BUDGET")
        args=dict(commit=grant.commit,path=path,**argument)
        row=document_result(grant,args,reader,current)
        wire=_checked_projection(grant,args,row)
        check(current(),"M04_DOCUMENT_HANDOFF_REVOKED")
        observations.append({"path":path,**argument})
        return row,wire

    docs={}
    for s in expected_specs:
        head_page,_=call(s.path,index=0)
        count=head_page["segment_count"]
        check(type(count) is int and 0<=count<=MAX_DOCUMENT_SEGMENTS,
              "M04_SEGMENT_COUNT")
        pages=[head_page]
        for i in range(1,count):
            pages.append(call(s.path,index=i)[0])
        doc=verify_document_pages(grant,s.path,pages)
        check(doc.sha256==s.sha256,"M04_VERIFIED_SOURCE_DIFFERS")
        docs[s.path]=(doc,len(pages))

    links=[]
    wire_by_path={}
    for s in expected_specs:
        doc,page_count=docs[s.path]
        link=dict(path=s.path,blob=s.blob_oid,text_sha256=doc.sha256,pages=page_count)
        if s.queries:
            queries=list(s.queries)
            row,wire=call(s.path,find_many=queries)
            check(row["source_sha256"]==doc.sha256 and
                  can(row["searches"])==can([document_matches(doc,q,3) for q in queries]),
                  "M04_PROJECTION_NOT_VERIFIED_FROM_PAGES")
            link.update(request_sha256=sha(can(dict(path=s.path,commit=grant.commit,find_many=queries))),
                        canonical_sha256=sha(can(row)),wire_sha256=sha(wire.encode("utf-8")))
            wire_by_path[s.path]=wire
        else:
            link["search_status"]="NOT_REQUESTED"
        links.append(link)
    check(current(),"M04_DOCUMENT_HANDOFF_REVOKED")
    return dict(status="LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED",
                project=project,task_id=task_id,commit=grant.commit,
                request_digest=envelope["request_digest"],objective_version=envelope["objective_version"],
                envelope_sha256=desc["envelope_sha256"],fence_sha256=desc["fence_sha256"],
                sources=links,observations=observations,
                effects="READ_ONLY_FIXTURE",citation="SEPARATE_REVIEW_REQUIRED",
                clearance_granted=False,task_finish="NOT_EXECUTED",wires=wire_by_path)
