from pathlib import Path
import sys, types, os, hashlib, runpy
from functools import lru_cache
from dataclasses import dataclass
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
pins={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4','fits.part':'9aef856069c49b918a21ca397510c40e4c308f1b','frontier.part':'4a16bcdf9e9f1130f099b506c0a7a401d07b8600','claim.part':'f69ed0e52eb2e83efac8e9129be25c50ef8db44a','known.part':'ea685852d99a940337025bc0c219a479d67d76ac','corroborate.part':'5d1770257bb524c20c2a13a1e0b7376dee610306','advise.part':'b3b8d85f997850d3cd2a18e8b76b035e40b7fd20','allocation.py':'5795b50a376c60c7147ca0478fb3d7b0c7f659f7'}
def verify():
    for name,pin in pins.items():
        b=(HERE/name).read_bytes(); sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        assert sha==pin,(name,sha); print('PIN',name,len(b),sha,flush=True)
def module(name,parts=(),**bindings):
    m=types.ModuleType(name); m.__dict__.update(bindings); sys.modules[name]=m
    for part in parts: exec(compile((HERE/part).read_bytes(),part,'exec'),m.__dict__)
    return m
verify(); print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
for name in ('astra2','astra3','prototypes'): module(name).__path__=[]
s=module('astra2.strategy',('helpers.part','frontier.part'))
common={k:getattr(s,k) for k in ('label','natural','require')}
module('astra2.reasoning',('fits.part',),**common)
e=module('astra2.evidence',('claim.part',),dataclass=dataclass,**common)
module('astra3.team',('known.part','corroborate.part'),reconcile=e.reconcile,**common)
module('prototypes.information',('advise.part',),lru_cache=lru_cache)
module('astra3.allocation',('allocation.py',))
try: runpy.run_path(str(HERE/'test_signal_evidence.py'),run_name='__main__')
finally: verify()
