# Addendum V4 - autonomous witness materialization and fail-closed provenance

## Base and prior consumer finding

- Rebased the existing R08 support branch onto current main `145d75fae0bf186dba8513878f3a77cf1e903da2`.
- Prior R08 V3 source branch HEAD: `4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9`.
- M02 V3 consumer receipt: commit `c1e8f8fcaa4deadef14e6be5e26c07f07e519b6d`, blob `1ab55375ab60adc3e93662bad8ee116b78150261`.
- M02 finding: V3 runner imported `witness.py` from the repository root, while only `witness.py.gz.b64` was committed. Materialization and exact witness bytes were therefore UNKNOWN.

## V4 implementation

Runner: `provenance_runner_v4.py`  
Git blob: `c33784e35b090fb6e91013a23d770d63fb898ce4`  
SHA-256: `134f20fbe33ae1968c77e83477c1fec80966a4e6bb56456f29fd5443ce5fd83a`

The runner:
1. Reads the committed base64 archive and checks its Git blob SHA-1 and SHA-256 before decoding.
2. Base64-decodes and gzip-decompresses the archive.
3. Checks the decoded witness Git blob SHA-1 and SHA-256 before importing it.
4. Asserts that no repository-root `witness.py` exists; writes the verified bytes to a temporary directory and imports only that file.
5. Checks the witness source-pin map, exact baseline `science.py`, exact helper fragment, in-memory candidate source, original source test file, candidate patch, and committed input-shape regression file.
6. Loads the candidate source in memory and executes the committed regression file.
7. Cleans the temporary directory; no witness source is written into the repository tree.

Pinned identities:
- Archive text: Git blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`, SHA-256 `049c07837803d0a1419c5fc234ee77344799d9f0748610dbc440e83f03fe738b`.
- Decoded witness: Git blob `ea1c6cd871329d1522f96bbab65b0ecd126970a5`, SHA-256 `fe8ace013a9e05aefad4bc93a61f6b5de639e176d95e8be5274a64239fe82746`.
- Baseline science source: Git blob `71a281f1179d338ce9fe873266b0b865b94824fa`.
- Helper fragment: Git blob `b87b73c18389157c0b8dd3d2f1ace903921c953e`.
- Candidate science source assembled in memory: Git blob `548e774afe5c9ec9e677b83931237bb3fd31220a`.
- Original source test file: Git blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`.
- Candidate patch: Git blob `220604f277f6cac1cae688257813daa7ed70a891`.
- Committed regression file: Git blob `998177bdea81b9394afc038e593149516a89c6bc`.

## Executed evidence

Command: `python3 -I -S -B provenance_runner_v4.py`  
Runtime: CPython 3.13.5.  
Terminal: `provenance-v4-terminal.log`, Git blob `9a1dcb2a09297c3e2fdcd1122c08be1ad4b62367`, SHA-256 `32e8e89d6a749ed1a0453e490a8331b269a90435b6051b02c24b2c07044d154d`.  
Result: 5/5 committed regression tests PASS, 0 failures, 0 errors, process exit 0. `WITNESS_MATERIALIZATION=PASS` and `TEMP_WITNESS_CLEANED=True`.

## Counterexample / fail-closed challenge

The first byte of a copy of the archive was altered and the same runner was executed. It exited 1 at the archive Git-blob assertion, before witness materialization, import or test discovery. No test ran.

- Tamper terminal: `tamper-check.log`, Git blob `40cac88c87764d9451da9745184ec9f8adc50897`, SHA-256 `826f60179dcafc83ae203916540af7b134253aa621101cf32c31c9582d17d438`.
- Expected result: nonzero exit before `WITNESS_MATERIALIZATION=PASS`; observed result: exit 1 at the archive hash guard.

## Explicitly parked provenance distinction

The archived witness contains an embedded `TEST_SOURCE` fragment with Git blob `4c57b71a76a7f27908274067088205741779cfaf`. The `SOURCE_PINS` map separately names the full original source test file blob `4c02a6fdab963d40f4192c361396cff6ae5bfdaa`; these are not byte-identical. V4 records both, verifies the full source test file and the committed regression file, and does not execute the embedded fragment (`EMBEDDED_TEST_SOURCE_EXECUTED=False`). Reconciliation of that embedded fragment is PARK unless a later task needs to invoke the archived witness's own `main()`.

## Boundaries and decision

- `PASS_SCOPE_R08_V4_AUTONOMOUS_WITNESS_MATERIALIZATION`
- `PASS_SCOPE_R08_V4_HASH_VERIFICATION`
- `PASS_SCOPE_R08_V4_COMMITTED_REGRESSION_5_OF_5`
- `PASS_SCOPE_R08_V4_TAMPER_FAIL_CLOSED`
- `PARK_SOURCE_INTEGRATION_AND_ADOPTION`
- `PARK_EMBEDDED_TEST_SOURCE_FRAGMENT_RECONCILIATION`

No Astra source file or test product file was changed. The candidate guard remains in-memory only; the candidate patch is evidence only. No main/ETAT, M02 consumer branch, C2, STOP, permission, deployment, activation, model, runtime, Oracle, Quant, hidden corpus, holdout or real project was changed or accessed. No network is used by the runner. No additional cost.

Next consumer action: M02 may re-consume the exact V4 runner, manifest, terminal and tamper log without replaying the tests. R08 does not self-approve source integration or adoption.
