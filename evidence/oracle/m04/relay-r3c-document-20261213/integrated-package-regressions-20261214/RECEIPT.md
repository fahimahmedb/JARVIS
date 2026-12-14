# M04 full-module regression after PR38 integration

PASS_SCOPE_M04_INTEGRATED_PACKAGE_REGRESSION_DEV_ONLY

- Tested main snapshot: 56d606d43499183b251c5bf94bc0cd2ab14ac115 (PR38 merged). Current branch base 57ce607b7d945dd13282e8048ce04f82a6b47f41 differs only in docs/oracle/M01_PILOTE.md, per compare.
- Full unmodified product files recovered via connector and rehashed locally before execution (not excerpts/stubs):
  - jarvis/__init__.py 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51
  - jarvis/core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601
  - jarvis/model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4
  - jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56
  - jarvis/hermes_document.py 4857a3b005410efa0966114c4c3d4b968278a6fc
  - jarvis/m04_controller.py 0ba9a83d3bdc655f5b3603d786f6dd0321d448a6
  - jarvis/github_document.py 13b895e77c469aac565068a063cf4ee0d8c9cd27
- Test files 10/10 total source pins: tests/test_m04_github_reader.py a9bc739cba5fba73f6582f46c9c63b0e000487d9; tests/test_m04_cache_size_recovery.py fa3655e9b9fed435d1c5746189cd09b61b9dd347; historical controller composition witness f0665acaedf3ab532114cdc86fe94eceedece9c7 (copied to local tests/test_controller_size_recovery.py).
- Real isolated local Python 3.13.5, Git 2.47.3; env -i, private HOME/TMPDIR, no native host/network/real PAT, synthetic repositories, subprocess fixtures. A transfer length error was detected and corrected before execution; all pins exact.
- Reproduce at the pinned snapshot: copy the historical witness from evidence/oracle/m04/relay-r3c-document-20261213/cache-size-recovery-20261214/controller-composition/test_controller_size_recovery.py into a temporary import directory. With PYTHONPATH pointing to the checkout, tests and temporary witness directory, run python -B -m unittest -v test_m04_github_reader.GitHubReaderTests test_m04_github_reader.GhGetTests test_m04_cache_size_recovery.SizeRecoveryTests test_controller_size_recovery.ControllerRecoveryTests.
- 22/22 distinct methods PASS, 1.353 s, process and command exit 0. Exact terminal.log 002f4608b7976f45ac0cf37b6f9da7b2e99264eb.
- Three existing witness methods promoted to tests/test_m04_controller_size_recovery.py, blob b66ce0aeb447189bcefd4687157b1fb298709522. Only docstring and fixture import/reference changed, so imported TestCase class is not separately discovered. No product code or historical evidence changed.
- Exact promoted file executed with python -B -m unittest -v test_m04_controller_size_recovery: 3/3 PASS, 0.253 s, process and command exit 0. permanent.log 38fcc0a8f3090b16bfebc67cad077ab5f9aac27b. These three executions overlap the 22; not 25 distinct methods.
- Material contrast: wrong metadata refuses, explicit fresh read recovers with 5 GETs, warm search 4, total 15; persistent wrong metadata exhausts budget 10 without fallback; STOP stays latched after metadata repair with no extra subprocess.
- No native Hermes, runtime admission, real external controller, actual PAT or network, model invocation, T03 or T04 demonstrated. Existing authority constraints preserved. Independent review requested; no self-approval.
