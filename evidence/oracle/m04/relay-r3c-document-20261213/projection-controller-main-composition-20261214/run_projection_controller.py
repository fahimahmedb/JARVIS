"""Pinned current-source controller and projection tests, plus baseline contrast."""
import hashlib
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
root=Path(__file__).resolve().parent
pins={
 'jarvis/__init__.py':'0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
 'jarvis/memory.py':'74fe8113f3512d58450d3342d33ed8cdaebd8d56',
 'jarvis/github_document.py':'d1996d6c76e9366dd77b43d192ac7f2497d992ca',
 'jarvis/hermes_document.py':'4857a3b005410efa0966114c4c3d4b968278a6fc',
 'jarvis/m04_controller.py':'0ba9a83d3bdc655f5b3603d786f6dd0321d448a6',
 'tests/test_m04_github_reader.py':'a9bc739cba5fba73f6582f46c9c63b0e000487d9',
 'tests/test_m04_controller.py':'d70797bbc0cbf5c762fbf391c5c28ff3f4c29da4',
 'jarvis/core.py':'2294b0278c165a819e1a6d8ff51e2f3cb02b873a',
 'jarvis/model.py':'255f62e685083eb60b3e2e790f62400e046b55aa',
 'baseline/hermes_document.py':'7dddf3bc972362b61eca2ad3079cb24056845f6f',
}
print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
for name,expected in pins.items():
    data=(root/name).read_bytes()
    sha=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    assert sha==expected,(name,sha,expected)
    compile(data,name,'exec')
    print('PIN_OK',name,len(data),sha,flush=True)
name='tests/test_m04_projection_controller.py'
data=(root/name).read_bytes()
sha=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
compile(data,name,'exec')
print('TEST_PIN',name,len(data),sha,flush=True)
sys.path[:0]=[str(root),str(root/'tests')]
from test_m04_controller import ControllerTests
from test_m04_projection_controller import ProjectionTests,ControllerProjectionTests,REFUSED
from jarvis.memory import document_page
from jarvis.hermes_document import bind_document_tool, TOOL_NAME
spec=importlib.util.spec_from_file_location('jarvis._baseline_bridge',root/'baseline/hermes_document.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
f=ProjectionTests('test_full_blob_checked_even_when_requested_page_is_unmodified')
f.setUp()
try:
    args={**f.args,'index':0}
    with old.bind_document_tool(f.native,scope=f.scope,grant=f.f.grant,reader=f.forged_tail,is_running=lambda:True):
        baseline=json.loads(f.entry().handler(args))
    assert baseline==document_page(f.doc,0), 'baseline contrast changed'
    with bind_document_tool(f.native,scope=f.scope,grant=f.f.grant,reader=f.forged_tail,is_running=lambda:True):
        candidate=json.loads(f.entry().handler(args))
    assert candidate==REFUSED
    print('BASELINE_CONTRAST_UNMODIFIED_PAGE_FROM_CORRUPT_FULL_BLOB old=accepted candidate=refused',flush=True)
finally:
    f.doCleanups()
loader=unittest.defaultTestLoader
suite=unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (ControllerTests,ProjectionTests,ControllerProjectionTests))
assert suite.countTestCases()==9
result=unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
print('PROJECTION_CONTROLLER',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skips',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
