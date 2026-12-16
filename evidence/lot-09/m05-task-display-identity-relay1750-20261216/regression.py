"""Execute unchanged maintained STOP/quarantine methods on exact new render slice."""
from datetime import datetime, timezone
import hashlib
import html
import importlib.util
from pathlib import Path
import sys
import time
import types
import unittest

ROOT = Path(sys.argv[1])
PINS = {'source.py': '6bf6902e16b14b6b94a9c4dcc0a47bae443e51c2',
        'witness.py': '9b37e3fefc44f2b6a0e42d06fa2671a80067828a',
        'test_stop.py': 'be4f9f59b5f44752aa8d796d6540545d7379c7e1',
        'test_quarantine.py': 'fe42ebff7d12846af89967231f5f042af580fd2c'}

def git_blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()

def verify_pins():
    for path, sha in PINS.items():
        actual = git_blob((ROOT / path).read_bytes())
        if actual != sha:
            raise AssertionError((path, actual, sha))
        print('PIN', path, sha, flush=True)

print('PYTHON', sys.version.split()[0], flush=True)
verify_pins()
witness = types.ModuleType('m05_witness')
exec(compile((ROOT / 'witness.py').read_bytes(), 'witness.py', 'exec'), witness.__dict__)
source = (ROOT / 'source.py').read_text(encoding='utf-8')
assert source.count(witness.OLD) == source.count(witness.ANCHOR) == 1
candidate = source.replace(witness.OLD, witness.NEW).replace(witness.ANCHOR, witness.NOTE + witness.ANCHOR)
assert git_blob(candidate.encode()) == witness.CANDIDATE
print('CANDIDATE_SLICE', witness.CANDIDATE, flush=True)
pkg = types.ModuleType('jarvis'); pkg.__path__ = []
module = types.ModuleType('jarvis.dashboard')
module.render = witness.load_render(candidate)
sys.modules['jarvis'] = pkg
sys.modules['jarvis.dashboard'] = module
suite = unittest.TestSuite()
for name in ('test_stop', 'test_quarantine'):
    t = types.ModuleType(name)
    exec(compile((ROOT / (name + '.py')).read_bytes(), name + '.py', 'exec'), t.__dict__)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(t))
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
assert result.testsRun == 7 and result.wasSuccessful()
verify_pins()
print('RESULT 7/7 maintained methods PASS; original test blobs unchanged', flush=True)
print('SCOPE exact render source slice only; no server, Store, browser, network or native module', flush=True)
