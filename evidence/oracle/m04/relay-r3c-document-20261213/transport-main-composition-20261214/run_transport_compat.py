"""M04: main memory + final candidate transport, local synthetic regression only."""
import hashlib
import os
import sys
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
pins = {
    'jarvis/__init__.py': '0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51',
    'jarvis/memory.py': '74fe8113f3512d58450d3342d33ed8cdaebd8d56',
    'jarvis/github_document.py': 'd1996d6c76e9366dd77b43d192ac7f2497d992ca',
    'tests/test_m04_github_reader.py': 'a9bc739cba5fba73f6582f46c9c63b0e000487d9',
    # Exact prefixes, not whole files; identity of source recorded in receipt.
    'jarvis/core.py': '2294b0278c165a819e1a6d8ff51e2f3cb02b873a',
    'jarvis/model.py': '255f62e685083eb60b3e2e790f62400e046b55aa',
}
print('PID', os.getpid(), 'PYTHON', sys.version.split()[0], flush=True)
for name, expected in pins.items():
    raw = (root/name).read_bytes()
    sha = hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
    assert sha == expected, (name, sha, expected)
    compile(raw,name,'exec')
    print('PIN_OK', name, len(raw), sha, flush=True)
sys.path[:0] = [str(root), str(root/'tests')]
from jarvis.github_document import GitHubDocumentReader
from test_m04_github_reader import GitHubReaderTests, GhGetTests

class EnabledReaderRegression(GitHubReaderTests):
    def setUp(self):
        super().setUp()
        self.reader = GitHubDocumentReader('fixture/project','synthetic-p',self.get,
                                           cache_verified_trees=True)
    def read_with(self,hook):
        return GitHubDocumentReader('fixture/project','synthetic-p',hook,
                                    cache_verified_trees=True).read_document(self.grant,self.path)

loader = unittest.defaultTestLoader
suite = unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in
                           (GhGetTests, GitHubReaderTests, EnabledReaderRegression))
assert suite.countTestCases() == 17
result = unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
print('TRANSPORT_COMPAT',result.testsRun,'failures',len(result.failures),
      'errors',len(result.errors),'skips',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
