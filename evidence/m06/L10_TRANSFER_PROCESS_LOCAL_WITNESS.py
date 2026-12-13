#!/usr/bin/env python3
"""M06 local process-boundary DEV, reuses pinned exact-slice witness.
No network, native dispatch, real project, external action or credential.
Controller owns the grant; worker receives synthetic bytes only.
"""
import base64
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import resource
import subprocess
import sys
import time
import os

HERE=Path(__file__).resolve().parent
PIN='39d4b21b3931c1a7261249696f5a205948f632a6'
SOURCE=HERE/'witness.py'
if not SOURCE.is_file():
    SOURCE=HERE/'L10_TRANSFER_LOCAL_EXTRACT_WITNESS.py'
raw=SOURCE.read_bytes()
assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==PIN
spec=importlib.util.spec_from_file_location('m06_exact_extract',SOURCE)
x=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=x
spec.loader.exec_module(x)


def grant_for(raw):
    oid=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    return x.DocumentGrant('synthetic-a','a'*40,(('receipt.md',oid),))


def worker(mode):
    data=sys.stdin.buffer.read(200001)
    assert len(data)<=200000
    obj=json.loads(data)
    assert set(obj)=={'raw','blob'}
    raw=base64.b64decode(obj['raw'],validate=True)
    assert len(raw)<=100000
    grant=grant_for(raw)
    assert dict(grant.sources)['receipt.md']==obj['blob']
    doc=x.pinned_document_from_bytes(grant,'receipt.md',obj['blob'],raw)
    pages=[x.document_page(doc,i) for i in range(len(doc.segments))]
    if mode=='disconnect':
        sys.stdout.write('{"pages":');sys.stdout.flush()
        os._exit(17)
    if mode=='partial':
        pages.pop()
    elif mode=='forged':
        pages[-1]['text']=pages[-1]['text'].replace('not archive','YES archive')
        pages[-1]['segment_sha256']=hashlib.sha256(pages[-1]['text'].encode()).hexdigest()
        joined=''.join(p['text'] for p in pages).encode()
        for p in pages:
            p['source_sha256']=hashlib.sha256(joined).hexdigest()
    print(json.dumps({'pid':os.getpid(),'rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'pages':pages},ensure_ascii=False,separators=(',',':')))
    return 0


def main():
    assert sys.platform=='linux' and sys.flags.isolated and __debug__
    quote='archive transfer accepted'
    data=('fixture filler\n'*3000+'DECISION: not '+quote+'\n').encode()
    grant=grant_for(data)
    req=json.dumps({'raw':base64.b64encode(data).decode(),'blob':dict(grant.sources)['receipt.md']}).encode()
    def guard(g,path): return g==grant and path=='receipt.md'
    def run(mode):
        start=time.monotonic()
        p=subprocess.run([sys.executable,'-I','-B',__file__,'--worker',mode],input=req,capture_output=True,timeout=10)
        return p,round(time.monotonic()-start,5)
    def receive(p):
        if p.returncode!=0 or len(p.stdout)>250000:
            raise x.Refusal('WORKER_RESULT_UNAVAILABLE')
        record=json.loads(p.stdout)
        result=x.inspect_transferred_receipt(grant,'receipt.md',quote,record['pages'],guard)
        return record,result
    p,dt=run('full');record,result=receive(p)
    assert record['pid']!=os.getpid() and len(record['pages'])>=3
    assert result['context']=='DECISION: not '+quote and result['claim_status']=='UNKNOWN' and result['authority_granted'] is False
    print('PROCESS_FULL PASS', 'pid',record['pid'],'request_bytes',len(req),'response_bytes',len(p.stdout),'pages',len(record['pages']),'rss_kib',record['rss_kib'],'wall_s',dt,flush=True)
    for mode,expected in [('partial','DOCUMENT_COVERAGE_COUNT'),('forged','DOCUMENT_COVERAGE_IDENTITY'),('disconnect','WORKER_RESULT_UNAVAILABLE')]:
        p,_=run(mode)
        try:receive(p)
        except x.Refusal as e:
            assert str(e)==expected,(mode,str(e)); print('PROCESS',mode,'REFUSED',str(e),'child_exit',p.returncode,flush=True)
        else:raise AssertionError(mode+' accepted')
    p,dt=run('full');again,again_result=receive(p)
    assert again['pid']!=record['pid'] and again['pages']==record['pages'] and again_result==result
    print('PROCESS_FRESH_RETRY PASS','pid',again['pid'],'rss_kib',again['rss_kib'],'wall_s',dt,flush=True)
    print('PASS_SCOPE_M06_TRANSFER_PROCESS_LOCAL=5/5',flush=True)
    print('CONTROLLER_PID',os.getpid(),'PYTHON',sys.version.split()[0],'RSS_KIB',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
    print('REAL_NETWORK=NOT_EXECUTED NATIVE_DISPATCH=NOT_EXECUTED MODEL=NOT_EXECUTED AUTHORITY_GRANTED=FALSE',flush=True)


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--worker':
        raise SystemExit(worker(sys.argv[2]))
    assert len(sys.argv)==1
    main()
