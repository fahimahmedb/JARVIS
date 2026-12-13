"""One-off materialization of the already demonstrated R3c synthetic document projection for M05. No transport or admission."""
import base64,hashlib,json,os,re,sys
from dataclasses import dataclass
from pathlib import Path
root=Path(__file__).parent
MAX_BYTES=1024*1024
SAFE_NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
def digest(data:bytes)->str:
    return hashlib.sha256(data).hexdigest()
class Refusal(RuntimeError):
    pass
def gitobj(kind, raw):
    return hashlib.sha1(kind.encode()+b" "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def fnv(raw):
    h=2166136261
    for b in raw:h=((h^b)*16777619)&0xffffffff
    return f'{h:08x}'
assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
print('M04_EXPORT_PID',os.getpid(),sys.version.split()[0], 'EXPORT_SCRIPT',gitobj('blob',Path(__file__).read_bytes()),flush=True)
for name,size,pin in [('memory_excerpt.py',8601,'9d491cc14050b506a24eaeb7967b3611a16dd9ad'),('projection_excerpt.py',6216,'bf5c386cf17fcf8662d32cd356a3e4882d8a43f8')]:
    source=(root/name).read_bytes()
    assert (len(source),gitobj('blob',source))==(size,pin)
    print('PIN',name,size,pin,flush=True)
    exec(compile(source,name,'exec'),globals())
source=(root/'fixture_excerpt.py').read_bytes()
assert (len(source),fnv(source))==(983,'11cbb83b')
print('FIXTURE_EXCERPT',len(source),fnv(source),gitobj('blob',source),flush=True)
exec(compile(source,'fixture_excerpt.py','exec'),globals())
raw,oid,commit,objects=fixture_objects()
assert (oid,len(raw))==('265c11f15dc82598918a1cfc1aec702048281f12',16442)
grant=DocumentGrant('fixture',commit,(('fixture.md',oid),))
args={'path':'fixture.md','commit':commit,'find_many':['BLOCK_LATE','PASS_FIXTURE','ABSENT']}
reads=[]
def reader(g,p):
    assert g==grant and p=='fixture.md'
    reads.append(p)
    return pinned_document_from_bytes(g,p,oid,raw)
row=document_result(grant,args,reader,lambda:True)
wire=_checked_projection(grant,args,row).encode('utf-8')
assert len(reads)==1 and json.loads(wire)==row
assert [s['matching_lines'] for s in row['searches']]==[1,1,0]
assert row['source_blob']==oid and row['source_sha256']==digest(raw)
for search in row['searches']:
    for hit in search['matches']:
        assert raw[hit['start_byte']:hit['end_byte']].decode('utf-8')==hit['excerpt']
        assert search['query'] in hit['excerpt']
with (root/'consultation-projection.json').open('xb') as f:f.write(wire)
print('M04_EXPORT_DOCUMENT',oid,len(raw),commit,digest(raw),flush=True)
print('M04_EXPORT_WIRE',len(wire),gitobj('blob',wire),digest(wire),flush=True)
print('M04_EXPORT_SCOPE_STATIC_SYNTHETIC_PROJECTION_ONLY reader_calls=1 transport_calls=0 real_authority=false model=false',flush=True)
