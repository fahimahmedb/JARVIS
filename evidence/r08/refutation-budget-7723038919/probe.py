from pathlib import Path
import sys, types, os, hashlib, runpy
from itertools import combinations
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
PINS={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4',
      'mutate.part':'537ced210f66dfe938a76a76bdb76458e482cbfa'}
def verify():
    for name,pin in PINS.items():
        b=(HERE/name).read_bytes(); sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        assert sha==pin,(name,sha); print('PIN',name,len(b),sha,flush=True)
def module(name,parts=(),**bindings):
    m=types.ModuleType(name); m.__dict__.update(bindings); sys.modules[name]=m
    for part in parts: exec(compile((HERE/part).read_bytes(),part,'exec'),m.__dict__)
    return m
verify(); print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
module('astra2').__path__=[]
s=module('astra2.strategy',('helpers.part',))
module('astra2.science',('mutate.part',),combinations=combinations,label=s.label,require=s.require)
try: runpy.run_path(str(HERE/'test_refutation_budget.py'),run_name='__main__')
finally: verify()
