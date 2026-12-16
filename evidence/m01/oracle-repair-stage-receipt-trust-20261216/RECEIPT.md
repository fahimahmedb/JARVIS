# M01 — Stage receipt trust guard

**Status:** `PASS_HELPER_ONLY` / `BLOCK_FULL_SCRIPT_RECHECK_AND_INDEPENDENT_REVIEW`

## Finding and scope

Follow-up to Transverse comment #7756710481, receipt blob `2b565e8ea610e13d353bbfb71c893d1645e0ee13`, on branch `support/transverse-m01-stage-receipt-trust-20261216`.

The reviewer demonstrated that a foreign-owned stage and `$STAGE/var` could allow UID 1001 to modify `oracle-stage.log`, after which the Python reader under UID 1000 accepted the altered receipt. This is an extension of the existing owner-trust root cause, not a separate independent root cause.

## Minimal correction on isolated branch

- Branch: `m01/oracle-repair-stage-receipt-trust-20261216`
- Parent reviewed candidate: `bf8700dd294a21607f097d2582e10ad04cd87556`
- Code/test snapshot commit: `45c32f0a643bf06b7c736d193583cf3ce455520c`.
- Branch head before this receipt update: `5840b9275a8c4d0826702cffa7031401cf2b91c8`.
- Current main at reconciliation: `f9f1b0ac3b14474915c5c4e118fb3c31600e6024`; compare main → branch: 29 commits ahead / 65 behind; merge base `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`.
- `deploy/oracle_m01_repair.sh` blob: `3168e059629acbfe4d36a09ba94da095307918f3`
- `tests/test_m01_stage_receipt_trust.sh` blob: `b16bbeea13de22c84c3e618ce8d6facddc4b9aa7`

The shell preflight now validates the immediate stage parent, `$STAGE`, `$STAGE/var`, and the four expected receipt files. Parent ownership must be root or caller; group/other writable parents require the sticky bit. Stage/var directories and receipt files must be root- or caller-owned, non-symlink, and not group/other writable. Receipt files remain capped at 4 MiB.

The Python reader repeats `lstat` type, owner, mode, and size checks for the stage, `var`, and each receipt. This prevents a foreign UID from replacing or modifying the stage evidence through the tested cross-UID path.

## Verification actually executed

- Local helper-only fixture, using the branch's guard and Python reader logic: **31 PASS, 0 FAIL**.
- Positive controls: caller-owned and root-owned stages accepted; root-owned sticky parent accepted.
- Challenge: UID 1001 actually appended a mutation to the foreign-owned `oracle-stage.log`; the reader and shell preflight then refused it.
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
