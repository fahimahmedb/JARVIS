# M01 — Stage receipt trust guard

**Status:** `PASS_HELPER_ONLY` / `BLOCK_FULL_SCRIPT_RECHECK_AND_INDEPENDENT_REVIEW`

## Finding and scope

Follow-up to Transverse finding #7756710481, receipt blob `2b565e8ea610e13d353bbfb71c893d1645e0ee13`, on branch `support/transverse-m01-stage-receipt-trust-20261216`.

The reviewer demonstrated that a foreign-owned stage and `$STAGE/var` allowed UID 1001 to modify `oracle-stage.log`, after which the Python reader under UID 1000 accepted the altered receipt. This is an extension of the existing owner-trust root cause, not a separate independent root cause.

Transverse's later proposal #7756985161 explicitly identifies the producer/reader EUID equality assumption. The actual producer EUID on the Oracle stage remains UNKNOWN; no live stage metadata was inspected.

## Minimal correction on isolated branch

- Branch: `m01/oracle-repair-stage-receipt-trust-20261216`
- Reviewed parent candidate base: `bf8700dd294a21607f097d2582e10ad04cd87556`
- Code/test snapshot commit: `749dde7b078ea87f65cbfaa9e708955ec90a6d6a`
- Source blob: `0b0f9df85358e13f1c2345301c7737cccec4d261`
- Test blob: `107f1154ad149661b7e248106378602973be2427`
- Current main at reconciliation: `e420efe665f51d82172257ed97c5cf03d3ac821c`; compare main → branch: 32 commits ahead / 75 behind; merge base `ba0e05b868fd31e590a2e0458db3c1aee9e4152f`.

The shell preflight validates the immediate stage parent, `$STAGE`, `$STAGE/var`, and the four expected receipt files. Parent ownership must be root or caller; if group/others can write, the sticky bit is required. **Stage root, `var`, and receipt files must be owned by the reader's EUID exactly**; group/other write and symlinks are refused; receipt files remain capped at 4 MiB.

The Python reader repeats `lstat` type, exact-EUID owner, mode, and size checks for the stage, `var`, and each receipt. Root-owned stage evidence is accepted only when the reader itself runs as root. The prior root-or-caller allowance for stage/var/files was narrowed after reviewing Transverse proposal #7756985161.

## Verification actually executed

- Local helper-only fixture using the branch's guard and Python reader logic: **33 PASS, 0 FAIL**.
- Positive controls: caller-owned stage accepted; root-owned stage accepted only when reader EUID is root; root-owned sticky parent accepted with caller-owned stage.
- Negative controls: root-owned stage under EUID 1000, foreign stage/var/receipt owner, foreign parent, caller-owned writable parent without sticky, group/other-writable directories/files, symlinked stage/`var`/receipt, and receipt over 4 MiB all refused.
- Challenge: UID 1001 actually appended to a foreign-owned `oracle-stage.log`; the UID 1000 shell and Python guards then refused the stage.
- `bash -n` passed on the helper-only fixture. See `TEST.log`.

The previous Transverse static review #7757049899 applies to the earlier branch HEAD `464481185b7360a3d203b2dbabb9284eed50f15f` and earlier root-or-caller policy; it is **not** a review of this stricter exact-EUID revision.

## Limits — do not overclaim

- The committed test file was authored but **not executed against the complete repository script** in this environment.
- Full `bash -n` of the complete repair script was not executed here; the helper-only syntax check is not a full-script syntax proof.
- The actual stage producer EUID and real Oracle stage metadata remain UNKNOWN. The new guard enforces producer/reader EUID equality; if the legitimate producer uses a different UID, it fails closed until an explicit, evidenced producer identity is bound.
- The repair script itself was not run. No Oracle host, Quant service, systemd unit, model, network, token, permission, installation, or activation was touched.
- Same-UID concurrent replacement remains outside the demonstrated guarantee; the Python reader still uses path-based `read_text()` after `lstat`. Root is trusted only when it is the actual reader EUID.
- Only the four fixed receipt filenames are validated; no general-purpose stage framework was introduced.

## Decision and next step

`PASS_SCOPE_STAGE_RECEIPT_TRUST_GUARD_HELPER_ONLY`; `BLOCK_FULL_SCRIPT_RECHECK_AND_INDEPENDENT_REVIEW`; `UNKNOWN_PRODUCER_EUID`.

Next: obtain independent review of this exact stricter branch head, then execute the committed test file against the complete script in an authorized isolated development environment. Do not execute the repair, contact Oracle, or activate services.
