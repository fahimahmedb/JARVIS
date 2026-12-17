"""M04/M05 archived projection sidecar, never a current-state authority."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import sys

PINS={
    "m03-vector.json": {
        "commit": "b058db6d56f4720603cd9c9644e546b3abef36d2",
        "path": "evidence/dot/m03-multisource-20261217/fixture_vector.json",
        "blob": "e805e5053e23449496055b76e8de6807c90b38ff"
    },
    "m04-profiled.json": {
        "commit": "8311e5b30f63b41af908c1e467f660cdf8f2aec6",
        "path": "evidence/dot/m04-provenance-continuation-20261217/profiled-handoff.json",
        "blob": "cfe0d168d7906445c84f1992b338e2624d3d45fb"
    },
    "m06-prior.json": {
        "commit": "387a4de54424ca1cec9cd5f0ea11c5597bfb1bc4",
        "path": "evidence/dot/m06-assurance-continuation-20261217/proof.json",
        "blob": "a6067e01cdc4959e4afbf6f784b1040941d05fd7"
    },
    "wire-a.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-a.json",
        "blob": "394209d8bda65e9e4e9f60f0c2d0af9da1747eef"
    },
    "wire-b.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-b.json",
        "blob": "3302172287439a10ec41e829547df040cd24f32b"
    },
    "wire-c.json": {
        "commit": "f7ae5ba0f42e71eab64ea64b388653f554099910",
        "path": "evidence/dot/m04-provenance-continuation-20261217/wire-c.json",
        "blob": "fc197c953d26d234ef43398837847c147dec731c"
    },
    "m06-profiled.json": {
        "commit": "334ee9082b4a3c734eeee2b00fe4c827a2a0ff80",
        "path": "evidence/dot/m06-assurance-continuation-20261217/profiled-citation-proof.json",
        "blob": "afa78a118512a0292fd1053af5004e9e2416ab28"
    },
    "m06-profiled.log": {
        "commit": "334ee9082b4a3c734eeee2b00fe4c827a2a0ff80",
        "path": "evidence/dot/m06-assurance-continuation-20261217/profiled-citation-terminal.log",
        "blob": "14cd6806d56f1e53ba94ff1e58e1bf2a5bc3442f"
    },
    "c-not-requested.json": {
        "commit": "d84fbd1135baa58ede31bb4724e436741d9b5a83",
        "path": "evidence/dot/m04-provenance-continuation-20261217/status-only-c.json",
        "blob": "0695a5921d72eac6230b540d3b996c9fdc2c2d4f"
    },
    "c-not-requested.log": {
        "commit": "d84fbd1135baa58ede31bb4724e436741d9b5a83",
        "path": "evidence/dot/m04-provenance-continuation-20261217/status-only-export-terminal.log",
        "blob": "78ac735c274b7784ba69807004ce553c63402992"
    }
}
PATHS=("docs/a.txt","evidence/b.txt","brief.txt")
FILES=("wire-a.json","wire-b.json","wire-c.json")
HEX64=re.compile(r"[a-f0-9]{64}\Z")
CLAIM_FIELDS=("project","task_id","request_digest","objective_version","envelope_sha256",
              "fence_sha256","compatibility_sha256","profiled_fence_sha256","profile_sha256")

class Refusal(ValueError):
    pass

def need(ok,error):
    if not ok:
        raise Refusal(error)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def oid(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def can(row):
    return json.dumps(row,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def strict(b):
    def pairs(xs):
        obj={}
        for k,v in xs:
            need(k not in obj,"DUPLICATE_OBJECT_KEY")
            obj[k]=v
        return obj
    need(type(b) is bytes and 0<len(b)<=131072,"INPUT_BYTES")
    return json.loads(b.decode(),object_pairs_hook=pairs)

def fields(x, keys):
    return type(x) is dict and x.keys()==set(keys.split())

def hex64(s):
    return type(s) is str and HEX64.fullmatch(s) is not None

def exact(a,b):
    return can(a)==can(b)

def pin(data):
    need(type(data) is dict and data.keys()==PINS.keys(),"EVIDENCE_FILES")
    for n,s in data.items():
        need(type(s) is bytes and oid(s)==PINS[n]["blob"],"SOURCE_PIN:"+n)

def record(log, prefix):
    rows=[s[len(prefix):] for s in log.splitlines() if s.startswith(prefix)]
    need(len(rows)==1,"TRACE_RECORD_COUNT")
    return rows[0]

def context(data):
    pin(data)
    vector=strict(data["m03-vector.json"])
    handoff=strict(data["m04-profiled.json"])
    review=strict(data["m06-profiled.json"])
    empty=strict(data["c-not-requested.json"])
    need(record(data["m06-profiled.log"],b"PROFILED_REVIEW ")==can(review),
         "REVIEW_TERMINAL_BYTES")
    need(record(data["c-not-requested.log"],b"SELECTED ")==data["c-not-requested.json"],
         "EMPTY_TERMINAL_BYTES")
    env=vector["envelope"]
    need(sha(can(env))==handoff["envelope_sha256"]==vector["binding_event"]["envelope_sha256"]
         and handoff["fence_sha256"]==vector["binding_event"]["fence_sha256"]
         and env["commit"]==handoff["commit"]
         and env["request_digest"]==handoff["request_digest"]==sha(can(vector["request"]))
         and handoff["citation"]=="NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
         and handoff["clearance_granted"] is False and handoff["task_finish"]=="NOT_EXECUTED",
         "M04_ARCHIVE_SUBJECT")
    return vector,handoff,review,empty

def validate_review(vector,handoff,review,handoff_bytes):
    need(fields(review,"authority_granted claim compatibility_sha256 current_live_fence envelope_sha256 fence_sha256 generation objective_version observations_sha256 owner paths profile_sha256 profiled_fence_sha256 profiled_handoff_blob profiled_handoff_sha256 project request_digest schema status subject_commit task_finish task_id")
         and review["schema"]=="D04-M06-PROFILED-TEXT-EVIDENCE/1","PROFILED_REVIEW_REQUIRED")
    need(review["authority_granted"] is False and review["claim"]=="UNKNOWN" and
         review["task_finish"]=="NOT_EXECUTED" and review["current_live_fence"]=="NOT_OBSERVED"
         and review["status"]=="ARCHIVED_PROFILED_D04_TEXT_REVIEWED_NO_LIVE_CLEARANCE",
         "REVIEW_CANNOT_GRANT_AUTHORITY")
    need(all(exact(review[k],handoff[k]) for k in CLAIM_FIELDS)
         and review["subject_commit"]==handoff["commit"]
         and all(exact(review[k],vector["binding_event"][k]) for k in ("generation","owner"))
         and review["observations_sha256"]==sha(can(handoff["observations"]))
         and review["profiled_handoff_blob"]==oid(handoff_bytes)
         and review["profiled_handoff_sha256"]==sha(handoff_bytes),
         "REVIEW_DOES_NOT_MATCH_HANDOFF")
    need(type(review["paths"]) is list and
         all(fields(x,"blob citation_sha256 path path_request_sha256 profiled_text_sha256 raw_wire_sha256 source_sha256 wire_sha256")
             for x in review["paths"])
         and [x["path"] for x in review["paths"]]==[x["path"] for x in handoff["sources"]]==list(PATHS),
         "REVIEW_COVERAGE_SET")
    for c,r in zip(review["paths"],handoff["sources"],strict=True):
        need((c["blob"],c["source_sha256"],c["path_request_sha256"],c["raw_wire_sha256"],c["wire_sha256"])
             ==(r["blob"],r["text_sha256"],r["request_sha256"],r["wire_sha256"],r["canonical_sha256"])
             and hex64(c["citation_sha256"]),"REVIEW_PATH_SCOPE")
        proof={k:v for k,v in c.items() if k!="profiled_text_sha256"}
        need(sha(can(dict(profiled_fence_sha256=review["profiled_fence_sha256"],
                          compatibility_sha256=review["compatibility_sha256"],**proof)))
             ==c["profiled_text_sha256"],"REVIEW_PROFILED_TEXT_DIGEST")

def selected_archive(data,path,*,expected_profiled_fence):
    """Provide one archived wire and a separate review sidecar, not an R3 snapshot."""
    vector,handoff,review,_=context(data)
    validate_review(vector,handoff,review,data["m04-profiled.json"])
    need(type(path) is str and path in PATHS,"ONE_PATH_REQUIRED")
    need(expected_profiled_fence==handoff["profiled_fence_sha256"],"SELECTED_DIFFERENT_ATTEMPT")
    i=PATHS.index(path)
    c=review["paths"][i]; name=FILES[i]
    wire=data[name]
    doc=strict(wire)
    s=vector["envelope"]["sources"][i]
    need(doc["path"]==path and doc["commit"]==review["subject_commit"]
         and doc["source_blob"]==s["blob_oid"] and doc["source_sha256"]==s["sha256"]
         and [v["query"] for v in doc["searches"]]==s["queries"]
         and (sha(wire),sha(can(doc)))==(c["raw_wire_sha256"],c["wire_sha256"]),
         "VIEW_DOCUMENT_CONTEXT")
    return dict(presentation=dict(raw_document_utf8=wire.decode(),document_sha256=sha(wire),
                                  document_ref=PINS[name]),
                sidecar=dict(schema="D04-ARCHIVED-PRESENTATION-SIDECAR/1",path=path,
                             review_ref=PINS["m06-profiled.json"],review_status="BOUND_TEXT_REVIEWED_IN_FIXTURE",
                             profiled_fence_sha256=expected_profiled_fence,
                             source_commit=review["subject_commit"],
                             path_request_sha256=c["path_request_sha256"],
                             citation_sha256=c["citation_sha256"],
                             profiled_text_sha256=c["profiled_text_sha256"],
                             claim="UNKNOWN",current_live_fence="NOT_OBSERVED",
                             task_status="NOT_INFERRED",task_finish="NOT_EXECUTED",authority_granted=False))

def selected_empty(data,path,*,expected_profiled_fence,attached_review=None):
    """Status hint only; no document and no citation for this alternative subject."""
    _,nominal,_,selected=context(data)
    need(type(path) is str and path==selected["path"],"ONE_PATH_REQUIRED")
    need(expected_profiled_fence==selected["profiled_fence_sha256"] and
         expected_profiled_fence!=nominal["profiled_fence_sha256"],"SELECTED_DIFFERENT_ATTEMPT")
    need(fields(selected,"authority_granted path profiled_fence_sha256 projection status task_finish")
         and selected["status"]=="NOT_REQUESTED" and selected["projection"] is None
         and selected["authority_granted"] is False and selected["task_finish"]=="NOT_EXECUTED",
         "EMPTY_ARCHIVE_POLICY")
    need(attached_review is None,"UNREQUESTED_PATH_CANNOT_BORROW_CITATION")
    return dict(presentation=dict(document=None,document_sha256=None,document_notice="DOCUMENT_NOT_REQUESTED"),
                sidecar=dict(schema="D04-ARCHIVED-PRESENTATION-SIDECAR/1",path=path,
                             selection_ref=PINS["c-not-requested.json"],review_status="NOT_REQUESTED",
                             profiled_fence_sha256=expected_profiled_fence,
                             citation_sha256=None,claim="UNKNOWN",current_live_fence="NOT_OBSERVED",
                             task_status="NOT_INFERRED",task_finish="NOT_EXECUTED",authority_granted=False))

def fail(code,call):
    try:
        call()
    except Refusal as r:
        need(str(r)==code, "UNEXPECTED_REFUSAL "+str(r))
        print("REFUSED",code)
        return
    raise AssertionError("Unexpected success "+code)

def checks(data):
    v,n,p,z=context(data)
    h=n["profiled_fence_sha256"]; e=z["profiled_fence_sha256"]
    packets=[selected_archive(data,path,expected_profiled_fence=h) for path in PATHS]
    for path,fn,s in zip(PATHS,FILES,packets,strict=True):
        w=s["presentation"]["raw_document_utf8"]
        need(w.encode()==data[fn] and s["sidecar"]["path"]==path
             and not any(k in strict(data[fn]) for k in ("citation_sha256","profiled_fence_sha256","authority_granted")),
             "DOCUMENT_BYTES_UNCHANGED")
        print("ARCHIVED_VIEW",path,s["presentation"]["document_sha256"],s["sidecar"]["review_status"])
    c=selected_empty(data,PATHS[2],expected_profiled_fence=e)
    need(c["presentation"]==dict(document=None,document_sha256=None,document_notice="DOCUMENT_NOT_REQUESTED")
         and c["sidecar"]["citation_sha256"] is None,"NO_CREDIT_FOR_EMPTY")
    print("NO_DOCUMENT",PATHS[2],c["presentation"]["document_notice"],
          "DISTINCT_FROM_NOMINAL_C",e!=h)
    fail("UNREQUESTED_PATH_CANNOT_BORROW_CITATION",
         lambda:selected_empty(data,PATHS[2],expected_profiled_fence=e,attached_review=packets[2]["sidecar"]))
    fail("SELECTED_DIFFERENT_ATTEMPT",lambda:selected_archive(data,PATHS[2],expected_profiled_fence=e))
    fail("ONE_PATH_REQUIRED",lambda:selected_archive(data,PATHS[:2],expected_profiled_fence=h))
    pre=strict(data["m06-prior.json"])
    fail("PROFILED_REVIEW_REQUIRED",lambda:validate_review(v,n,pre,data["m04-profiled.json"]))
    forged=deepcopy(p);forged["authority_granted"]=True
    fail("REVIEW_CANNOT_GRANT_AUTHORITY",lambda:validate_review(v,n,forged,data["m04-profiled.json"]))
    swapped=deepcopy(p);swapped["paths"][1]["profiled_text_sha256"]=swapped["paths"][0]["profiled_text_sha256"]
    fail("REVIEW_PROFILED_TEXT_DIGEST",lambda:validate_review(v,n,swapped,data["m04-profiled.json"]))
    print("OUTPUT "+can(dict(archived_views=[s["sidecar"] for s in packets],
                             absent_document=c,live_access="NOT_TESTED",task_finish="NOT_EXECUTED")).decode())
    print("RESULT 3_CITED_ARCHIVED_VIEWS_1_NO_DOCUMENT_6_REFUSALS_NO_AUTHORITY")

if __name__=="__main__":
    if sys.argv[1:]==["--stdin"]:
        contents={n:v.encode() for n,v in strict(sys.stdin.buffer.read()).items()}
    elif len(sys.argv)==2:
        contents={n:(Path(sys.argv[1])/n).read_bytes() for n in PINS}
    else:
        raise SystemExit("usage: archived-sidecar.py EVIDENCE_DIR")
    checks(contents)
