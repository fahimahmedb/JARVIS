# M01 receipt — Oracle stage log parent/path guard

- Lot: M01-ORACLE-STAGE-LOG-PARENT-GUARD-20261216
- Status: PASS exact-blob syntax and maintained regression / PARK full staging pipeline.
- Parent: PR #116 exact branch head `dde5a516e4c880ddae68fec956998a06b04602cc`.
- Branch: `m01/oracle-stage-log-parent-guard-20261216`.
- Original script blob: `fbcb63445f8167806409d407e107c1891eff878e`.
- Corrected script blob: `2f3428b761e0d488baba1c89fcc433bb1a407d6b`.
- Maintained test blob: `fb9a22f4933913b20ce8ef9e902875a6cf59ecab`.

## Finding

The original `deploy/oracle_stage.sh` executed `mkdir -p var` and then opened the fixed log path `var/oracle-stage.log` through `tee` without validating the parent, `var`, or an existing log file.

A synthetic source-slice reproduction created a stage directory whose `var` was a symlink to an outside scratch directory. `mkdir -p var` accepted the symlink and the `tee var/oracle-stage.log` path wrote the log outside the stage directory. This was an isolated local fixture, not an Oracle or project path.

## Minimal correction

- Check the staging directory's parent owner and write/sticky-bit properties.
- Create absent `var` with mode 0700.
- Reject symlink/non-directory `var`, foreign owner, and any directory mode other than 0700.
- Reject an existing `oracle-stage.log` symlink or non-regular file.
- Reuse an existing log only if owned by EUID and exact mode 0600.
- Fail closed; do not silently chmod or chown existing objects.

## Verification

The exact corrected script and maintained test were reconstructed locally; `git hash-object` matched both Git blobs byte-for-byte.

Linux x86_64, Bash 5.2.37, UID 0 in disposable scratch:
- `bash -n` exact script: PASS.
- `bash -n` exact test: PASS.
- Maintained test against exact script: exit 0.
- 13/13 scenarios PASS, covering safe creation/reuse, symlink/non-directory/writable var, untrusted/sticky parents, symlink/nonregular/permissive log, and foreign ownership of parent/var/log.

## Limits

Only the extracted `M01_STAGE_LOG_PARENT_GUARD` function was executed. The full Oracle staging script was syntax-checked but not invoked. No actual model call, HTTP request, workspace creation, staging write, Oracle host, SSH, sudo, systemd manager, Quant service/process/timer, permission, token, credential, deployment, merge or activation was touched.

The check does not claim to prevent same-UID concurrent mutation between validation and opening the log. Full stage pipeline and host qualification remain PARK.

Decision: `PASS_EXACT_BLOB_STAGE_LOG_PARENT_AND_SYMLINK_GUARD_13_13` / `PARK_FULL_ORACLE_STAGE_PIPELINE_AND_HOST_QUALIFICATION`.
