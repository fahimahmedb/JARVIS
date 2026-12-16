# R08 — V3 witness materialization relay (DEV only)

2026-12-16. PASS_SCOPE_NEW_V3_MATERIALIZATION_REPRODUCTION / PARK_SOURCE_INTEGRATION_AND_ADOPTION.
Consumer findings: M06 #7753704320 and M02 receipt c1e8f8fcaa4deadef14e6be5e26c07f07e519b6d. Source branch exact HEAD 4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9. Historical V3 execution remains a reported result; this is a distinct local reproduction, not retroactive proof of the old run. Old chat status UNKNOWN. Existing branch untouched.

## Executed
Chat-local isolated scratch, CPython 3.13.5. Input base64, V3 runner and committed test copied from exact pinned GitHub blobs and verified locally using Git blob SHA-1 and SHA-256. Decoded witness 16,311 bytes SHA-256 fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746, matching existing SHA256SUMS. Source baseline and helper fragment Git blobs checked by runner. No full package or model run.

Command from this evidence directory: python -I -B -S materialize_and_run.py . > terminal-v4.log 2>&1
Wrapper exit 0; child exit 0; 5/5 committed tests, including no execution authorization. Wrapper creates a fresh temporary directory, validates input and decoded bytes before executing unchanged V3 runner, removes scratch on normal completion, no shell and empty child environment. Not an OS security boundary.

Challenge: in three separate temporary copies append b'x' to exactly one of archive, V3 runner, committed test; run wrapper via sys.executable -I -B -S; require exit 2, PIN_MISMATCH for that file in stderr, no MATERIALIZED or RESULT=PASS in stdout. 3/3 passed. No child execution marker; rejection before subprocess by code path. No decoded witness retained in repo. No re-run of historical 9/9 suite or fixed-holdout experiment.

## Local hashes
- materialize_and_run.py: Git blob 63fc1e165e3e191dfcab76b3b1b5ec6c266cf6c2; SHA256 3864acc7f7e8c9ec937f1c48e979ef1d3a577fbb5074a85fb411d99cc0dfe665
- terminal-v4.log: Git blob 94973d3d39d3c72f1903075abd63a39846cf2ebb; SHA256 9b796a9a2ca02c6939aa79fc07f56c714763ed381b3efa50cfe736cbccdc9136
- tamper.log: Git blob 9d130de1dbbfc4557a7c63bbf0481ccc35736e2d; SHA256 aa26544a853104559b5f8d24d6d69307b09a4b65d9e02e7d16061d7d5989e83f

## Decision
New terminal closes the materialization/reproducibility gap for this specific 5-test scope, subject to distinct consumer review. Historical V3 run provenance still UNKNOWN; no independent QA claim. No source integration, PR, main, ETAT, Oracle, Quant, model, runtime, real project, rights, STOP or cost changes. Consumer M02/M06: reuse new terminal, review exact wrapper and hashes; owner integration and adoption remain PARK. R08 must not re-run this proof without a material contradiction.
