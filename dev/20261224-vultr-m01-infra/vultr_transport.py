"""JARVIS M01 Vultr exact-free transport candidate. No default live constructor.
No queue, tool execution, automatic retry, fallback, production activation or private-data admission.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol, Any, Callable
import hashlib, os, stat, re, time, copy, ssl, math
from decimal import Decimal
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, HTTPSHandler, HTTPRedirectHandler, Request
from urllib.error import HTTPError, URLError
import vultr_protocol as P

ROUTE=P.ORIGIN+"/v1/messages"
MODEL=P.CANON
ALIAS=P.ALIAS
MAX_BODY=512*1024
MAX_OUTPUT=120000
MAX_INPUT=1_000_000
SAFE_ID=re.compile(r"[A-Za-z0-9._:-]{1,160}\Z")
SAFE_NAME=re.compile(r"[A-Za-z0-9_]{1,64}\Z")
ALLOWED_EGRESS={"SYNTHETIC","PUBLIC"}
class TransportError(RuntimeError):
    def __init__(self,code,effect):
        super().__init__(code);self.code=code;self.effect=effect
def require(ok,code):
    if not ok:raise P.Stop(code)
def sha(x):return P.sha(x)
def num(x):return type(x) is int and x>=0
def idok(x):return type(x) is str and bool(SAFE_ID.fullmatch(x))
def exact_keys(obj,keys):
    return type(obj) is dict and set(obj)==set(keys)
def nonempty(x,maxlen=MAX_BODY):
    return type(x) is str and bool(x.strip()) and len(x.encode())<=maxlen and "\x00" not in x

class Authority(Protocol):
    """Trusted native control.db boundary. No new queue/state in transport.
    begin atomically checks rights, account exclusive/free proof, token reserve, 30rpm,
    one inflight, durable dedup by attempt_id. claim contains claim_id, attempt_id,
    payload_sha256; extra native fields allowed. mark_dispatch must fsync before return.
    settle atomically records receipt and usage; abort predispatch only; unknown
    durably quarantines account/attempt and retains reservation, no automatic replay.
    """
    def begin(self,meta:dict)->dict:...
    def check(self,claim:dict)->bool:...
    def bind_preflight(self,claim:dict,facts:dict)->bool:...
    def mark_dispatch(self,claim:dict,payload_sha256:str)->None:...
    def settle(self,claim:dict,receipt:dict)->None:...
    def abort(self,claim:dict,reason:str)->None:...
    def unknown(self,claim:dict,reason:str)->None:...
    def live_permitted(self,meta:dict)->bool:...
    def history_permitted(self,claim:dict,history_sha256:str)->bool:...

class Wire(Protocol):
    kind:str
    def get(self,path:str,*,deadline:float,cancelled:Callable[[],bool])->dict:...
    def stream(self,payload:dict,*,deadline:float,cancelled:Callable[[],bool])->dict:...

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise P.Stop("REDIRECT_DENIED")

def key_from_fd(fd:int,expected_hash:str)->str:
    """Trusted host must open private credential FD (no path/secret in payload or logs).
    File owner/current uid and mode600 are verified. No claim of secure Python erasure.
    """
    require(type(fd) is int and type(expected_hash) is str and re.fullmatch(r"[a-f0-9]{64}",expected_hash),"KEY_BINDING")
    st=os.fstat(fd);require(stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_mode&0o077==0,"KEY_FILE_MODE")
    require(0<st.st_size<=4096,"KEY_FILE_SIZE")
    os.lseek(fd,0,os.SEEK_SET);raw=os.read(fd,4097);require(len(raw)<=4096,"KEY_FILE_SIZE")
    try:key=raw.decode("utf-8").strip()
    except UnicodeError:raise P.Stop("KEY_FORMAT")
    require(len(key)>8 and all(32<ord(c)<127 for c in key) and hashlib.sha256(key.encode()).hexdigest()==expected_hash,"KEY_BINDING")
    return key

class HTTPWire:
    """Only exact Vultr HTTPS routes, no env proxy, no redirect, no raw response logs.
    Must be constructed by a trusted external authorization factory. Transport still
    refuses all live use unless Authority.live_permitted(meta) is positively true.
    """
    kind="live"
    wall_bound=False
    def __init__(self,*,key_fd:int,expected_key_sha256:str,verified_host_factory:bool=False,cafile:str|None=None):
        require(verified_host_factory is True,"LIVE_FACTORY_NOT_ADMITTED")
        self.__key=key_from_fd(key_fd,expected_key_sha256)
        self.__opener=build_opener(ProxyHandler({}),HTTPSHandler(context=ssl.create_default_context(cafile=cafile)),NoRedirect())
    def _open(self,method,path,body,deadline,cancelled):
        require(not cancelled() and time.monotonic()<deadline,"CANCEL_OR_DEADLINE")
        public=method=="GET" and path in (P.MODELGET,P.CATALOG,P.DETAIL,P.ALIASLIST) and body is None
        admin=method=="GET" and path==P.USAGE and body is None
        post=method=="POST" and path=="/v1/messages" and type(body) is dict and body.get("model")==ALIAS and body.get("stream") is True
        require(public or admin or post,"DESTINATION_DENIED")
        h={"Accept":"text/event-stream" if post else "application/json","Content-Type":"application/json"}
        if path in (P.MODELGET,P.ALIASLIST) or post:h["anthropic-version"]="2023-06-01"
        if not public:h["Authorization"]="Bearer "+self.__key
        req=Request(P.ORIGIN+path,data=None if body is None else P.canon(body).encode(),method=method,headers=h)
        try:
            r=self.__opener.open(req,timeout=max(.05,min(30.,deadline-time.monotonic())))
        except HTTPError as e:raise P.Stop("HTTP_"+str(e.code))
        except (URLError,TimeoutError,OSError):raise P.Stop("WIRE_UNCERTAIN")
        require(r.geturl()==P.ORIGIN+path and getattr(r,"status",0)==200,"ORIGIN_STATUS")
        return r
    def get(self,path,*,deadline,cancelled):
        with self._open("GET",path,None,deadline,cancelled) as r:
            raw=r.read(8_388_609)
            require(len(raw)<=8_388_608,"METADATA_TOO_BIG")
        require(not cancelled() and time.monotonic()<deadline,"CANCEL_OR_DEADLINE")
        return P.parse(raw)
    def stream(self,payload,*,deadline,cancelled):
        start=time.monotonic()
        with self._open("POST","/v1/messages",payload,deadline,cancelled) as r:
            require("text/event-stream" in r.headers.get("Content-Type","").lower(),"NOT_SSE")
            def lines():
                while True:
                    require(not cancelled() and time.monotonic()<deadline,"CANCEL_OR_DEADLINE")
                    b=r.readline(8_388_609)
                    if not b:break
                    require(len(b)<=8_388_608,"SSE_LINE_TOO_BIG")
                    yield b
            d=P.parse_sse(lines(),payload["max_tokens"],start=start,evidence="PROVIDER_DECLARED")
        require(not cancelled() and time.monotonic()<deadline,"CANCEL_OR_DEADLINE")
        return d

class ProcessWire:
    """Live-capable wire with hard local worker deadline; no activation in DEV.
    Caller must supply trusted independent file pins, key FD, optional trusted CA path.
    """
    kind="live";wall_bound=True
    def __init__(self,*,key_fd:int,expected_key_sha256:str,verified_host_factory:bool=False,pins:dict,cafile:str|None=None):
        require(verified_host_factory is True,"LIVE_FACTORY_NOT_ADMITTED");root=Path(__file__).resolve().parent
        require(set(pins)=={"vultr_wire_worker.py","vultr_protocol.py","vultr_transport.py","bounded_worker.py"},"WORKER_PINS_REQUIRED")
        for n,h in pins.items():require(type(h) is str and hashlib.sha256((root/n).read_bytes()).hexdigest()==h,"WORKER_INTEGRITY")
        key_from_fd(key_fd,expected_key_sha256) # binding only; no retained parent plaintext
        self._fd=key_fd;self._key_hash=expected_key_sha256;self._cafile=cafile;self._root=root;self._pins=dict(pins)
    def _call(self,op,path,body,deadline,cancelled):
        import bounded_worker
        for n,h in self._pins.items():require(hashlib.sha256((self._root/n).read_bytes()).hexdigest()==h,"WORKER_INTEGRITY")
        return bounded_worker.run_child(self._root/"vultr_wire_worker.py",self._pins["vultr_wire_worker.py"],{"operation":op,"path":path,"body":body,"key_fd":self._fd,"key_sha256":self._key_hash,"deadline":deadline,"cafile":self._cafile},fds=(self._fd,),deadline=deadline,cancelled=cancelled)
    def get(self,path,*,deadline,cancelled):return self._call("GET",path,None,deadline,cancelled)
    def stream(self,payload,*,deadline,cancelled):return self._call("POST","/v1/messages",payload,deadline,cancelled)

@dataclass(frozen=True)
class Prepared:
    meta:dict
    body:dict
    tool_schemas:dict
    history_sha256:str|None
def _schema(s):
    # Narrow explicit supported schema profile: object, required string/integer/bool fields,
    # optional enums; no remote refs, arbitrary properties or recursive schemas.
    require(exact_keys(s,("type","properties","required","additionalProperties")) and s["type"]=="object" and s["additionalProperties"] is False,"TOOL_SCHEMA")
    props=s["properties"];req=s["required"]
    require(type(props) is dict and 0<len(props)<=12 and type(req) is list and all(type(k) is str for k in req) and len(req)==len(set(req)) and set(req)==set(props),"TOOL_SCHEMA")
    for k,v in props.items():
        require(type(k) is str and bool(SAFE_NAME.fullmatch(k)) and type(v) is dict and set(v)<=set(("type","enum","description")) and v.get("type") in ("string","integer","boolean"),"TOOL_SCHEMA")
        if "description" in v:require(nonempty(v["description"],512),"TOOL_SCHEMA")
        if "enum" in v:
            e=v["enum"];require(type(e) is list and 0<len(e)<=30 and all(_matches(x,v["type"]) for x in e),"TOOL_SCHEMA_ENUM")
    return copy.deepcopy(s)
def _matches(x,t):
    return (t=="string" and type(x) is str and len(x.encode())<=16384 and "\x00" not in x) or (t=="integer" and type(x) is int) or (t=="boolean" and type(x) is bool)
def _args(args,s):
    require(type(args) is dict and set(args)==set(s["required"]),"TOOL_ARGUMENT_FIELDS")
    for k,v in args.items():
        p=s["properties"][k];require(_matches(v,p["type"]),"TOOL_ARGUMENT_TYPE")
        if "enum" in p:require(any(type(v) is type(x) and v==x for x in p["enum"]),"TOOL_ARGUMENT_ENUM")
def _tools(t):
    require(type(t) is list and len(t)<=10,"TOOL_COUNT")
    by={}
    for d in t:
        require(exact_keys(d,("name","description","input_schema")) and type(d["name"]) is str and bool(SAFE_NAME.fullmatch(d["name"])) and d["name"] not in by and nonempty(d["description"],1024),"TOOL_DEFINITION")
        by[d["name"]]=_schema(d["input_schema"])
    return by
def prepare(request,deadline):
    required={"attempt_id","project","lease_generation","messages","max_tokens","effort","input_bound","egress_class","provider_account_scope"}
    optional={"tools","history_sha256"}
    require(type(request) is dict and required<=set(request)<=required|optional,"REQUEST_FIELDS")
    a=request["attempt_id"];pr=request["project"];g=request["lease_generation"];ac=request["provider_account_scope"]
    require(idok(a) and idok(pr) and type(g) is int and g>=0 and idok(ac),"ATTEMPT_IDENTITY")
    require(request["egress_class"] in ALLOWED_EGRESS,"EGRESS_DENIED")
    cap=request["max_tokens"];ib=request["input_bound"]
    require(type(cap) is int and 0<cap<=MAX_OUTPUT and type(ib) is int and 0<ib<=MAX_INPUT and cap+ib<=P.CTX,"TOKEN_BOUND")
    # 'high' is the only actually qualified effort in Dec24 suite. Other efforts prospective.
    require(request["effort"]=="high","EFFORT_NOT_QUALIFIED")
    require(type(deadline) in (float,int) and type(deadline) is not bool and math.isfinite(deadline) and deadline>=0,"DEADLINE")
    msgs=copy.deepcopy(request["messages"]);require(type(msgs) is list and 1<=len(msgs)<=64,"MESSAGES_BOUNDS")
    system=""
    if type(msgs[0]) is dict and msgs[0].get("role")=="system":
        require(exact_keys(msgs[0],("role","content")) and type(msgs[0]["content"]) is str,"SYSTEM_MESSAGE")
        system=msgs.pop(0)["content"]
    require(bool(msgs) and msgs[-1].get("role")=="user","ASSISTANT_PREFILL")
    by=_tools(request.get("tools",[]));seen_history=False
    for m in msgs:
        require(exact_keys(m,("role","content")) and m["role"] in ("user","assistant"),"MESSAGE_FIELDS")
        if type(m["content"]) is str:require(nonempty(m["content"]),"MESSAGE_CONTENT")
        else:
            require(bool(by) and type(m["content"]) is list and 1<=len(m["content"])<=64,"TOOL_HISTORY_SHAPE")
            seen_history=True
            # History can only be admitted if native authority binds exact prior assistant blocks,
            # tool results and IDs; transport checks shape and allowlisted tool arguments again.
            for b in m["content"]:
                require(type(b) is dict,"HISTORY_BLOCK")
                t=b.get("type")
                if m["role"]=="assistant":
                    if t=="thinking":require(exact_keys(b,("type","thinking","signature")) and type(b["thinking"]) is str and nonempty(b["signature"],65536),"HISTORY_THINKING_SIGNATURE")
                    elif t=="text":require(exact_keys(b,("type","text")) and type(b["text"]) is str,"HISTORY_TEXT")
                    elif t=="tool_use":
                        require(exact_keys(b,("type","id","name","input")) and idok(b["id"]) and b["name"] in by,"HISTORY_TOOL")
                        _args(b["input"],by[b["name"]])
                    else:raise P.Stop("HISTORY_BLOCK_FORBIDDEN")
                else:
                    require(exact_keys(b,("type","tool_use_id","content")) and t=="tool_result" and idok(b["tool_use_id"]) and nonempty(b["content"]),"HISTORY_TOOL_RESULT")
    h=request.get("history_sha256")
    if seen_history:require(type(h) is str and h==sha(msgs),"HISTORY_BINDING")
    else:require(h is None,"UNNEEDED_HISTORY")
    body={"model":ALIAS,"max_tokens":cap,"system":system,"messages":msgs,"stream":True,"thinking":{"type":"adaptive"},"output_config":{"effort":"high"},"temperature":1,"top_p":1}
    if by:body["tools"]=copy.deepcopy(request["tools"])
    size=len(P.canon(body).encode());require(size<=MAX_BODY and size+512<=ib,"LOCAL_INPUT_ESTIMATE_BOUND_NOT_PROVIDER_CAP")
    meta={"attempt_id":a,"project":pr,"lease_generation":g,"deadline_monotonic":float(deadline),"payload_sha256":sha(body),"route":ROUTE,"model_request":ALIAS,"input_bound":ib,"output_cap":cap,"money_micros":0,"egress_class":request["egress_class"],"provider_account_scope":ac,"tool_schemas_sha256":sha(by)}
    return Prepared(meta,body,by,h)
def normalize_usage(d):return P.parse(P.canon(d))
class _Metadata:
    def __init__(self,w,deadline,cancelled):self.w=w;self.deadline=deadline;self.cancelled=cancelled
    def get(self,path):
        d=self.w.get(path,deadline=self.deadline,cancelled=self.cancelled)
        return normalize_usage(d) if path==P.USAGE else d
def _validate_response(r,p):
    require(type(r) is dict and r.get("model") in (MODEL,ALIAS) and idok(r.get("id")),"RESPONSE_IDENTITY")
    require(type(r.get("content")) is list and r.get("finish") in ("tool_use","end_turn","max_tokens"),"RESPONSE_TERMINAL")
    inp=r.get("input_tokens");out=r.get("output_tokens");cached=r.get("cached_input_tokens")
    require(num(inp) and num(out) and 0<out<=p.meta["output_cap"] and inp<=p.meta["input_bound"] and num(cached) and cached<=inp and inp+out<=P.CTX,"ACTUAL_TOKEN_BOUNDS")
    calls=[];ids=set()
    for b in r["content"]:
        require(type(b) is dict and b.get("type") in ("text","thinking","tool_use"),"RESPONSE_BLOCK")
        if b["type"]=="tool_use":
            require(exact_keys(b,("type","id","name","input")) and idok(b["id"]) and b["id"] not in ids and b["name"] in p.tool_schemas,"PROVIDER_TOOL_DENIED")
            _args(b["input"],p.tool_schemas[b["name"]]);ids.add(b["id"]);calls.append({"id":b["id"],"name":b["name"],"args":copy.deepcopy(b["input"])})
        elif b["type"]=="thinking":
            require(exact_keys(b,("type","thinking","signature")) and type(b["thinking"]) is str and nonempty(b["signature"],65536),"THINKING_SIGNATURE")
        else:require(exact_keys(b,("type","text")) and type(b["text"]) is str,"TEXT_BLOCK")
    require((r["finish"]=="tool_use")==bool(calls),"TOOL_FINISH")
    for k in ("elapsed_s","ttft_s"):
        v=r.get(k);require(v is None or type(v) in (float,int,Decimal) and math.isfinite(v) and v>=0,"METRIC_INVALID")
    if r.get("elapsed_s") is not None and r.get("ttft_s") is not None:require(r["ttft_s"]<=r["elapsed_s"],"METRIC_INVALID")
    content="".join(b["text"] for b in r["content"] if b["type"]=="text")
    return content,calls
class PrivateToolHistory:
    """Opaque in-process capability, not JSON serializable and repr omits provider reasoning."""
    __slots__=("__message","sha256")
    def __init__(self,blocks):self.__message={"role":"assistant","content":copy.deepcopy(blocks)};self.sha256=sha(blocks)
    def __repr__(self):return "<PrivateToolHistory redacted>"
    def message_for_trusted_consumer(self):return copy.deepcopy(self.__message)
class Transport:
    """One request only, no queue or retries. Fully fake wire allowed for isolated DEV.
    Caller owns authority, payload classification, lease lifetime, billing control and any tools.
    """
    def __init__(self,authority:Authority,wire:Wire,*,clock=time.monotonic,sleep=time.sleep):
        self.authority=authority;self.wire=wire;self.clock=clock;self.sleep=sleep
        require(getattr(wire,"kind",None) in ("fixture","live"),"WIRE_KIND")
    def send(self,request:dict,*,deadline_monotonic:float,cancelled:Callable[[],bool])->dict:
        started=self.clock();claim=None;sent=False;settled=False
        def running():
            return not cancelled() and self.clock()<deadline_monotonic and (claim is None or self.authority.check(claim) is True)
        def stopcheck():require(running(),"CANCEL_OR_LEASE")
        try:
            p=prepare(request,deadline_monotonic);require(deadline_monotonic-started<=300.0,"NATIVE_LEASE_LIMIT");stopcheck()
            if self.wire.kind=="live":require(self.authority.live_permitted(p.meta) is True,"LIVE_NOT_ADMITTED");require(getattr(self.wire,"wall_bound",False) is True,"LIVE_WALL_BOUND_REQUIRED")
            claim=self.authority.begin(copy.deepcopy(p.meta))
            require(type(claim) is dict and idok(claim.get("claim_id")) and claim.get("attempt_id")==p.meta["attempt_id"] and claim.get("payload_sha256")==p.meta["payload_sha256"],"CLAIM_BINDING")
            stopcheck()
            if p.history_sha256:require(self.authority.history_permitted(claim,p.history_sha256) is True,"HISTORY_NOT_ADMITTED")
            md=_Metadata(self.wire,deadline_monotonic,lambda:not running())
            cat=P.prove_catalog(md);pre=P.get_usage(md)
            require(self.authority.bind_preflight(claim,{"catalog_sha256":sha(cat),"usage_pre_sha256":sha(pre),"canonical_model":MODEL,"expected_cost_usd":"0"}) is True,"BASELINE_OR_PREFLIGHT_DENIED")
            stopcheck()
            # mark_dispatch may have committed even if it raises; call boundary is uncertain.
            sent=True
            self.authority.mark_dispatch(claim,p.meta["payload_sha256"])
            stopcheck()
            r=self.wire.stream(copy.deepcopy(p.body),deadline=deadline_monotonic,cancelled=lambda:not running())
            content,calls=_validate_response(r,p)
            # Usage is account monthly aggregate, not proof actual invoice or provider SLA.
            post=None
            for i in range(9):
                stopcheck();post=P.get_usage(md)
                if P.reconcile(pre,post,r):break
                if i==8:raise P.Stop("USAGE_NOT_RECONCILED")
                rem=deadline_monotonic-self.clock();require(rem>0,"CANCEL_OR_LEASE");self.sleep(min(15.,rem))
            stopcheck()
            usage={"prompt_tokens":r["input_tokens"],"completion_tokens":r["output_tokens"],"total_tokens":r["input_tokens"]+r["output_tokens"],"cached_input_tokens":r["cached_input_tokens"],"reasoning_tokens":None}
            status="TOOL_REQUEST" if r["finish"]=="tool_use" else "TRUNCATED" if r["finish"]=="max_tokens" else "RECEIVED"
            evidence="provider_declared_exact_catalog_and_response" if self.wire.kind=="live" else "fixture_only"
            receipt={"schema":"jarvis.vultr.receipt.v1","attempt_id":p.meta["attempt_id"],"project":p.meta["project"],"lease_generation":p.meta["lease_generation"],"request_sha256":p.meta["payload_sha256"],"model_returned":r["model"],"model_evidence":evidence,"provider_request_id":r["id"],"route":ROUTE,"catalog_sha256":sha(cat),"response_sha256":sha(r),"usage_pre_sha256":sha(pre),"usage_post_sha256":sha(post),"usage":usage,"cache_creation_tokens_observed":r.get("cache_creation_input_tokens_observed"),"elapsed_s":float(r["elapsed_s"]) if r.get("elapsed_s") is not None else None,"ttft_s":float(r["ttft_s"]) if r.get("ttft_s") is not None else None,"wall_s":self.clock()-started,"reconciled":True,"expected_cost_usd":"0","actual_cost_usd":None,"billing_status":"CONTRACT_PRICE_ZERO_ACTUAL_INVOICE_PENDING","status":status,"finish":r["finish"],"tool_calls_sha256":sha(calls),"content_sha256":hashlib.sha256(content.encode()).hexdigest()}
            # Only private in-process caller may access native blocks for signed round trip.
            # Not persisted in receipt; not exported in normal text/readback.
            history=None
            if calls:
                history=PrivateToolHistory(r["content"])
                receipt["assistant_blocks_sha256"]=history.sha256
            self.authority.settle(claim,copy.deepcopy(receipt));settled=True
            identity={"model":r["model"],"model_evidence":evidence,"provider":"vultr","route":ROUTE,"request_id":r["id"],"raw_receipt_sha256":sha(receipt)}
            return {"content":content,"identity":identity,"usage":usage,"receipt":receipt,"status":status,"tool_calls":calls,"private_tool_history":history}
        except Exception as e:
            code=str(e) if isinstance(e,P.Stop) else "INTERNAL_FAILURE"
            if claim is not None and not settled:
                try:
                    if sent:self.authority.unknown(claim,code)
                    else:self.authority.abort(claim,code)
                except Exception:
                    # Caller must regard inability to record terminal state as unknown.
                    raise TransportError("NATIVE_TERMINAL_RECORD_FAILED","UNKNOWN") from None
            raise TransportError(code,"UNKNOWN" if sent else "PRE_DISPATCH_REFUSED") from None
