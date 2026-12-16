"""Run unchanged freshness, temporal and read-witness tests; no actual Store."""
from datetime import datetime, timezone
import hashlib
import html
from pathlib import Path
import sys
import time
import types
import unittest

ROOT = Path(sys.argv[1])
PINS = {'source.py': '6bf6902e16b14b6b94a9c4dcc0a47bae443e51c2',
        'witness.py': '9b37e3fefc44f2b6a0e42d06fa2671a80067828a',
        'read_slice.py': '33cdb4bfa3254760b229139472818d9e0c74ae0a',
        'test_dashboard_freshness.py': 'b62efedc4d47b6a9fb72ed39ab46a92847bb73dc',
        'test_dashboard_temporal.py': 'bc18dcd98112a47e7cb8e3624445defa15c0434b',
        'test_dashboard_rg04.py': '09583f21dd8ca07318035bdd6901bfc6b0223c95'}

def git_blob(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()

def verify_pins():
    for path, sha in PINS.items():
        actual = git_blob((ROOT / path).read_bytes())
        assert actual == sha, (path, actual, sha)
        print('PIN', path, sha, flush=True)

def forbidden(*args, **kwargs):
    raise AssertionError('real Store construction forbidden in this witness')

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
module.__dict__.update(datetime=datetime, timezone=timezone, html=html, time=time, Store=forbidden)
exec(compile(candidate, '<candidate-render-slice>', 'exec'), module.__dict__)
exec(compile((ROOT / 'read_slice.py').read_bytes(), '<read-slice>', 'exec'), module.__dict__)
pkg.dashboard = module
sys.modules['jarvis'] = pkg
sys.modules['jarvis.dashboard'] = module
suite = unittest.TestSuite()
for name, count in (('test_dashboard_freshness', 8), ('test_dashboard_temporal', 5), ('test_dashboard_rg04', 5)):
    t = types.ModuleType(name)
    sys.modules[name] = t
    exec(compile((ROOT / (name + '.py')).read_bytes(), name + '.py', 'exec'), t.__dict__)
    group = unittest.defaultTestLoader.loadTestsFromModule(t)
    assert group.countTestCases() == count
    suite.addTests(group)
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
assert result.testsRun == 18 and result.wasSuccessful()
verify_pins()
assert module.Store is forbidden
print('RESULT 18/18 maintained methods PASS; original test blobs unchanged', flush=True)
print('SCOPE exact render/read source slices and mocked Store; no actual Store, server, browser, network or native module', flush=True)
