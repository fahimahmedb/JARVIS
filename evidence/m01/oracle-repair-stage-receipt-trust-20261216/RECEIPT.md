# M01 — Stage receipt trust guard

**Status:** `PASS_HELPER_ONLY` / `BLOCK_FULL_SCRIPT_RECHECK_AND_INDEPENDENT_REVIEW`

## Finding and scope

Follow-up to Transverse comment #7756710481, receipt blob `2b565e8ea610e13d353bbfb71c893d1645e0ee13`, on branch `support/transverse-m01-stage-receipt-trust-20261216`.

The reviewer demonstrated that a foreign-owned stage and `$STAGE/var` could allow UID 1001 to modify `oracle-stage.log), after which the Python reader under UID 1000 accepted the altered receipt. This is an extension of the existing owner-trust root cause, not a separate independent root cause.

## Minimal correction on isolated branch

- Branch: `m01/oracle-repair-stage-receipt-trust-20261216`
- Parent reviewed candidate: `bf8700dd294a21607f097d2582e10ad04cd87556`
- Current branch head at receipt creation: `9c5334863e203feb4ac52ee9094bc7bf2a284de4`
- Current main at reconciliation: `da9c2fa1474981eb1f2ceae596a7e8f14683c876`; branch is 24 commits behind main.
- `deploy/oracle_m01_repair.sh` blob: `3168e059629acbfe4d36a09ba94da095307918f3`
- `tests/test_m01_stage_receipt_trust.sh` blob: `daa036d63c80708602a3aeecabebf5598ec735e5`

The shell preflight now validates the immediate stage parent, `$STAGE`, `$STAGE/var`, and the four expected receipt files. Parent ownership must be root or caller; group/other writable parents require the sticky bit. Stage/var directories and receipt files must be root- or caller-owned, non-symlink, and not group/other writable. Receipt files remain capped at 4 MiB.

The Python reader repeats `lstat` type, owner, mode, and size checks for the stage, `var`, and each receipt. This prevents a foreign UID from replacing or modifying the stage evidence through the tested cross-UID path.

## Verification actually executed

- Local helper-only fixture, using the branch's guard and Python reader logic: **30 PASS, 0 FAIL**.
- Positive controls: caller-owned and root-owned stages accepted; root-owned sticky parent accepted.
- Negative controls: foreign stage, foreign `var`, foreign receipt owner, foreign parent, caller-owned writable parent, group/other-writable directories/files, symlinked stage/`var`/receipt, and receipt over 4 MiB all refused.
- `bash -n` passed on the helper-only fixture.
- See `TEST.log` for the exact output.

## Limits — do not overclaim

- The committed test file was authored but **not executed against the complete repository script** in this environment.
- Full `bash -n` of the complete repair script was not executed here; the helper-only syntax check is not a full-script syntax proof.
- The repair script itself was not run. No Oracle host, Quant service, systemd unit, model, network, token, permission, installation, or activation was touched.
- Same-UID concurrent replacement remains outside the demonstrated guarantee; the Python reader uses path-based `read_text()` after `lstat`. Root is treated as trusted.
- Only the four fixed receipt filenames are validated; no general-purpose stage framework was introduced.

## Decision and next step

`PASS_SCOPE_STAGE_RECEIPT_TRUST_GUARD_HELPER_ONLY`; `BLOCK_FULL_SCRIPT_RECHECK_AND_INDEPENDENT_REVIEW`.

Next: execute the committed test file against the exact full script in an authorized isolated development environment, then obtain independent review of this exact branch head. Do not execute the repair, contact Oracle, or activate services.
