"""Run unchanged OWNER historical suite on the exact new memory/transport pins.
Core/model and fixture helper are exact prefixes only, not full modules.
No runtime credential or network access is used.
"""
import hashlib
import os
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
full = {
    'jarvis/__init__.py': '0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
    'jarvis/memory.py': '74fe8113f3512d58450d3342d33ed8cdaebd8d56',
    'jarvis/owner_document.py': 'd799b845013d5b5e3c98d4a777f6da9523e5ee24',
    'jarvis/github_document.py': 'd1996d6c76e9366dd77b43d192ac7f2497d992ca',
    'tests/test_m04_owner_document.py': 'af06d721bf04eec34b2c72b150189f68d5e92118',
}
prefix = {
    'jarvis/core.py': ('c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601', 1816, 1816, 0xe169eb54),
    'jarvis/model.py': ('7bb5dae15b35432b3efdf552f57cdeb5cb0722b4', 849, 849, 0x40b76e39),
    'tests/test_m04_github_reader.py': ('a9bc739cba5fba73f6582f46c9c63b0e000487d9', 4154, 4156, 0x7d9461c4),
}
print('PID', os.getpid(), 'PYTHON', sys.version.split()[0], flush=True)
for name, expected in full.items():
    data = (root/name).read_bytes()
    sha = hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    if sha != expected:
        raise SystemExit(f'PIN_MISMATCH {name}: {sha} != {expected}')
    print('FULL_PIN_OK',name,len(data),sha,flush=True)
for name, (source, chars, nbytes, expected) in prefix.items():
    data=(root/name).read_bytes()
    txt=data.decode('utf-8')
    h=2166136261
    for c in txt:
        h=((h^ord(c))*16777619)&0xffffffff
    if (len(txt),len(data),h)!=(chars,nbytes,expected):
        raise SystemExit(f'PREFIX_MISMATCH {name}')
    print('PREFIX_OK',name,'source',source,'chars',chars,'bytes',nbytes,'fnv32',f'{h:08x}',flush=True)
for name in (*full,*prefix):
    compile((root/name).read_bytes(),name,'exec')
print('COMPILE_8_OK',flush=True)
sys.path[:0]=[str(root),str(root/'tests')]
from test_m04_owner_document import OwnerDocumentTests
suite=unittest.defaultTestLoader.loadTestsFromTestCase(OwnerDocumentTests)
if suite.countTestCases()!=8:
    raise SystemExit('UNEXPECTED_TEST_COUNT')
result=unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
print('OWNER_REGRESSION',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skips',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
