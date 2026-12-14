"""M04 DEV final-pin composition: local GET -> receipts -> one observed mock POST.
Reuse only fixture helpers from the prior in-flight test, not its assertions/run.
No SDK, model, real admission, PAT, host, network or mission.
"""
import ast
import base64
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing, ExitStack
from pathlib import Path
from unittest.mock import patch

import psutil

ROOT=Path(__file__).resolve().parent
PINS={
    'jarvis/core.py':'76fe599561f0851e8a6d5b000351993bc285b878',
    'jarvis/model.py':'1f5a3400e000b6f82f0b2fe34ac5795327ada287',
    'jarvis/memory.py':'2d42abdd3ebac3e59a817337751dfb36531f7a57',
    'jarvis/hermes_document.py':'74d914a9a3125c47a93474c9669c4edb102737c4',
    'jarvis/github_document.py':'d1996d6c76e9366dd77b43d192ac7f2497d992ca',
    'jarvis/m04_controller.py':'0ba9a83d3bdc655f5b3603d786f6dd0321d448a6',
    'native_bound_read_guard_v2_dev.py':'12f113cfd7aa3d6e563eb3f501aa8be093c040c9',
    'owner_receipt_read_dev.py':'4cc354e13887c030813426251b69c5158afa4e80',
    'native_admissions.sql':'24fc7ecb94ed238ce9f4f8662084f736e009555a',
    'm04_observed_projection.py':'c5054c6f9e2048b4387854b7a1f8b8bce423cd7f',
    'm04_observed_page_coverage.py':'cd78e6fa0250172d90ce626ea52a37f2189ac063',
    'exchange_capture.py':'497adf4b73ad20d3642852bb8eac51aceecca74b',
    'test_m04_owner_receipt_inflight.py':'a4b3690b174bfbe700e7c1a0d57e92adaae91406',
}

def oid(kind,data):
    return hashlib.sha1(f'{kind} {len(data)}\0'.encode()+data).hexdigest()

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def wire(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)

assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
assert (ROOT/'jarvis/__init__.py').read_bytes()==b''
for path,pin in PINS.items():
    raw=(ROOT/path).read_bytes()
    assert oid('blob',raw)==pin,path
    if path.endswith('.py'): compile(raw,path,'exec')
print('PINS_VERIFIED',len(PINS),flush=True)
sys.path.insert(0,str(ROOT))
import httpx
from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis.m04_controller import guarded_document_controller
from jarvis.hermes_document import TOOL_NAME, _checked_projection
from native_bound_read_guard_v2_dev import BoundAuthority, strict_bound_read
from owner_receipt_read_dev import bind_owner_receipt
from exchange_capture import observe_one_http_exchange
from m04_observed_page_coverage import observed_page_coverage

# Execute only the named, byte-pinned prior fixture function definitions.
helpers={'start_ticks','fingerprint','birth','live','shutdown','fixture_admission','fixture_get'}
prior=ast.parse((ROOT/'test_m04_owner_receipt_inflight.py').read_text())
selected=[n for n in prior.body if isinstance(n,ast.FunctionDef) and n.name in helpers]
assert {n.name for n in selected}==helpers and len(selected)==len(helpers)
exec(compile(ast.Module(body=selected,type_ignores=[]),'pinned_fixture_helpers','exec'),globals())


def multi_fixture(root):
    exe,_,_,_=fixture_get(root)
    sources={'long.md':b'a'*16383+'€'.encode()+b'\nTAIL', 'short.md':b'Independent fixture\n'}
    blobs={name:oid('blob',raw) for name,raw in sources.items()}
    tree_raw=b''.join(b'100644 '+name.encode()+b'\0'+bytes.fromhex(blobs[name]) for name in sorted(sources))
    tree=oid('tree',tree_raw)
    commit=oid('commit',('tree '+tree+'\n\nfixture\n').encode())
    prefix='repos/fixture/local/git/'
    replies={prefix+'ref/heads/main':{'ref':'refs/heads/main','object':{'type':'commit','sha':commit}},
             prefix+'commits/'+commit:{'sha':commit,'tree':{'sha':tree}},
             prefix+'trees/'+tree:{'sha':tree,'truncated':False,'tree':[
                 {'path':name,'mode':'100644','type':'blob','sha':blobs[name],'size':len(raw)}
                 for name,raw in sources.items()]}}
    for name,raw in sources.items():
        replies[prefix+'blobs/'+blobs[name]]={'sha':blobs[name],'size':len(raw),'encoding':'base64','content':base64.b64encode(raw).decode()}
    (root/'replies.json').write_text(json.dumps(replies))
    return exe,DocumentGrant('fixture',commit,tuple(blobs.items())),sources


class FinalChain(unittest.TestCase):
    def test_exact_final_transport_to_observed_coverage(self):
        children,spawned=[],[]
        with tempfile.TemporaryDirectory(prefix='m04-final-chain-fixture-') as name, ExitStack() as cleanup:
            root=Path(name).resolve()
            for _ in range(3):
                p=subprocess.Popen([sys.executable,'-I','-B','-c','import time; time.sleep(60)'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                children.append(p); cleanup.callback(shutdown,p)
            a,receipt,board,odb=fixture_admission(root,children)
            board_bytes,owner_bytes=board.read_bytes(),odb.read_bytes()
            deadline=time.monotonic()+30
            def gate():
                return (time.monotonic()<deadline and strict_bound_read(a,fingerprint=fingerprint,
                    process_alive=live,stop_clear=lambda: True,reconciled=lambda: True,
                    owner_receipt_matches=receipt) and time.monotonic()<deadline)
            self.assertTrue(gate())
            exe,grant,sources=multi_fixture(root)
            home=root/'home'; home.mkdir(mode=0o700); (home/'gh').mkdir(mode=0o700)
            real_popen=subprocess.Popen
            def tracked(*args,**kwargs):
                p=real_popen(*args,**kwargs); spawned.append(p); cleanup.callback(shutdown,p); return p
            def calls():
                return [json.loads(line) for line in (root/'calls.jsonl').read_text().splitlines()]
            exchange=('synthetic','run','attempt','scope','transition')
            rows=[]; groups={name:[] for name in sources}
            with patch('jarvis.github_document.subprocess.Popen',side_effect=tracked):
                with guarded_document_controller(repo='fixture/local',grant=grant,gh=str(exe),home=str(home),
                      token='synthetic-only',max_calls=16,wall_seconds=25,timeout=10,is_running=gate) as (read,running):
                    for i,(path,index) in enumerate([('long.md',1),('short.md',0),('long.md',0)]):
                        args=dict(path=path,commit=grant.commit,index=index)
                        row=read(grant,args)
                        self.assertEqual(row['source_sha256'],digest(sources[path]))
                        self.assertEqual(row['segment_count'],2 if path=='long.md' else 1)
                        payload=_checked_projection(grant,args,row).encode()
                        item=dict(args=args,call_id='fixture-'+str(i),receipt=payload,receipt_sha256=digest(payload),
                                  receipt_exchange=exchange,provenance_confirmed=True)
                        rows.append(item); groups[path].append(item)
                    self.assertTrue(running())
                    actual=calls()
                    self.assertEqual(len(actual),13)
                    self.assertEqual(len(spawned),13)
                    self.assertEqual(sum('/trees/' in x['endpoint'] for x in actual),1)
                    self.assertEqual(sum('/blobs/' in x['endpoint'] for x in actual),3)
                    self.assertEqual(sum('/commits/' in x['endpoint'] for x in actual),3)
                    self.assertEqual(sum(x['endpoint'].endswith('/ref/heads/main') for x in actual),6)
                    self.assertTrue(all(p.poll()==0 and p.stdout.closed for p in spawned))
                    print('FINAL_TRANSPORT_GETS=13 TREE=1 BLOB=3 COMMIT=3 HEAD=6',flush=True)
                    messages=[{'role':'user','content':'fixture'},
                              {'role':'assistant','tool_calls':[
                                  {'id':r['call_id'],'type':'function','function':{'name':TOOL_NAME,'arguments':wire(r['args'])}}
                                  for r in rows]},
                              *[{'role':'tool','tool_call_id':r['call_id'],'content':r['receipt'].decode()} for r in rows]]
                    url='http://127.0.0.1:8080/v1/chat/completions'
                    observed=[]
                    def handle(request):
                        observed.append((exchange,digest(request.content)))
                        return httpx.Response(200,json={'fixture':True})
                    with httpx.Client(transport=httpx.MockTransport(handle),trust_env=False) as http:
                        hooks={k:list(v) for k,v in http.event_hooks.items()}
                        with observe_one_http_exchange(http,endpoint=url,dedicated=True) as observation:
                            response=http.post(url,json={'model':'fixture','stream':False,'messages':messages})
                            self.assertEqual(response.status_code,200)
                        capture=observation.take()
                        self.assertEqual(http.event_hooks,hooks)
                        self.assertFalse(http.is_closed)
                        self.assertEqual(capture['status'],'OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE')
                        self.assertEqual(len(observed),1)
                        body=capture['body']; observed_exchange,body_pin=observed[0]
                        self.assertEqual(capture['body_sha256'],body_pin)
                        opts=dict(grant=grant,body=body,body_sha256=body_pin,expected_exchange=exchange,
                                  body_exchange=observed_exchange,body_provenance_confirmed=True)
                        for path,raw in sources.items():
                            verdict=observed_page_coverage(**opts,path=path,receipts=groups[path])
                            self.assertEqual(verdict,{'status':'COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH',
                                'page_count':2 if path=='long.md' else 1,'source_bytes':len(raw),
                                'source_blob':oid('blob',raw),'delivery':'UNKNOWN','interpretation':'UNKNOWN',
                                'authority_granted':False})
                        self.assertEqual(len(calls()),13)
                        self.assertEqual(len(observed),1)
                        print('ONE_MOCK_POST TWO_PATHS THREE_PAGES EXACT_BLOB_COVERAGE BODY_BYTES='+str(len(body)),flush=True)
                        del capture,opts,body
                    self.assertTrue(running())
                    self.assertEqual(board.read_bytes(),board_bytes)
                    self.assertEqual(odb.read_bytes(),owner_bytes)
                    self.assertEqual(list((home/'gh').iterdir()),[])
                self.assertFalse(running())
            self.assertTrue(all(p.poll()==0 and p.stdout.closed for p in spawned))
        self.assertFalse(root.exists())
        self.assertTrue(all(p.poll() is not None for p in children))
        print('REAPED_GETS=13 AUTHORITY_CHILDREN=3 SCRATCH_REMOVED delivery=UNKNOWN interpretation=UNKNOWN',flush=True)

if __name__=='__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'HTTPX',httpx.__version__,'SQLITE',sqlite3.sqlite_version,flush=True)
    unittest.main(verbosity=2)
