import hashlib, pathlib, sys, types, unittest
from importlib.util import spec_from_file_location, module_from_spec
p=pathlib.Path(__file__).parent
pins={'helpers.part':'aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4','replication.part':'e7438b7612474f7d486b931dd00b8004285a3878'}
for name, wanted in pins.items():
    b=(p/name).read_bytes(); got=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest(); assert got==wanted,(name,got)
root=types.ModuleType('astra2'); root.__path__=[]; sys.modules['astra2']=root
for name, filename in [('strategy','helpers.part'),('science','replication.part')]:
    mod=types.ModuleType('astra2.'+name); sys.modules[mod.__name__]=mod
    if name=='science': mod.require=sys.modules['astra2.strategy'].require; mod.label=sys.modules['astra2.strategy'].label
    exec(compile((p/filename).read_bytes(),filename,'exec'),mod.__dict__)
sys.path.insert(0,str(p))
import test_replication_scope
print('PYTHON',sys.version.split()[0], 'PID',__import__('os').getpid(),flush=True)
r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test_replication_scope))
sys.exit(not r.wasSuccessful())
