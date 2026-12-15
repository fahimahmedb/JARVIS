from pathlib import Path
import sys, types, os, hashlib, runpy
from functools import lru_cache
from graphlib import TopologicalSorter
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
PINS={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4',
      'impact.part':'ae3466fdae146e20b8045cba71dc85a8a9cdbf94',
      'frontier.part':'4a16bcdf9e9f1130f099b506c0a7a401d07b8600',
      'fits.part':'9aef856069c49b918a21ca397510c40e4c308f1b',
      'science.part':'ec60399f942fdb44e37155771be63d0cfd3b8cca',
      'advise.part':'b3b8d85f997850d3cd2a18e8b76b035e40b7fd20',
      'allocation.py':'5795b50a376c60c7147ca0478fb3d7b0c7f659f7'}
def verify():
    for name,pin in PINS.items():
        b=(HERE/name).read_bytes(); sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        assert sha==pin,(name,sha); print('PIN',name,len(b),sha,flush=True)
def module(name,parts=(),**bindings):
    m=types.ModuleType(name); m.__dict__.update(bindings); sys.modules[name]=m
    for part in parts: exec(compile((HERE/part).read_bytes(),part,'exec'),m.__dict__)
    return m
verify(); print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
for name in ('astra2','astra3','prototypes'): module(name).__path__=[]
s=module('astra2.strategy',('helpers.part','impact.part','frontier.part'),TopologicalSorter=TopologicalSorter)
common={k:getattr(s,k) for k in ('label','natural','require')}
module('astra2.science',('science.part',),TopologicalSorter=TopologicalSorter,impact=s.impact,frontier=s.frontier,**common)
module('astra2.reasoning',('fits.part',),**common)
module('prototypes.information',('advise.part',),lru_cache=lru_cache)
module('astra3.allocation',('allocation.py',))
try: runpy.run_path(str(HERE/'test_causal_route.py'),run_name='__main__')
finally: verify()
