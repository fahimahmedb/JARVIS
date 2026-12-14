"""Execute only the final-composition budget-shape regression after pin checks."""
import hashlib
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
 'tests/test_m04_projection_controller.py':'44e6845686658ba8e4eed47bfa3ff448e106f386',
 'jarvis/core.py':'2294b0278c165a819e1a6d8ff51e2f3cb02b873a',
 'jarvis/model.py':'255f62e685083eb60b3e2e790f62400e046b55aa',
}
print('PID',os.getpid(),'PYTHON',sys.version.split()[0],flush=True)
for name,expected in pins.items():
    data=(root/name).read_bytes()
    sha=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    assert sha==expected,(name,sha,expected)
    compile(data,name,'exec')
    print('PIN_OK',name,len(data),sha,flush=True)
name='tests/test_m04_mission_budget.py'
data=(root/name).read_bytes()
sha=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
compile(data,name,'exec')
print('TEST_PIN',name,len(data),sha,flush=True)
sys.path[:0]=[str(root),str(root/'tests')]
from test_m04_mission_budget import MissionBudgetRegression
suite=unittest.defaultTestLoader.loadTestsFromTestCase(MissionBudgetRegression)
assert suite.countTestCases()==1
result=unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
print('MISSION_BUDGET',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skips',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
