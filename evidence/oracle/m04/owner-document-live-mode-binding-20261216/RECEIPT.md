# M04 — OWNER document LIVE mode / transport binding

**Verdict:** `PASS_SCOPE_FUNCTION_FRAGMENT_ONLY` / `BLOCK_FULL_PACKAGE_TESTS` / `NO_LIVE_ACCESS`.

## Identity

- Base `main`: `b4e79f12dfe741778e3d834f93ed2b221efc1664`.
- Candidate branch: `m04/owner-document-live-mode-binding-20261216`.
- Code commit: `5c7fd439acfe19ef6e855cd2078eeb5bbcc0c7b0`; `jarvis/owner_document.py` blob `10e6a0f0b7c88a60cfd190b66230a43121e104a7` (base blob `d799b845013d5b5e3c98d4a777f6da9523e5ee24`).
- Test commit: `b19262479042d3e0f4dd2a9e404651e1b66d7d73`; `tests/test_m04_owner_document.py` blob `45af0ac5915700a45b8aa2e80db405a901761386` (base blob `af06d721bf04eec34b2c72b150189f68d5e92118`).
- Pre-patch witness: `prepatch_witness.py`, expected Git blob `df8dd1d573709110941dcef48e95bd1769526edf`, SHA-256 `ed1a08a1e5274adeb2bbfbe73948a19afb7cc2e5772153d18f66adb1d03b40d0`.
- Post-patch witness: `witness.py`, expected Git blob `b7ffc7e486403f849d475cf5d39fcbfc596e86e9`, SHA-256 `37571703f4cf965891c3f3fa4effe8c3571fd6f0ee7468c475d0b0b43f7ded7b`.
- Terminal: `terminal.log`.

## Finding and correction

The original `inspect_documents(..., mode="LIVE_GITHUB_GET_ONLY")` accepted a caller-selected mode string and derived `remote_freshness` from that string without binding it to the reader transport. A local `GitMemory` reader therefore emitted `PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY` in the pre-patch function-fragment counterexample.

Minimal candidate correction: when LIVE mode is selected, require a `GitHubDocumentReader` whose injected `_get` is a `GhReadOnlyGet` instance. Otherwise refuse with `OWNER_LIVE_TRANSPORT_REQUIRED`. One regression test was added for the local-reader counterexample.

## Tests actually executed

- Environment: CPython 3.13.5.
- Pre-patch: the exact control-flow fragment, with imported data helpers and `GitMemory` reader stubbed, reproduced the false LIVE freshness label.
- Post-patch: 5/5 assertions passed. Local and capture readers refused in LIVE mode; local and historical modes retained `NOT_ESTABLISHED_BY_THIS_COMMAND`; a type-only synthetic GET adapter passed the transport-type check.
- No production package import, full test suite, or `py_compile` of the full package was executed.

## Limits / non-claims

- The synthetic `GhReadOnlyGet` is only a type stand-in. This witness does not validate `/usr/bin/gh`, executable provenance, OWNER UID, token scope, private HOME, network policy, or the real `inspect_live` path.
- The guard prevents local/capture readers from being accidentally labelled LIVE; it does not independently prove credential permissions or runtime admission. Existing `_trusted_live_gh` and OWNER preflight remain required.
- `tests/test_m04_owner_document.py` and full package regressions remain `NON_EXECUTED`; candidate is not integrated or promoted.
- T03 remains `NON_EXECUTED`; T04 remains `BLOCK_REAL_M04_ADMISSION`. No project-real access, token handling, GitHub network request, service, Oracle, Quant, permission, STOP, activation or cost change occurred.

## Next action

Run the maintained owner-document test and relevant package regressions on the exact checkout when an authorized local DEV checkout is available; reconcile the candidate with current main before any integration decision. Do not run the live OWNER pilot or treat this receipt as admission.


## Concurrency / current main reconciliation

At the later read-only reconciliation:
- Current `main`: `0b03292630b07324793accaf47f5e86b0f090f81`.
- Since candidate base `b4e79f12dfe741778e3d834f93ed2b221efc1664`, six commits advanced `main`; the compare reports only `ETAT.md` changed. Current main still has the original owner-document source/test blobs `d799b845013d5b5e3c98d4a777f6da9523e5ee24` / `af06d721bf04eec34b2c72b150189f68d5e92118`. No source/test overlap was observed.
- Separate M04 activity was observed at issue #21 comment [#7755531916](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7755531916), 16 December 2026 01:14:08 UTC, reporting the distinct `m04/gh-elf-interpreter-guard-20261216` branch at HEAD `689c27f893aaf23ccb89f950914f4cc6edf76825`. This is a different file scope. The old M04 chat's current activity/cessation remains `UNKNOWN`; this work does not claim takeover.
- `ETAT.md` was deliberately not changed, to avoid competing with the existing M04 thread. This branch is a separate DEV candidate and is not integrated.
