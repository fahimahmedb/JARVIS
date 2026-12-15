from pathlib import Path
import sys, types, os, hashlib, runpy
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
expected={'helpers':(255,0x19df3bb0),'fits':(358,0x630d097a),'effort':(1879,0xd3f8f98a)}
def verify():
    for key,(n,h) in expected.items():
        b=(HERE/(key+'.part')).read_bytes(); f=2166136261
        for c in b: f=((f^c)*16777619)&0xffffffff
        assert (len(b),f)==(n,h)
        print('PIN',key,len(b),f'{f:08x}',hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest(),flush=True)
verify(); print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
# Expose only exact dependency-free source fragments. No full imports or native calls.
root=types.ModuleType('astra2'); root.__path__=[]; sys.modules['astra2']=root
strategy=types.ModuleType('astra2.strategy'); sys.modules[strategy.__name__]=strategy
exec(compile((HERE/'helpers.part').read_bytes(),'helpers.part','exec'),strategy.__dict__)
reasoning=types.ModuleType('astra2.reasoning'); sys.modules[reasoning.__name__]=reasoning
reasoning.__dict__.update({k:getattr(strategy,k) for k in ('require','natural','label')})
for part in ('fits','effort'):
    exec(compile((HERE/(part+'.part')).read_bytes(),part+'.part','exec'),reasoning.__dict__)
try: runpy.run_path(str(HERE/'test_effort_stability.py'),run_name='__main__')
finally: verify()
