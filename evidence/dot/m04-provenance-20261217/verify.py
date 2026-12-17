"""D04-v1 offline provenance receipt verifier; Python 3.11+ standard library.

The original request bytes are archived independently of reported results. This
tool checks a fixed synthetic subject against independently pinned evidence.
It neither establishes a real authority nor touches a runtime or task.
"""
import base64
import binascii
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import sys

UPSTREAM = {
    "m03-handoff.md": {
        "commit": "b3b07a9e1bde0644f757bebd2bb97a83f095bc26",
        "path": "evidence/dot/m03-admit-next-20261217/HANDOFF.md",
        "blob": "589d97294577997869d48fefdd2c89f15f1f2db0"
    },
    "m04-terminal.log": {
        "commit": "1ec00377396180782e5871f97a9a45653ecaed1d",
        "path": "evidence/dot/m04-d04-v1-20261217/terminal.log",
        "blob": "ca5c0c921bfe3cc71205859d109988354cbc507e"
    },
    "wire-a.json": {
        "commit": "b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7",
        "path": "evidence/dot/m04-m05-consumer-20261217/wire-a.json",
        "blob": "077f238ac1772e3e01c20982914a3ee54a64b377"
    },
    "wire-b.json": {
        "commit": "b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7",
        "path": "evidence/dot/m04-m05-consumer-20261217/wire-b.json",
        "blob": "8b44490b4409dae40e108c97d3b7b4174611d2c6"
    },
    "wire-c.json": {
        "commit": "b6a33d4d5fc91cf1e0dcc6d74e8557db50f3efd7",
        "path": "evidence/dot/m04-m05-consumer-20261217/wire-c.json",
        "blob": "84ef64368dbf81dac03f081d5e19be7fb2fbedab"
    },
    "m06-handoff.json": {
        "commit": "3ad0fbc16aa7adbd8e2c6de3f46d0deeb09ff298",
        "path": "evidence/dot/m06-routing-20261217/d04-handoff.json",
        "blob": "c457fcb2e7e950a86ff6b869ee840b17a1d91c93"
    },
    "m06-citation.log": {
        "commit": "3ad0fbc16aa7adbd8e2c6de3f46d0deeb09ff298",
        "path": "evidence/dot/m06-routing-20261217/d04.log",
        "blob": "fbe2777ab9b8647a1c51c88f36a938149d6847d0"
    },
    "m04-fixture.py": {
        "commit": "1ec00377396180782e5871f97a9a45653ecaed1d",
        "path": "evidence/dot/m04-d04-v1-20261217/d04.py",
        "blob": "a26b168292ea70ccce2fac61a57bb4193c1401fe"
    }
}
PATHS = ("docs/a.txt", "evidence/b.txt", "brief.txt")
WIRE_NAMES = ("wire-a.json", "wire-b.json", "wire-c.json")
HEX40 = re.compile(r"[a-f0-9]{40}\Z")
HEX64 = re.compile(r"[a-f0-9]{64}\Z")
ARCHIVE_SCHEMA = "D04-REQUEST-ARCHIVE/1"
LIMIT = 1024 * 1024

class Refusal(ValueError):
    pass

def need(ok,reason):
    if not ok:
        raise Refusal(reason)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def oid(b):
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def can(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                      allow_nan=False).encode("utf-8")

def strict(raw):
    need(type(raw) is bytes and 0 < len(raw) <= LIMIT, "JSON_SIZE")
    def pairs(ps):
        result={}
        for k,v in ps:
            need(k not in result,"DUPLICATE_OBJECT_KEY")
            result[k]=v
        return result
    def invalid(_):
        raise Refusal("JSON_CONSTANT")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=invalid)
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise Refusal("JSON_INVALID") from exc

def fields(obj, *ks):
    return type(obj) is dict and obj.keys()==set(ks)

def h40(v):
    return type(v) is str and HEX40.fullmatch(v) is not None

def h64(v):
    return type(v) is str and HEX64.fullmatch(v) is not None

def same(a,b):
    # JSON equality without Python bool/int collapse or loss of list order.
    return can(a)==can(b)

def fixture_archive():
    # Original seed from pinned D04 fixture; no wire/consumer output used.
    payloads=(b"alpha shared proof\n"+b"x"*(17000-19),
              b"alpha shared proof\n"+b"x"*(17000-19),
              b"gamma unique proof\n"+b"y"*(80-19))
    qs=(["alpha","ABSENT_A"],["alpha","ABSENT_B"],["gamma","ABSENT_C"])
    sources=[dict(path=p,blob_oid=oid(raw),sha256=sha(raw),queries=q)
             for p,raw,q in zip(PATHS,payloads,qs,strict=True)]
    original=dict(task="D04-v1",objective="Observe the three distinct path-bound proofs",
                  manifest=sources)
    raw=can(original)
    env=dict(project="fixture-m04",task_id=sha(b"D04-v1"),request_origin="fixture-only",
             request_digest=sha(raw),objective_version=1,commit="1"*40,
             manifest_blob=oid(can(sources)),sources=sources,
             citation_policy="require-separate-M06-review-before-finish")
    fence=dict(owner="synthetic-m03",generation=7,id=env["task_id"],
               project=env["project"],envelope_sha256=sha(can(env)))
    return dict(schema=ARCHIVE_SCHEMA,original_request_b64=base64.b64encode(raw).decode("ascii"),
                envelope=env,fence=fence)

def local_archive(packet):
    """Consistency, not trust. The packet supplies all inputs at this stage."""
    need(fields(packet,"schema","original_request_b64","envelope","fence")
         and packet["schema"]==ARCHIVE_SCHEMA,"ARCHIVE_SHAPE")
    encoded=packet["original_request_b64"]
    need(type(encoded) is str and 0 < len(encoded)<=4096,"ORIGINAL_BYTES_REQUIRED")
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise Refusal("ORIGINAL_ENCODING") from exc
    need(base64.b64encode(raw).decode("ascii")==encoded,"ORIGINAL_ENCODING")
    env=packet["envelope"]
    need(fields(env,"project","task_id","request_origin","request_digest","objective_version",
                "commit","manifest_blob","sources","citation_policy")
         and type(env["objective_version"]) is int and env["objective_version"]>0
         and env["request_origin"]=="fixture-only" and env["project"]=="fixture-m04"
         and env["citation_policy"]=="require-separate-M06-review-before-finish"
         and h64(env["task_id"]) and h64(env["request_digest"])
         and h40(env["commit"]) and h40(env["manifest_blob"]), "ENVELOPE_SHAPE")
    need(sha(raw)==env["request_digest"],"ORIGINAL_BYTES_DIGEST")
    req=strict(raw)
    need(fields(req,"task","objective","manifest") and req["task"]=="D04-v1"
         and type(req["objective"]) is str and 0<len(req["objective"])<=256,
         "ORIGINAL_SHAPE")
    need(can(req)==raw,"ORIGINAL_BYTES_NOT_CANONICAL")
    sources=env["sources"]
    need(type(sources) is list and len(sources)==3,"SOURCE_SET")
    for s,path in zip(sources,PATHS,strict=True):
        need(fields(s,"path","blob_oid","sha256","queries") and s["path"]==path
             and h40(s["blob_oid"]) and h64(s["sha256"]), "SOURCE_IDENTITY")
        qs=s["queries"]
        need(type(qs) is list and 1<=len(qs)<=4
             and all(type(q) is str and re.fullmatch(r"[a-zA-Z0-9_]{1,128}",q) for q in qs)
             and len(set(qs))==len(qs),"QUERIES_SHAPE")
    need(same(req["manifest"], sources) and oid(can(sources))==env["manifest_blob"],
         "MANIFEST_DIGEST")
    fence=packet["fence"]
    need(fields(fence,"owner","generation","id","project","envelope_sha256")
        and type(fence["generation"]) is int and fence["generation"]>0
        and type(fence["owner"]) is str and 0<len(fence["owner"])<=64
        and (fence["id"],fence["project"],fence["envelope_sha256"])
        ==(env["task_id"],env["project"],sha(can(env))),"FENCE_LINK")
    return env, fence

def at(input_bytes):
    """Pin upstream evidence independently of the supplied archive/proof."""
    need(type(input_bytes) is dict and input_bytes.keys()==UPSTREAM.keys(),"SUPPORT_FILES")
    for name,pin in UPSTREAM.items():
        raw=input_bytes[name]
        need(type(raw) is bytes and 0 < len(raw)<=LIMIT and oid(raw)==pin["blob"],
             "SUPPORT_PIN:"+name)
    return input_bytes

def original_anchors(input_bytes):
    a=at(input_bytes)
    log=a["m04-terminal.log"].decode("utf-8")
    lines=[line[8:] for line in log.splitlines() if line.startswith("HANDOFF ")]
    need(len(lines)==1, "M04_RECEIPT_COUNT")
    prod=strict(lines[0].encode("utf-8"))
    need(fields(prod,"envelope_sha256","fence_sha256","model_coverage","paths","status")
         and prod["status"]=="FIXTURE_ONLY_PENDING_SEPARATE_CITATION_REVIEW"
         and prod["model_coverage"]=="EXCERPTS_ONLY"
         and h64(prod["envelope_sha256"]) and h64(prod["fence_sha256"]),
         "M04_SCOPE")
    need(type(prod["paths"]) is list and len(prod["paths"])==len(PATHS)
         and all(type(row) is list and len(row)==4 for row in prod["paths"]),
         "M04_ROWS_SHAPE")
    h=strict(a["m06-handoff.json"])
    need(fields(h,"fixture","status","producer","envelope_sha256","fence_sha256",
                "paths","claim","authority_granted","reader")
         and h["fixture"]=="D04-v1" and h["claim"]=="UNKNOWN" and h["authority_granted"] is False
         and h["status"]=="SYNTHETIC_CITATIONS_VERIFIED_SEPARATELY_NO_TASK_FINISH"
         and same(h["producer"],UPSTREAM["m04-terminal.log"])
         and h["reader"]==dict(commit=UPSTREAM["wire-a.json"]["commit"],
                              directory=UPSTREAM["wire-a.json"]["path"].rsplit("/",1)[0]+"/"),
         "SUPPORT_SUBJECT")
    combined=(prod["envelope_sha256"],prod["fence_sha256"])
    need(combined==(h["envelope_sha256"],h["fence_sha256"]),"SUPPORT_BINDING")
    # M03 published the agreed schema and fixture quantities, not a held lease.
    handoff=a["m03-handoff.md"].decode("utf-8")
    need(all(f'{x}' in handoff for x in combined),"M03_ALIGNMENT")
    raw_bound=[x.split(" ") for x in a["m06-citation.log"].decode("utf-8").splitlines()
               if x.startswith("BOUND ")]
    need(type(h["paths"]) is list and len(h["paths"])==len(PATHS)
         and all(fields(row,"path","blob","text_sha256","wire_sha256","citation_sha256",
                        "raw_wire_sha256") for row in h["paths"])
         and [r[0] for r in prod["paths"]]==list(PATHS)
         and [r["path"] for r in h["paths"]]==list(PATHS)
         and [["BOUND",r["path"],r["citation_sha256"]] for r in h["paths"]]==raw_bound
         and all(h64(r["citation_sha256"]) for r in h["paths"]),
         "SUPPORT_CITATION_INDEX")
    nom={row["path"]:row for row in h["paths"]}
    need(all(p==[p[0],nom[p[0]]["blob"],nom[p[0]]["text_sha256"],nom[p[0]]["wire_sha256"]]
             for p in prod["paths"]),"SUPPORT_RESULT_ALIGN")
    return combined,nom

def projection_identity(raw, env, source):
    """Check result labels against original URI and ordered searches, not vice versa."""
    row=strict(raw)
    need(fields(row,"commit","path","source_blob","source_sha256","source_bytes","segment_count",
                "controller_coverage","model_coverage","search_semantics","searches"),
         "RESULT_SHAPE")
    need((row["path"],row["commit"],row["source_blob"],row["source_sha256"])==
         (source["path"],env["commit"],source["blob_oid"],source["sha256"])
         and row["controller_coverage"]=="COMPLETE_VERIFIED"
         and row["model_coverage"]=="EXCERPTS_ONLY"
         and row["search_semantics"]=="CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",
         "RESULT_SOURCE")
    need(type(row["searches"]) is list
         and all(type(x) is dict and "query" in x for x in row["searches"])
         and same([x["query"] for x in row["searches"]],source["queries"]),"RESULT_QUERY")
    return row

def verify(raw_archive, independent_evidence):
    combined,nom=original_anchors(independent_evidence)
    packet=strict(raw_archive)
    need(can(packet)==raw_archive,"ARCHIVE_CANONICAL")
    env,fence=local_archive(packet)
    need(sha(can(env))==combined[0],"ORIGINAL_ENVELOPE_ANCHOR")
    need(sha(can(fence))==combined[1],"ATTEMPT_ANCHOR")
    receipt=[]
    for source,name in zip(env["sources"],WIRE_NAMES,strict=True):
        original_name=source["path"]
        witness=nom[original_name]
        raw=independent_evidence[name]
        row=projection_identity(raw,env,source)
        need((witness["blob"],witness["text_sha256"],witness["wire_sha256"],
              witness["raw_wire_sha256"])==(source["blob_oid"],source["sha256"],
                                            sha(can(row)),sha(raw)),"RESULT_DIGEST_LINK")
        request=dict(path=original_name,commit=env["commit"],find_many=source["queries"])
        receipt.append(dict(path=original_name,blob=witness["blob"],text_sha256=witness["text_sha256"],
                            path_request_sha256=sha(can(request)),wire_sha256=witness["wire_sha256"],
                            raw_wire_sha256=witness["raw_wire_sha256"],
                            citation_sha256=witness["citation_sha256"]))
    return dict(schema="D04-PROVENANCE-RECEIPT/1",fixture="D04-v1",
                status="SYNTHETIC_REQUEST_RESULT_AND_CITATION_REFERENCES_LINKED",
                request_digest=env["request_digest"],envelope_sha256=combined[0],
                fence_sha256=combined[1],archive_sha256=sha(raw_archive),
                objective_version=env["objective_version"],request_origin=env["request_origin"],
                subject_commit=env["commit"],paths=receipt,
                support={name:dict(ref, sha256=sha(independent_evidence[name])) for name,ref in UPSTREAM.items()},
                authority_granted=False,task_finish="NOT_PROVED",live_fence="NOT_OBSERVED",
                model_coverage="EXCERPTS_ONLY")

def confirm(proof, raw_archive, evidence):
    """Read back a caller-supplied receipt; never certify it just by its own hash."""
    strict(proof)
    wanted=can(verify(raw_archive,evidence))
    need(proof==wanted,"RECEIPT_READBACK_MISMATCH")
    return sha(wanted)

def adjust(packet, *, request=None):
    if request is not None:
        raw=can(request)
        packet["original_request_b64"]=base64.b64encode(raw).decode("ascii")
        packet["envelope"]["request_digest"]=sha(raw)
        packet["envelope"]["sources"]=request["manifest"]
        packet["envelope"]["manifest_blob"]=oid(can(request["manifest"]))
    packet["fence"]["envelope_sha256"]=sha(can(packet["envelope"]))
    return packet

def tests(b,e,record):
    good=verify(b,e)
    proof=can(good)
    need(confirm(record,b,e)==sha(proof),"PUBLISHED_PROOF")
    print("SYNTHETIC_READBACK",sha(proof),"PATHS",len(good["paths"]),
          "SUPPORT_PINS",len(UPSTREAM),"AUTHORITY",good["authority_granted"])
    packet=strict(b)
    need(same(packet,fixture_archive()),"ARCHIVE_FIXTURE_RECORDED")
    need(len({p["path_request_sha256"] for p in good["paths"]})==3,"REQUEST_DIGEST_CARDINALITY")
    for p in good["paths"]:
        print("PATH_REQUEST",p["path"],p["path_request_sha256"])
    original=base64.b64decode(packet["original_request_b64"])
    def reject(label, expected, thunk):
        try:
            thunk()
        except Refusal as exc:
            need(str(exc)==expected,f"{label}: expected {expected}; observed {exc!s}")
            print("REFUSED",label,exc)
            return
        raise AssertionError(f"{label}: unexpectedly accepted")
    different=deepcopy(packet)
    alternate_req=strict(original)
    alternate_req["manifest"][1]["queries"]=alternate_req["manifest"][0]["queries"][:]
    adjust(different,request=alternate_req)
    good_local,_=local_archive(different)
    b_alternate=strict(e["wire-a.json"])
    b_alternate["path"]=PATHS[1]
    projection_identity(can(b_alternate),good_local,good_local["sources"][1])
    print("COUNTEREXAMPLE_REFLECTED_REQUEST_AND_RESULT_ARE_LOCALLY_CONSISTENT")
    reject("reflect_A_request_and_result_to_B","ORIGINAL_ENVELOPE_ANCHOR",
           lambda:verify(can(different),e))

    # A JSON value can have two valid byte representations; exact original is one.
    raw_same_value=original+b"\n"
    need(same(strict(original),strict(raw_same_value)),"SETUP_SAME_JSON_VALUE")
    raw_other=deepcopy(packet)
    raw_other["original_request_b64"]=base64.b64encode(raw_same_value).decode("ascii")
    reject("original_bytes_changed_only","ORIGINAL_BYTES_DIGEST",lambda:verify(can(raw_other),e))

    objective=strict(original)
    objective["objective"]+=" (a different scope)"
    changed_objective=adjust(deepcopy(packet), request=objective)
    local_archive(changed_objective)
    reject("compatible_outputs_under_a_different_objective","ORIGINAL_ENVELOPE_ANCHOR",
           lambda:verify(can(changed_objective),e))

    foreign_attempt=deepcopy(packet)
    foreign_attempt["fence"]["generation"]+=1
    local_archive(foreign_attempt)
    reject("current_request_reused_under_new_generation","ATTEMPT_ANCHOR",
           lambda:verify(can(foreign_attempt),e))
    foreign_commit=deepcopy(packet)
    foreign_commit["envelope"]["commit"]="2"*40
    adjust(foreign_commit)
    local_archive(foreign_commit)
    reject("other_commit_with_same_paths_and_request","ORIGINAL_ENVELOPE_ANCHOR",
           lambda:verify(can(foreign_commit),e))

    # Independently pinned support bytes are not substituted by a matching semantic hash.
    support_wire=e["wire-b.json"]+b"\n"
    need(same(strict(support_wire),strict(e["wire-b.json"])),"WIRE_SAME_JSON_VALUE")
    reject("reformatted_support_wire","SUPPORT_PIN:wire-b.json",
           lambda:verify(b,{**e,"wire-b.json":support_wire}))
    omitted=dict(packet);omitted.pop("original_request_b64")
    reject("no_original_supplied","ARCHIVE_SHAPE",lambda:verify(can(omitted),e))
    dup=b'{"schema":"D04-REQUEST-ARCHIVE/1",'+b[1:]
    reject("duplicate_archive_key","DUPLICATE_OBJECT_KEY",lambda:verify(dup,e))

    altered_citation=deepcopy(good)
    altered_citation["paths"][1]["citation_sha256"]=altered_citation["paths"][0]["citation_sha256"]
    reject("same_blob_citation_substitution_after_handoff","RECEIPT_READBACK_MISMATCH",
           lambda:confirm(can(altered_citation),b,e))
    pretend=deepcopy(good)
    pretend["task_finish"]="DONE_VERIFIED"
    pretend["authority_granted"]=True
    reject("upgrade_of_synthetic_receipt_to_authority","RECEIPT_READBACK_MISMATCH",
           lambda:confirm(can(pretend),b,e))
    print("RESULT SYNTHETIC_PROVENANCE_1_READBACK_10_REFUSED_NO_MISSION_AUTHORITY")

def read_path(path):
    with path.open("rb") as f:
        data=f.read(LIMIT+1)
    need(len(data)<=LIMIT,"INPUT_SIZE")
    return data

def unpack(p):
    def decode(text):
        return base64.b64decode(text,validate=True)
    return (decode(p["archive"]),{k:decode(v) for k,v in p["evidence"].items()},
            decode(p["record"]) if "record" in p else None)

def cli():
    print_version=lambda: print("PYTHON",sys.version.split()[0])
    args=sys.argv[1:]
    if args==["--make-fixture"]:
        sys.stdout.buffer.write(can(fixture_archive())); return
    if len(args)==2 and args[0]=="--stdin" and args[1] in {"verify","test","confirm"}:
        b,e,p=unpack(strict(sys.stdin.buffer.read(LIMIT+1))); mode=args[1]
    elif len(args) in {3,4} and args[0] in {"verify","test","confirm"}:
        mode=args[0]
        b=read_path(Path(args[1]))
        e={name:read_path(Path(args[2])/name) for name in UPSTREAM}
        p=read_path(Path(args[3])) if len(args)==4 else None
    else:
        raise SystemExit("Use: verify.py verify|test|confirm archive.json SUPPORT_DIR [proof.json]")
    if mode=="verify":
        sys.stdout.buffer.write(can(verify(b,e)))
    elif mode=="confirm":
        need(p is not None,"RECEIPT_REQUIRED")
        print("CONFIRMED",confirm(p,b,e))
    else:
        need(p is not None,"RECEIPT_REQUIRED")
        print_version()
        tests(b,e,p)

if __name__=="__main__":
    try:
        cli()
    except Refusal as err:
        print("REFUSED",err,file=sys.stderr)
        raise SystemExit(2)
