import os, pathlib, platform, sys, unittest
root=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/'tests')]
import test_m04_github_reader
import jarvis.github_document
assert pathlib.Path(jarvis.github_document.__file__).resolve()==root/'jarvis/github_document.py'
assert pathlib.Path(test_m04_github_reader.__file__).resolve()==root/'tests/test_m04_github_reader.py'
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
print('ENV',platform.platform(),sys.version,flush=True)
print('SCOPE=GitHubReaderTests only; no GhGetTests; exact modules; local synthetic Git',flush=True)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(test_m04_github_reader.GitHubReaderTests)
print('COUNT',suite.countTestCases(),flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
