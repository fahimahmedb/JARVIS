import sys, types, pathlib, hashlib, re, base64, runpy, os, subprocess
from dataclasses import dataclass
root=pathlib.Path(__file__).parent
expected={'memory':(8313,'218f0ec0'),'owner':(2524,'73adf461'),'github':(5114,'7018d378')}
for name,(n,sha) in expected.items():
 b=(root/(name+'.slice')).read_bytes();h=2166136261
 for c in b:h=((h^c)*16777619)&0xffffffff
 assert (len(b),f'{h:08x}')==(n,sha);print('SOURCE_SLICE_FNV',name,n,sha,hashlib.sha256(b).hexdigest(),flush=True)
class Refusal(RuntimeError):pass
pkg=types.ModuleType('jarvis');pkg.__path__=[];sys.modules['jarvis']=pkg
common=dict(hashlib=hashlib,re=re,base64=base64,dataclass=dataclass,Refusal=Refusal,MAX_BYTES=1024*1024,SAFE_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z'),HEX40=re.compile(r'[0-9a-f]{40}\Z'),HEX64=re.compile(r'[0-9a-f]{64}\Z'),digest=lambda data:hashlib.sha256(data).hexdigest())
def mod(name,values):
 m=types.ModuleType('jarvis.'+name);m.__dict__.update(values);sys.modules[m.__name__]=m;return m
mod('core',common);m=mod('memory',common);exec(compile((root/'memory.slice').read_bytes(),'memory.slice','exec'),m.__dict__)
g=mod('github_document',{**common,**{k:v for k,v in m.__dict__.items() if not k.startswith('__')}});exec(compile((root/'github.slice').read_bytes(),'github.slice','exec'),g.__dict__)
o=mod('owner_document',{**common,**{k:v for k,v in m.__dict__.items() if not k.startswith('__')}});exec(compile((root/'owner.slice').read_bytes(),'owner.slice','exec'),o.__dict__)
# No network or non-git child; local test only.
def audit(event,args):
 if event in ('socket.connect','socket.bind','socket.sendto','urllib.Request'):raise RuntimeError('NETWORK_REFUSED')
 if event=='subprocess.Popen' and args[0]!='git':raise RuntimeError('CHILD_REFUSED')
sys.addaudithook(audit)
runpy.run_path(str(root/'batch_witness.py'),run_name='__main__')
