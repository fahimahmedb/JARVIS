"""Small preconditions for admitted upstream functions, not a second tool runtime.

A trusted caller must supply page_count and independent source evidence. These
parameters are not model input, and the caller identity is not authenticated by
this module. Actual OS isolation and provenance of web acquisition remain gates.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone
from functools import lru_cache
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]/"deploy/hermes/upstream-reference"
UPSTREAM="750c82d8c6ea29fe0d431cd71d4baef86692eb64"
PATHS={
 "layout":"skills/productivity/pdf/scripts/pdf_form_layout.py",
 "feed":"optional-skills/research/rss-feeds/scripts/feed.py",
 "citations":"skills/research/grounded-citations/scripts/sources.py",
}
class Refusal(ValueError): pass
def require(ok,reason):
    if not ok: raise Refusal(reason)
@lru_cache(maxsize=3)
def _load(name):
    relative=PATHS[name]
    manifest=json.loads((ROOT/"MANIFEST.json").read_text())
    require(manifest["release"]==UPSTREAM,"UPSTREAM_RELEASE_DRIFT")
    path=ROOT/relative
    raw=path.read_bytes()
    require(not path.is_symlink() and hashlib.sha256(raw).hexdigest()==manifest["files"][relative]["sha256"],"UPSTREAM_CONTENT_DRIFT")
    spec=importlib.util.spec_from_file_location("jarvis_upstream_"+name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
def _finite(x):
    return type(x) in (int,float) and abs(x)<=1_000_000 and math.isfinite(x)
def guard_pdf_layout(spec,page_count):
    require(type(page_count) is int and 1<=page_count<=100000,"TRUSTED_PAGE_COUNT_REQUIRED")
    require(isinstance(spec,dict) and isinstance(spec.get("fields"),list) and len(spec["fields"])<=1000,"LAYOUT_SPEC")
    size=spec.get("page_size","A4")
    require((isinstance(size,str) and size.lower() in ("a4","letter")) or
            (isinstance(size,(tuple,list)) and len(size)==2 and all(_finite(x) and x>0 for x in size)),"PAGE_SIZE")
    for f in spec["fields"]:
        require(isinstance(f,dict),"FIELD_OBJECT")
        page=f.get("page",1)
        require(type(page) is int and 1<=page<=page_count,"FIELD_PAGE")
        for key in ("entry_box","label_box"):
            box=f.get(key)
            if box is None:continue
            require(isinstance(box,(tuple,list)) and len(box)==4 and all(_finite(x) for x in box),"FIELD_COORDINATES")
    return _load("layout").validate(spec)
def guard_feed_entries(entries,limit,since=None):
    require(isinstance(entries,list) and len(entries)<=10000 and type(limit) is int and 1<=limit<=10000,"FEED_INPUT")
    cutoff=None
    if since is not None:
        require(isinstance(since,str),"INVALID_SINCE")
        try:
            cutoff=datetime.fromisoformat(since)
        except (ValueError,TypeError):raise Refusal("INVALID_SINCE")
        if cutoff.tzinfo is None:cutoff=cutoff.replace(tzinfo=timezone.utc)
        cutoff=cutoff.astimezone(timezone.utc).isoformat()
    valid=[];rejected=[]
    for i,entry in enumerate(entries):
        if not isinstance(entry,dict):
            rejected.append({"index":i,"reason":"INVALID_ENTRY"});continue
        row=dict(entry);value=row.get("published")
        if value is not None:
            try:
                dt=datetime.fromisoformat(value)
                if dt.tzinfo is None:raise ValueError("timezone missing")
                row["published"]=dt.astimezone(timezone.utc).isoformat()
            except (TypeError,ValueError,OverflowError):
                rejected.append({"index":i,"reason":"INVALID_PUBLISHED_DATE"});continue
        else:row["published"]=None
        valid.append(row)
    return {"entries":_load("feed").filter_entries(valid,limit,cutoff),"rejected":rejected}
@dataclass(frozen=True)
class SourceEvidence:
    """Text bytes and digest from an independently trusted acquisition receipt."""
    url:str
    text_sha256:str
    text_bytes:bytes
def verify_bound_quote(source_id,quote,trusted_sources,ledger_urls):
    require(type(source_id) is int and source_id>0 and source_id in trusted_sources and source_id in ledger_urls,"SOURCE_NOT_ADMITTED")
    require(isinstance(quote,str) and 3<=len(quote.split()) and len(quote)<=2000,"QUOTE_SIZE")
    src=trusted_sources[source_id]
    require(isinstance(src,SourceEvidence) and isinstance(src.url,str) and src.url==ledger_urls[source_id],"SOURCE_URL_MISMATCH")
    url=urlsplit(src.url)
    require(url.scheme in ("https","http") and bool(url.hostname) and url.username is None and url.password is None,"SOURCE_URL")
    require(isinstance(src.text_bytes,bytes) and 0<len(src.text_bytes)<=4*1024*1024 and isinstance(src.text_sha256,str) and bool(re.fullmatch(r"[a-f0-9]{64}",src.text_sha256)) and hashlib.sha256(src.text_bytes).hexdigest()==src.text_sha256,"EVIDENCE_BYTES_MISMATCH")
    try:text=src.text_bytes.decode("utf-8")
    except UnicodeError:raise Refusal("EVIDENCE_UTF8")
    require(_load("citations").quote_in_evidence(quote,text),"QUOTE_NOT_IN_BOUND_TEXT")
    return {"source_id":source_id,"url":src.url,"text_sha256":src.text_sha256,"quote":quote,"scope":"BOUND_TEXT_ONLY"}
