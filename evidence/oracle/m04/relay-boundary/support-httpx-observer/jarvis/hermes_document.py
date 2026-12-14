import json, hashlib, re
from .core import Refusal
from .memory import (DocumentGrant, valid_document_query, MAX_DOCUMENT_SEGMENTS, DOCUMENT_SEGMENT_BYTES, DOCUMENT_PAGE_FIELDS)
TOOL_NAME = "jarvis_document_page"

def _request(grant, args):
    if (type(grant) is not DocumentGrant or type(args) is not dict
            or set(args) not in ({"path","commit","index"},{"path","commit","find"},
                                 {"path","commit","find_many"})):
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    path=args["path"]
    if not isinstance(path,str) or path not in dict(grant.sources) or args["commit"]!=grant.commit:
        raise Refusal("DOCUMENT_REQUEST_SCOPE")
    if "find" in args:
        if not valid_document_query(args["find"]):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif "find_many" in args:
        q=args["find_many"]
        if (type(q) is not list or not 1<=len(q)<=4 or any(not valid_document_query(x) for x in q)
                or len(set(q))!=len(q)):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif type(args["index"]) is not int or not 0<=args["index"]<MAX_DOCUMENT_SEGMENTS:
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    return path

def _checked_projection(grant,args,row):
    """Check transport shape/identity, not authenticity. Requires a trusted controller."""
    path=_request(grant,args)
    def need(ok):
        if not ok:
            raise Refusal("DOCUMENT_PROJECTION_INVALID")
    def integer(x,lo,hi):
        return type(x) is int and lo<=x<=hi
    need(type(row) is dict)
    need((row.get("commit"),row.get("path"),row.get("source_blob"))
         ==(grant.commit,path,dict(grant.sources)[path]))
    size,count=row.get("source_bytes"),row.get("segment_count")
    need(integer(size,0,1024*1024) and integer(count,0,MAX_DOCUMENT_SEGMENTS)
         and (size==0)==(count==0) and count<=size)
    need(isinstance(row.get("source_sha256"),str) and re.fullmatch(r"[0-9a-f]{64}",row["source_sha256"]) is not None)
    if "index" in args:
        need(set(row)==DOCUMENT_PAGE_FIELDS and type(row["index"]) is int and row["index"]==args["index"]
             and 0<=row["index"]<max(1,count) and isinstance(row["text"],str))
        data=row["text"].encode("utf-8")
        need(integer(row["start"],0,size) and integer(row["end"],row["start"],size)
             and len(data)==row["end"]-row["start"]<=DOCUMENT_SEGMENT_BYTES
             and (bool(data)==bool(count)) and row["segment_sha256"]==hashlib.sha256(data).hexdigest())
    else:
        key="search" if "find" in args else "searches"
        fields={"commit","path","source_blob","source_sha256","source_bytes","segment_count",
                "controller_coverage","model_coverage","search_semantics",key}
        need(set(row)==fields and row["controller_coverage"]=="COMPLETE_VERIFIED"
             and row["model_coverage"]=="EXCERPTS_ONLY"
             and row["search_semantics"]=="CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE")
        queries=[args["find"]] if key=="search" else args["find_many"]
        searches=[row[key]] if key=="search" else row[key]
        need(type(searches) is list and len(searches)==len(queries))
        for query,search in zip(queries,searches):
            need(type(search) is dict and set(search)=={"query","matching_lines","shown","omitted","selection","matches"})
            n,k,om=search["matching_lines"],search["shown"],search["omitted"]
            need(search["query"]==query and search["selection"]=="LAST_MATCHING_LINES_IN_FILE_ORDER"
                 and integer(n,0,size+1) and integer(k,0,3) and k==min(3,n)
                 and integer(om,0,n) and om==n-k and type(search["matches"]) is list and len(search["matches"])==k)
            previous=0
            for hit in search["matches"]:
                need(type(hit) is dict and set(hit)=={"line","column","excerpt_start_column","excerpt",
                     "excerpt_truncated","start_byte","end_byte","pages"})
                line,col,first=hit["line"],hit["column"],hit["excerpt_start_column"]
                txt,lo,hi,pg=hit["excerpt"],hit["start_byte"],hit["end_byte"],hit["pages"]
                need(integer(line,previous+1,size+1) and integer(col,1,size+1) and integer(first,1,col)
                     and isinstance(txt,str) and 1<=len(txt)<=240 and txt[col-first:col-first+len(query)]==query
                     and type(hit["excerpt_truncated"]) is bool and integer(lo,0,size) and integer(hi,lo+1,size)
                     and hi-lo==len(txt.encode("utf-8")) and type(pg) is list and 1<=len(pg)<=2
                     and all(integer(p,0,count-1) for p in pg) and pg==sorted(set(pg)))
                previous=line
    wire=json.dumps(row,ensure_ascii=False,separators=(",",":"))
    need(len(wire.encode("utf-8"))<=104857)
    return wire
