"""Compile only, never execute a host envelope. Local peer/verdict tests."""
import ast, hashlib, json, os, sys, threading, textwrap, types
from pathlib import Path
PIN="f37651142814edb7f187065c40efac4d2e9fe9fc"
PINS=((1356,0x763c1ca1),(1732,0xd37dcf9d),(3427,0xa6cdbecd),(824,0x87752905))
def need(ok,label):
    if not ok: raise RuntimeError(label)
def blob(raw): return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def fnv(s):
    h=2166136261
    raw=s.encode('utf-16-le')
    for i in range(0,len(raw),2):h=((h^int.from_bytes(raw[i:i+2],'little'))*16777619)&0xffffffff
    return h
p=Path(sys.argv[1])
if p.is_dir():
    pieces=[(p/(n+'.py')).read_text() for n in 'abcd']
    print('FULL_ENVELOPE_NOT_COMPILED_EXCERPTS_ONLY',flush=True)
else:
    raw=p.read_bytes();need(blob(raw)==PIN,'ENVELOPE_PIN');compile(raw,str(p),'exec')
    lines=raw.decode().splitlines();probe=ast.literal_eval(lines[0][6:]);guard=ast.literal_eval(lines[1][6:])
    compile(probe,'embedded-probe','exec');compile(guard,'embedded-guard','exec')
    def cut(a,b):return probe[probe.index(a):probe.index(b)]
    pieces=[cut('def apply_claim_patch(raw):','raw_anchor='),cut('def choose_closure_reply(','class Peer('),cut('                peer.release.set()\n                need(peer.raw_refused','                end=time.monotonic()+35'),cut('    need(all(report[k] is True for k in ("strict_authority_dev","raw_completion_refused"','if __name__=="__main__":main()')]
    print('PASS_FULL_ENVELOPE_PROBE_GUARD_COMPILE_ONLY',flush=True)
for i,(s,pin) in enumerate(zip(pieces,PINS)):
    need((len(s),fnv(s))==pin,'EXCERPT_PIN_'+str(i));print('PIN',i,len(s),hex(fnv(s)),hashlib.sha256(s.encode()).hexdigest(),flush=True)
a,b,c,d=pieces
compile(a,'patch-helper','exec');compile(b,'peer-helper','exec')
compile('def controller():\n'+textwrap.indent(textwrap.dedent(c),'    '),'controller-block','exec')
g={'need':need,'json':json};exec(compile(b,'peer-helper','exec'),g)
exec(compile('def verdict(report):\n'+d,'verdict','exec'),g)
reply,stream,verdict=[g[n] for n in ('choose_closure_reply','closure_stream','verdict')]
def rejected(fn):
    try:fn()
    except (RuntimeError,ValueError):return
    raise AssertionError('unexpected acceptance')
def server():return types.SimpleNamespace(raw_sent=False,raw_refused=threading.Event(),finish_release=threading.Event(),closure_lock=threading.Lock())
s=server(); offered={'messages':[],'tools':[{'function':{'name':'kanban_complete'}}]}
raw,reason=reply(s,offered);need(reason=='tool_calls' and s.raw_sent and not s.raw_refused.is_set(),'raw')
frames=stream(raw,reason).decode().split('\n\n');need(json.loads(frames[0][6:])['choices'][0]['delta']['tool_calls'][0]['id']=='call_m03_raw_fixture' and json.loads(frames[1][6:])['choices'][0]['finish_reason']=='tool_calls' and frames[2]=='data: [DONE]','stream')
print('PASS_SCRIPTED_RAW_TOOL_CALL_AND_STREAM',flush=True)
m={'role':'tool','tool_call_id':'call_m03_raw_fixture','content':'{"error":"M03_CONTROLLER_REQUIRED"}'}
rejected(lambda:reply(server(),{'messages':[m]}));rejected(lambda:reply(s,{'messages':[m,m]}));rejected(lambda:reply(s,{'messages':[m|{'content':'{"error":"other"}'}]}));need(not s.raw_refused.is_set(),'forgery')
reply(s,{'messages':[m|{'role':'assistant'}]});reply(s,{'messages':[m|{'tool_call_id':'other'}]});need(not s.raw_refused.is_set(),'foreign receipt')
print('PASS_FOREIGN_WRONG_ROLE_DUPLICATE_AND_WRONG_ERROR_REFUSED',flush=True)
out=[];t=threading.Thread(target=lambda:out.append(reply(s,{'messages':[m]})));t.start();need(s.raw_refused.wait(2) and t.is_alive() and not out,'hold');s.finish_release.set();t.join(2);need(not t.is_alive() and len(out)==1 and out[0][1]=='stop','release');need(reply(s,{'messages':[m]})[1]=='stop','repeated observation')
print('PASS_REAL_THREAD_WAIT_RELEASE_ONCE',flush=True)
common={'strict_authority_dev':True,'raw_completion_refused':True,'stale_refused':True,'peer_reached':True}
nom=common|{'closure_mode':'nominal','synthetic_transport_ok':True,'board_reconciled':True,'controlled_close':True,'duplicate_refused':True,'completion_events':1}
stop=common|{'closure_mode':'stop','synthetic_transport_ok':False,'terminal_client_exit':1,'controlled_close':False,'stop_refused':True,'completion_events':0}
# These are verdict fixtures, not a native execution.
labels=[];g['print']=lambda *args,**kwargs:labels.append(args[0])
verdict(nom);rejected(lambda:verdict(nom|{'synthetic_transport_ok':False}));verdict(stop);rejected(lambda:verdict(stop|{'completion_events':1}));rejected(lambda:verdict(stop|{'stop_refused':False}))
need(labels==['PASS_SCOPE_M03_CONTROLLED_NATIVE_CLOSURE_SYNTHETIC_DEV_ONLY','PASS_SCOPE_M03_OBSERVED_STOP_CLOSURE_REFUSAL_DEV_ONLY'],'verdict labels')
print('PASS_VERDICT_FIXTURE_NOMINAL_AND_STOP_NONZERO_EXIT',flush=True)
print('PASS_SCOPE_M03_R4_DELTA_EXCERPTS_ONLY',os.getpid(),flush=True)
