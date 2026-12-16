# M05 — R3 staging acceptance guard

**Status:** PASS_SCOPE_M05_R3_STAGE_ACCEPTANCE_GUARD_DEV — candidate-only. This receipt does not qualify or authorize a native build.

## Exact subjects

- Base R3 candidate: dev/m05-r3-8case-guard-20261215 @ 11a353cc9d71294b45e915ddd354085319e06696.
- Stage writer inspected at that base: m05-stage-native-tmpfs.py blob 59e07e43be4a9b857d0101dab88d324345d9b3fe.
- New isolated branch: dev/m05-r3-stage-acceptance-guard-20261216 @ 0e680dd31ee9569f63872dd574ccc9b6b170261e.
- Updated R3 builder blob: cdd71b729870e45bba3776a525f11920918da024.
- Regression test blob: d11c65bb1ca0955a21847c1ab8938f18a9ea8959.
- This branch is separate from PR94, the iPhone connectivity candidate and the native disclosure fixture candidate.

## Finding — source-level only

The stage writer creates STAGE_PASS as root:987 mode 0440 inside a scratch directory owned by UID 994:987. It also writes stage.accepted.json and stage.log under the root-owned private parent. The R3 wrapper previously used Path.is_file() for STAGE_PASS, while the child used Path.read_text(). Neither check rejected a user-owned replacement or a symlink; the root stage receipt and its log digest were not checked by the R3 wrapper.

The stage writer also stores sourceHash.txt in the UID-994 scratch. The previous child read it through Path.read_text(), so the value was mutable after the stage boundary. No actual protected scratch or host file was inspected in this work; the finding is derived from the exact versioned source and reproduced only with synthetic local files.

## Minimal correction

- Read STAGE_PASS, sourceHash.txt, stage.accepted.json and stage.log through O_NOFOLLOW file descriptors; check regular-file type, link count, owner, group, mode and bounded size.
- Require the root-owned receipt's exact fields, source hash, invocation/boot identifiers, expected body size and ingress ceiling; bind the receipt to the SHA-256 of the root-owned stage log and its terminal markers.
- Return the source hash sealed by the root receipt, pass it to the child as M05_EXPECTED_SOURCE_HASH, and require the child's computed source hash to match it.
- Recheck the staged source hash in the child without following links and bind each root phase-acceptance receipt to the same expected source hash.
- Recheck STAGE_PASS in the child with O_NOFOLLOW and exact root:987 ownership/mode, closing the check/use gap.

No permissions, STOPs, service policy, network policy, stock files, PR94, main source or runtime were changed.

## Executed local verification

Runtime: Python 3.13.5, Linux, root-owned temporary directory and synthetic UID 994 / GID 987 files. No systemd, network, package install, renderer, Oracle or host stock was invoked.

The local harness used the exact helper and acceptance-function text committed in the R3 builder, plus the exact child-side gate fragment. Result:

- Valid root receipt returns its pinned source hash: PASS.
- Forged user-owned marker with expected bytes: rejected.
- Symlink marker: rejected.
- Root receipt/source-hash mismatch: rejected.
- Modified sourceHash.txt: rejected.
- Symlink sourceHash.txt: rejected.
- Stage-log digest mismatch: rejected.
- Missing root receipt: rejected.
- Duplicate JSON field: rejected.
- Phase acceptance binds to the root-sealed source hash; later tampering invalidates it.
- Wrong expected source hash cannot publish a phase receipt.
- Child marker/source-hash no-follow gate compiles.

**Result: 12/12 PASS.** This is a local helper/fixture test, not execution of the full builder.

The committed test_m05_r3_stage_acceptance_guard.py contains the corresponding 12 regression tests, AST extraction of the exact helpers, and compilation of the embedded child runner. That maintained repository test file was authored but was **not run from a full checkout** in this session; the local 12/12 result above is the executed harness. Full-builder AST/py_compile therefore remains UNKNOWN pending a normal checkout.

## Explicit non-execution and blockers

- R3 staging, dependency, renderer build and native React/Vitest phases: NOT EXECUTED.
- Protected local stock access, stock re-download, service launch, browser policy changes, Safari/WebKit, simulator and physical iPhone: NOT EXECUTED.
- PR94 remains OPEN/DRAFT and unchanged. No merge, integration, deployment, activation, real-project access, credential, cost or Quant-Trade access occurred.
- BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF and BLOCK_MOBILE_ENVIRONMENT_ADMISSION remain unchanged.

## Next admissible action

Only after the existing authorized build path and the already-pinned local stock are genuinely accessible: verify the exact source pins against the stage receipt, then run the R3 phases once under the existing envelope and collect their own terminal receipts. Do not bypass EACCES, repeat the prior stage preparation, or infer native qualification from this DEV correction.
