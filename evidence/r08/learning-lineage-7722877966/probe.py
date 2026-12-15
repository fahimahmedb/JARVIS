from pathlib import Path
import sys, types, os, hashlib, runpy, json
from dataclasses import dataclass, asdict
from itertools import combinations
from fractions import Fraction
from math import comb
from hashlib import sha256
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
PINS={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4',
      'episode.part':'2017400e576fdba875828985c008c2f082e07ab8',
      'constants.part':'bc0b9f00706183c8bbfede17924d2f9965eccd06',
      'learn.part':'c1bbf0ab8f6d1f8717574d3443b0ca985905605a'}
def verify():
    for name,pin in PINS.items():
        b=(HERE/name).read_bytes(); sha=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        assert sha==pin,(name,sha); print('PIN',name,len(b),sha,flush=True)
def module(name,parts=(),**bindings):
    m=types.ModuleType(name); m.__dict__.update(bindings); sys.modules[name]=m
    for part in parts: exec(compile((HERE/part).read_bytes(),part,'exec'),m.__dict__)
    return m
verify(); print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
for name in ('astra2','astra3'): module(name).__path__=[]
s=module('astra2.strategy',('helpers.part',))
common={k:getattr(s,k) for k in ('label','natural','require')}
e=module('astra2.evidence',('episode.part',),dataclass=dataclass,combinations=combinations,**common)
module('astra3.learning',('constants.part','learn.part'),asdict=asdict,sha256=sha256,json=json,comb=comb,Fraction=Fraction,derive=e.derive,transfer=e.transfer,**common)
try: runpy.run_path(str(HERE/'test_lineage.py'),run_name='__main__')
finally: verify()
