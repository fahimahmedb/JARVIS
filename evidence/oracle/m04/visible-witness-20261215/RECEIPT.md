# PASS_SCOPE_M04_VISIBLE_WITNESS_FULL_MODULE_DEV_ONLY

15 December 2026 — M04 relay, claim #7717377491, predecessor #7717327036.

Subject: PR76 draft parent 2e63139bf25d89ad5ab69f4a82ef7e1727204d67, bridge b20db085bd799d8cebdc336a9969601185d2069b; PR75 unchanged c718cb5c8d539d5b05ff2cc4045f3dc6e0611412, bridge 32926334315f541c8ad5a7872fc8e1587e944768; common base bridge 09840d87ebce6ae7e8c70d9ace38b5295a768e92 at 29f7710d4752f3cd7a3d9fc5927bde3b921fa438.

Observed failure: complete visible LF line can contradict another excerpt's extent, disjoint hit, truncation flag, first match, adjacent line anchor; visible literal can contradict absence, later omitted hit or omission count. Eight distinct counterexample families x two query orders. PID61024 RED exit1 with 16 expected refusal-not-raised failures (9 methods). Minimal repair checks both complete-line directions, adjacent LF constraints, visible-literal lower bound and ordering of omitted lines; it does not authenticate invisible bytes. GREEN same process 60/60 (9 new methods, including 39 nominal profiles/order combinations; 51 prior methods rerun, not new). Git merge-file composition exited 1: genuine textual conflict with PR75, preserved in terminal-red-green-conflict.log; scratch cleaned, wrapper exit1. No branch integration.

Correction of composition ONLY: PID61097 in new private Mac scratch, Python 3.13.7. Replayed exact PR75 anchor insertions against base and compared equal to exact PR75 source; applied the same three context replacements to candidate, inverse equal to candidate, 7 additions/0 deletions. Tested combined blob 3334582d0d2dba11cf3e2397c2c4c0e3677f2b2d; full 63/63 methods exit0, post-pins OK, scratch cleanup True, wrapper exit0. Composition patch saved, NOT applied to PR76 branch. Reproduce in isolated checkout of candidate with exact PR75 anchor test: apply composition.patch; git hash-object jarvis/hermes_document.py must equal combined blob; run command in terminal-composition.log. Both logs identify actual tested source blobs. If integrating, resolve conflict explicitly and independently review exact resulting commit; do not treat 63/63 as Git merge or approval. No self-review.

Artifact pins:
- 5958ec4135b19d68c68ba01503be9791ff34f1c8 jarvis/hermes_document.py
- 1001f84d9642bc53e16e964bd2cd9fdccf7eb1d7 tests/test_m04_visible_witness.py
- a138d16192f40bd9ad1533fcc2b1fc06b6dcc6a7 evidence/oracle/m04/visible-witness-20261215/terminal-red-green-conflict.log
- cd3d4dc28621c32aa3cef8c1b7e9ba659b17227a evidence/oracle/m04/visible-witness-20261215/terminal-composition.log
- 74511d44cbd1376aeadc9c7d5089b2eb47555af6 evidence/oracle/m04/visible-witness-20261215/composition.patch

No new permission, production access, real project/runtime, Oracle, model invocation, activation, merge, cost or ETAT mutation. T04 BLOCK_REAL_M04_ADMISSION; T03 NON_EXECUTED. R07 separate native seam #7717424421 relates to predecessor only, not current candidate. Authenticity beyond visible evidence UNKNOWN. No third-party test recounted.
