"""Pure protocol extraction from qualification SHA3ba8f61..., no live transport/state.
Terminal max_tokens with complete usage is explicit truncation, not success.
"""

import json, hashlib, re, time, copy

from decimal import Decimal

from datetime import datetime, timezone

from urllib.parse import quote

ORIGIN="https://api.vultrinference.com"

CANON="deepseek-v4.1-flash-1214:free"

ALIAS="vultr/claude-code/"+CANON

MODELGET="/v1/models/"+quote(ALIAS,safe="")

CATALOG="/v1/models?format=openrouter"

DETAIL="/v1/models/"+quote(CANON,safe="")

ALIASLIST="/v1/models?limit=1000"

USAGE="/v1/usage"

CTX=1048576

class Stop(Exception):pass

def need(ok,why):
    if not ok:raise Stop(why)

def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),default=str)

def sha(v):return hashlib.sha256(canon(v).encode()).hexdigest()

def parse(s):
    def pairs(xs):
        a={}
        for k,v in xs:need(k not in a,"DUP_JSON");a[k]=v
        return a
    def bad(_):raise Stop("NONFINITE")
    try:d=json.loads(s,object_pairs_hook=pairs,parse_constant=bad,parse_float=Decimal)
    except (ValueError,TypeError):raise Stop("BAD_JSON")
    need(isinstance(d,dict),"JSON_OBJECT");return d

def integer(x):return type(x) is int and x>=0

def num(x):
    need(type(x) in (str,int,float,Decimal),"NUM_UNKNOWN")
    try:v=Decimal(str(x))
    except Exception:raise Stop("NUM_INVALID")
    need(v.is_finite() and v>=0,"NUM_NEGATIVE");return v

def parse_sse(lines,cap,start=None,evidence="MOCK_ONLY"):
    need(type(cap) is int and 0<cap<=120000,"BAD_CAP")
    start=time.monotonic() if start is None else start
    ev=None;ds=[];size=0;message=None;blocks={};closed=set();partial={};reason=None;out=None;done=False;ttft=None
    def handle(raw,name):
        nonlocal message,reason,out,done,ttft
        need(not done,"AFTER_MESSAGE_STOP")
        d=parse(raw);ty=d.get("type");need(name in (None,ty),"EVENT_TYPE")
        if ty=="ping":return
        need(ty!="error","STREAM_ERROR")
        if ty=="message_start":
            need(message is None,"DUP_MESSAGE_START")
            message=d.get("message");need(isinstance(message,dict) and message.get("role")=="assistant" and message.get("model") in (CANON,ALIAS),"MODEL_MISMATCH")
            need(isinstance(message.get("id"),str) and message["id"],"ID_MISSING")
            need(message.get("content",[])==[],"START_CONTENT")
            return
        need(message is not None,"NO_MESSAGE_START")
        if ty=="content_block_start":
            need(reason is None,"AFTER_FINISH")
            i=d.get("index");b=d.get("content_block")
            need(integer(i) and i not in blocks and isinstance(b,dict) and b.get("type") in ("text","thinking","tool_use"),"BLOCK_START")
            blocks[i]=copy.deepcopy(b);partial[i]=""
        elif ty=="content_block_delta":
            need(reason is None,"AFTER_FINISH")
            i=d.get("index");delta=d.get("delta",{});need(integer(i) and i in blocks and i not in closed and isinstance(delta,dict),"DELTA_ORDER")
            b=blocks[i];kind=delta.get("type")
            mapping={("text","text_delta"):"text",("thinking","thinking_delta"):"thinking",("thinking","signature_delta"):"signature"}
            if b["type"]=="tool_use" and kind=="input_json_delta":
                val=delta.get("partial_json");need(isinstance(val,str),"TOOL_FRAGMENT");partial[i]+=val
                if val and ttft is None:ttft=time.monotonic()-start
            elif (b["type"],kind) in mapping:
                k=mapping[(b["type"],kind)];v=delta.get(k);need(isinstance(v,str),"TEXT_DELTA")
                b[k]=b.get(k,"")+v
                if k!="signature" and v and ttft is None:ttft=time.monotonic()-start
            else:raise Stop("DELTA_KIND")
        elif ty=="content_block_stop":
            need(reason is None,"AFTER_FINISH")
            i=d.get("index");need(integer(i) and i in blocks and i not in closed,"BLOCK_STOP")
            b=blocks[i]
            if b["type"]=="tool_use":
                if partial[i]:
                    need(b.get("input",{})=={},"TOOL_DOUBLE_INPUT")
                    b["input"]=parse(partial[i])
                need(isinstance(b.get("input"),dict) and isinstance(b.get("id"),str) and b["id"] and isinstance(b.get("name"),str) and b["name"],"TOOL_INCOMPLETE")
            if b["type"]=="thinking":
                need(isinstance(b.get("thinking"),str) and isinstance(b.get("signature"),str) and b["signature"],"SIGNED_THINKING_MISSING")
            if b["type"]=="text":need(isinstance(b.get("text"),str),"TEXT_BLOCK")
            closed.add(i)
        elif ty=="message_delta":
            need(reason is None and len(blocks)==len(closed),"FINISH_ORDER")
            reason=d.get("delta",{}).get("stop_reason");out=d.get("usage",{}).get("output_tokens")
            need(reason in ("end_turn","tool_use","max_tokens") and integer(out),"TRUNCATED_OR_USAGE")
        elif ty=="message_stop":
            need(reason is not None and len(blocks)==len(closed),"STOP_ORDER");done=True
        else:raise Stop("EVENT_UNSUPPORTED")
    for line in lines:
        if isinstance(line,bytes):
            size+=len(line);need(size<=8_388_608,"STREAM_SIZE")
            try:line=line.decode("utf-8")
            except UnicodeError:raise Stop("UTF8")
        else:need(isinstance(line,str),"LINE");size+=len(line.encode());need(size<=8_388_608,"STREAM_SIZE")
        line=line.rstrip("\r\n")
        if not line:
            if ds:handle("\n".join(ds),ev)
            ds=[];ev=None
        elif line.startswith("event:"):ev=line[6:].strip()
        elif line.startswith("data:"):ds.append(line[5:].lstrip(" "))
        elif not line.startswith(":"):raise Stop("SSE_FIELD")
    if ds:handle("\n".join(ds),ev)
    need(done and message and reason and sorted(blocks)==list(range(len(blocks))),"INCOMPLETE")
    u=message.get("usage",{});fresh=u.get("input_tokens");cache=u.get("cache_read_input_tokens");created=u.get("cache_creation_input_tokens")
    need(integer(fresh) and integer(cache) and ("cache_creation_input_tokens" not in u or type(created) is int and created == 0) and integer(out) and 0<out<=cap and fresh+cache+out<=CTX,"TOKEN_BOUNDS")
    content=[blocks[i] for i in sorted(blocks)]
    calls=[x for x in content if x["type"]=="tool_use"]
    need((reason=="tool_use")==bool(calls) and len({x["id"] for x in calls})==len(calls),"TOOL_FINISH_IDS")
    return {"id":message["id"],"model":message["model"],"model_evidence":evidence,"content":content,"finish":reason,"input_tokens":fresh+cache,"cached_input_tokens":cache,"cache_creation_input_tokens_observed":created,"output_tokens":out,"ttft_s":ttft,"elapsed_s":time.monotonic()-start}

def prove_catalog(w):
    lst=w.get(ALIASLIST);need(lst.get("has_more") is False and len([m for m in lst.get("data",[]) if m.get("id")==ALIAS])==1,"ALIAS_CATALOG_NOT_COMPLETE")
    a=w.get(MODELGET);need(a.get("id")==ALIAS,"PREFIX_NOT_LISTED")
    detail=w.get(DETAIL);need(detail.get("id")==CANON and detail.get("quantization")=="mxfp4" and detail.get("datacenters")==[{"country_code":"US","region":"atl"}] and detail.get("hugging_face_id")=="deepseek-ai/DeepSeek-V4.1-Flash-1214","PHYSICAL_ROUTE_CHANGED")
    ins=[x for x in detail.get("input_modalities",[]) if x.get("type")=="text"];outs=[x for x in detail.get("output_modalities",[]) if x.get("type")=="text"]
    need(len(ins)==1 and ins[0].get("supported_inputs",{}).get("max_context_length",{}).get("value")==CTX and len(outs)==1 and outs[0].get("streaming") is True and outs[0].get("max_length",{}).get("value")==CTX and "high" in outs[0].get("supported_parameters",{}).get("reasoning_effort",{}).get("values",[]),"DETAIL_CAPS_CHANGED")
    c=w.get(CATALOG);ms=[m for m in c.get("data",[]) if m.get("id")==CANON];need(len(ms)==1,"FREE_ID_NOT_UNIQUE")
    m=ms[0];p=m.get("pricing");need(isinstance(p,dict) and "prompt" in p and "completion" in p,"PRICE_FIELDS_MISSING")
    need(all(num(v)==0 for v in p.values()),"NONZERO_PRICE")
    # At minimum canonical, model capability and route must remain public. Missing metadata => stop.
    need(m.get("context_length")==CTX and m.get("top_provider",{}).get("context_length")==CTX and m.get("top_provider",{}).get("max_completion_tokens")==CTX,"CONTEXT_UNPROVEN")
    need(m.get("requires_funding") is False and m.get("hugging_face_id")=="deepseek-ai/DeepSeek-V4.1-Flash-1214","CATALOG_IDENTITY_OR_FUNDING")
    need("high" in m.get("reasoning",{}).get("supported_efforts",[]) and m.get("reasoning",{}).get("supports_max_tokens") is True,"REASONING_NOT_DECLARED")
    r=m.get("rate_limits");need(isinstance(r,dict) and r.get("text",{}).get("requests_per_minute")==30 and r.get("text",{}).get("concurrent_requests")==4,"RATE_LIMIT_CHANGED")
    # Rate-limit schema can vary. We run one call; missing limits still proof gap rather than assuming throughput.
    return {"alias":ALIAS,"canonical":CANON,"price":p,"context":CTX,"rate_limits":r}

USAGE_FIELDS=frozenset({"chat","chat_input","chat_usage","image","image_sm","tts","tts_sm"})
def validate_usage(u):
    # Exact schema documented by provider, no missing/unknown auxiliary zero.
    need(type(u) is dict and set(u)==USAGE_FIELDS and type(u["chat_usage"]) is list,"USAGE_SCHEMA_UNKNOWN")
    need(all(integer(u[k]) for k in ("chat","chat_input","tts","tts_sm")),"USAGE_INTEGER_COUNTERS")
    for k in ("image","image_sm"):num(u[k])
    seen=set()
    for x in u["chat_usage"]:
        need(type(x) is dict and set(x)=={"model","input_tokens","output_tokens"} and type(x["model"]) is str and x["model"] not in seen and integer(x["input_tokens"]) and integer(x["output_tokens"]),"USAGE_FORMAT");seen.add(x["model"])
    return u

def get_usage(w):
    u=w.get(USAGE).get("usage",{}).get("current_month")
    return {"month":datetime.now(timezone.utc).strftime("%Y-%m"),"usage":validate_usage(u)}

def reconcile(a,b,r):
    need(a["month"]==b["month"],"MONTH_BOUNDARY")
    x=validate_usage(a["usage"]);y=validate_usage(b["usage"])
    for k in USAGE_FIELDS-{"chat_usage"}:need(x[k]==y[k],"AUX_USAGE_CHANGED")
    def by(v):return {z["model"]:(z["input_tokens"],z["output_tokens"]) for z in v["chat_usage"]}
    ax,byy=by(x),by(y);changed=[]
    for m in set(ax)|set(byy):
        p=ax.get(m,(0,0));q=byy.get(m,(0,0));d=(q[0]-p[0],q[1]-p[1]);need(min(d)>=0,"USAGE_NEGATIVE")
        if d!=(0,0):changed.append((m,d))
    if not changed:return False
    need(len(changed)==1 and changed[0][0] in (CANON,ALIAS) and changed[0][1]==(r["input_tokens"],r["output_tokens"]),"UNRECONCILED_USAGE")
    return True

def text_answer(r):return "".join(b["text"] for b in r["content"] if b["type"]=="text")
