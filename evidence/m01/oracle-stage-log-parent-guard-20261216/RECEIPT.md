# M01 receipt — Oracle stage log parent/path guard

- Lot: M01-ORACLE-STAGE-LOG-PARENT-GUARD-20261216
- Status: PASS exact-blob syntax and maintained regression / PARK full staging pipeline.
- Parent: PR #116 exact branch head `dde5a516e4c880ddae68fec956998a06b04602cc`.
- Branch: `m01/oracle-stage-log-parent-guard-20261216`.
- Original script blob: `fbcb63445f8167806409d407e107c1891eff878e`.
- Corrected script blob: `2f3428b761e0d488baba1c89fcc433bb1a407d6b`.
- Maintained test blob: `e37d37dd0f5a0d10f01a2a11f02180393d886ffe`.

## Finding

The original `deploy/oracle_stage.sh` executed `mkdir -p var` and then opened the fixed log path `var/oracle-stage.log` through Bash process substitution `exec > >(tee var/oracle-stage.log) 2>&1` without validating the parent, `var`, or an existing log file.

An exact process-substitution reproduction in a disposable scratch stage directory with `var -> outside/` confirmed that `mkdir -p var` accepted the symlink and the original `tee` redirection wrote the log outside the stage directory. Result: `EXACT_PROCESS_SUBSTITUTION_SYMLINK_COUNTEREXAMPLE=PASS`; output SHA-256 `cac968ef09dfe5f105ab656301f347efe566d7a830b6a1de83702c6f2f10e3c0`. No project or Oracle path was used.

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
- 14/14 scenarios PASS, covering safe creation/reuse, exact tee process substitution, symlink/non-directory/writable var, untrusted/sticky parents, symlink/nonregular/permissive log, and foreign ownership of parent/var/log.
- The guarded tee test waited for the fake/local process-substitution child and confirmed the resulting log is inside private `var`, mode 0600.

## Limits

Only the extracted `M01_STAGE_LOG_PARENT_GUARD` function was executed. The full Oracle staging script was syntax-checked but not invoked. No actual model call, HTTP request, workspace creation, staging write, Oracle host, SSH, sudo, systemd manager, Quant service/process/timer, permission, token, credential, deployment, merge or activation was touched.

The check does not claim to prevent same-UID concurrent mutation between validation and opening the log. Full stage pipeline and host qualification remain PARK.

Decision: `PASS_EXACT_BLOB_STAGE_LOG_PARENT_AND_SYMLINK_GUARD_14_14` / `PARK_FULL_ORACLE_STAGE_PIPELINE_AND_HOST_QUALIFICATION`.
