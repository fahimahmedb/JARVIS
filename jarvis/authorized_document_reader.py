"""Bounded documentary observation for an already admitted DEV task.

The controller owns authentication, admission, the lease, the authorized loader,
STOP, and final publication. This module receives the seven pre-authorized names
and literal questions, never consults a filesystem/network API or creates authority.
"""
from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
import re
import unicodedata

from jarvis.core import Refusal, canonical, digest
from jarvis.model import strict_json

REQUEST={"owner","repository","commit","task_id","recipient","files"}
LEASE={"task_id","generation","attempt_count","request_sha256","lease_id"}
BASE_FILE={"path","blob_oid","terms"}
V1_OBSERVATION="JARVIS-M04-LEASE-DOCUMENT-OBSERVATION/1"
V1_PUBLIC="JARVIS-M04-LEASE-DOCUMENT-CHECK/1"
PRIVATE_KEYS={"schema","lease","source_vector_sha256","found","observation_sha256"}
MAX_FILE=524288
# Only a controller-authorized L06 DEV evaluation needs this bounded opt-in.
L06_MAX_FILE=661023
MAX_TOTAL=2097152
MAX_TERMS=8


def need(ok):
    if not ok:
        raise Refusal("M04_BOUND_DOCUMENT_REFUSED")


def hexof(value,n):
    return type(value) is str and len(value)==n and re.fullmatch(r"[a-f0-9]+",value) is not None


def safe(value,limit):
    return type(value) is str and 0<len(value)<=limit and value==value.strip() and all(
        unicodedata.category(char)[0]!="C" for char in value)


def path_ok(value):
    if not safe(value,384) or "\\" in value or value.startswith("/"):
        return False
    return bool(PurePosixPath(value).parts
                and all(part not in ("",".","..") for part in value.split("/")))


def as_bytes(x):
    return canonical(x).encode("utf-8")


def freeze(x):
    """Controller objects are snapshotted before callbacks that may run later."""
    return strict_json(as_bytes(x))


def bind(request,binding):
    need(type(request) is dict and request.keys()==REQUEST and type(binding) is dict and binding.keys()==LEASE)
    need(type(request["files"]) is list and len(request["files"])==7)
    need(safe(request["owner"],128) and safe(request["recipient"],128)
         and type(request["repository"]) is str and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",request["repository"])
         and len(request["repository"])<=180 and all(part not in (".","..") for part in request["repository"].split("/")) and hexof(request["task_id"],64) and hexof(request["commit"],40))
    need(all(type(binding[k]) is int and 1<=binding[k]<=2**31-1 for k in ("generation","attempt_count"))
         and hexof(binding["task_id"],64) and binding["task_id"]==request["task_id"] and safe(binding["lease_id"],128)
         and hexof(binding["request_sha256"],64))
    seen=set()
    for doc in request["files"]:
        need(type(doc) is dict and doc.keys() in (BASE_FILE, BASE_FILE|{"sha256"}))
        path,blob,terms=doc["path"],doc["blob_oid"],doc["terms"]
        need(path_ok(path) and path not in seen and hexof(blob,40)
             and type(terms) is list and 1<=len(terms)<=MAX_TERMS and all(safe(t,128) for t in terms)
             and len(terms)==len(set(terms)))
        if "sha256" in doc:
            need(hexof(doc["sha256"],64))
        seen.add(path)
    rq, lease = freeze(request), freeze(binding)
    need(lease["request_sha256"]==digest(as_bytes(rq)))
    return rq,lease


def check_file_limit(max_file_bytes):
    need(type(max_file_bytes) is int and MAX_FILE <= max_file_bytes <= L06_MAX_FILE)
    return max_file_bytes


class BoundedDocumentAdapter:
    def __init__(self,load_exact,is_running, *, repo_scope=None, max_file_bytes=MAX_FILE):
        need(callable(load_exact) and callable(is_running))
        self._load=load_exact
        self._is_running=is_running
        self._repo_scope=repo_scope
        self._max_file_bytes=check_file_limit(max_file_bytes)

    def _active(self,binding):
        try:
            active=self._is_running(binding.copy())
        except Exception:
            active=False
        need(active is True)

    def _scan(self,request,binding):
        self._active(binding)
        if self._repo_scope is not None:
            need((request["repository"],request["commit"])==self._repo_scope)
        counts=dict(documents=0,queries=0,matched_terms=0,distinct_matched_lines=0,total_occurrences=0)
        source=[]
        size=0
        for item in request["files"]:
            self._active(binding)
            blob=item["blob_oid"]
            try:
                raw=self._load(item["path"],blob)
            except Exception:
                raise Refusal("M04_BOUND_DOCUMENT_REFUSED") from None
            self._active(binding)
            need(type(raw) is bytes and 0<len(raw)<=self._max_file_bytes and size+len(raw)<=MAX_TOTAL)
            size+=len(raw)
            got=hashlib.sha1(b"blob "+str(len(raw)).encode("ascii")+b"\x00"+raw).hexdigest()
            sha=digest(raw)
            need(got==blob and ("sha256" not in item or sha==item["sha256"]))
            try:
                lines=raw.decode("utf-8").split("\n")
            except UnicodeError:
                raise Refusal("M04_BOUND_DOCUMENT_REFUSED") from None
            hits=[0]*len(item["terms"])
            for line in lines:
                frequencies=[line.count(term) for term in item["terms"]]
                if any(frequencies):
                    counts["distinct_matched_lines"]+=1
                    for i,n in enumerate(frequencies):
                        hits[i]+=n
            counts["total_occurrences"]+=sum(hits)
            counts["matched_terms"]+=sum(n>0 for n in hits)
            counts["queries"]+=len(item["terms"])
            counts["documents"]+=1
            source.append([blob,sha])
        self._active(binding)
        private={"schema":V1_OBSERVATION,"lease":binding,
                 "source_vector_sha256":digest(as_bytes(source)),"found":counts}
        return dict(private,observation_sha256=digest(as_bytes(private)))

    def read(self,bound_request,lease_binding):
        return self._scan(*bind(bound_request,lease_binding))

    def verify(self,bound_request,lease_binding,observation):
        rq,ls=bind(bound_request,lease_binding)
        need(type(observation) is dict and observation.keys()==PRIVATE_KEYS
             and observation.get("schema")==V1_OBSERVATION
             and type(observation.get("lease")) is dict and observation["lease"].keys()==LEASE
             and all(type(observation["lease"][key]) is type(ls[key])
                     and observation["lease"][key]==ls[key] for key in LEASE)
             and hexof(observation.get("source_vector_sha256"),64)
             and hexof(observation.get("observation_sha256"),64))
        counts=observation["found"]
        need(type(counts) is dict and counts.keys()=={"documents","queries","matched_terms","distinct_matched_lines","total_occurrences"}
             and all(type(v) is int and 0<=v<=MAX_TOTAL*MAX_TERMS for v in counts.values()))
        seen=freeze(observation)
        need(seen["observation_sha256"]==digest(as_bytes({k:v for k,v in seen.items() if k!="observation_sha256"})))
        exact=self._scan(rq,ls)
        need(as_bytes(seen)==as_bytes(exact))
        self._active(ls)
        return {"schema":V1_PUBLIC,"status":"LITERAL_FIELDS_RECOMPUTED",**exact["found"]}


def make_adapter(load_exact,is_running, *, max_file_bytes=MAX_FILE):
    return BoundedDocumentAdapter(load_exact,is_running,max_file_bytes=max_file_bytes)
