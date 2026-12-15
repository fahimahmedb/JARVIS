from pathlib import Path
from itertools import combinations
from hashlib import sha1
import sys, types, runpy
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
PINS={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4','mutate.part':'537ced210f66dfe938a76a76bdb76458e482cbfa','refutation_budget.py':'df47eeef09203e8a44d06c363cf0c278998ad8aa'}
def verify():
    for name,pin in PINS.items():
        b=(HERE/name).read_bytes(); actual=sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
        assert actual==pin,(name,actual); print(name,actual,flush=True)
verify()
root=types.ModuleType('astra2'); root.__path__=[]; sys.modules[root.__name__]=root
s=types.ModuleType('astra2.strategy'); sys.modules[s.__name__]=s
exec(compile((HERE/'helpers.part').read_bytes(),'helpers.part','exec'),s.__dict__)
m=types.ModuleType('astra2.science'); sys.modules[m.__name__]=m
m.__dict__.update(combinations=combinations,require=s.require,label=s.label)
exec(compile((HERE/'mutate.part').read_bytes(),'mutate.part','exec'),m.__dict__)
try: runpy.run_path(str(HERE/'test_mandatory.py'),run_name='__main__')
finally: verify()
