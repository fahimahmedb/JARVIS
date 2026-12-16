# M01 addendum — exact-blob regression for Quant no-reactivation

- Lot: M01-REPAIR-NO-QUANT-REACTIVATION-EXACT-BLOB-TEST-20261216
- Parent candidate: PR #119, branch `m01/oracle-repair-no-quant-reactivation-20261216`.
- Corrected script blob: `65f17d19403439826d592f718d1c622aad336bb7`.
- Maintained test blob: `a8330535a9f6fb0008b13a6b19b0cbbb9fdc9078`.

## Result

The exact corrected script and maintained regression test were reconstructed in a clean local scratch directory. `git hash-object` matched both Git blob IDs byte-for-byte before execution.

Environment: Linux x86_64, Bash 5.2.37, Python 3.13.5.

- `bash -n` on the exact script: PASS.
- `bash -n` on the exact maintained test: PASS.
- Maintained test against the exact script: exit 0.
- Exact four-unit read set and order: PASS.
- All four Quant units individually active: each blocks with exit 2.
- Empty state, active timer, failed service and failed state read: each blocks/fails closed.
- The fake `systemctl` rejects every command except `show`; no mutating invocation was observed.

Eight named PASS markers were emitted by the maintained test. This upgrades the prior source-slice-only evidence to exact-blob syntax and maintained-regression evidence for this bounded gate.

## Limits

Only the extracted `M01R_QUANT_NO_REACTIVATION` marker function was executed, with a disposable fake `systemctl` first in `PATH`. The complete repair script was syntax-checked but never invoked. No actual model call, stage path, claim, benchmark, sudo, real systemd manager, Oracle host, SSH, Quant process/service/timer, permission, token, credential, deployment, merge or activation was touched.

This does not prove a lock against concurrent external activation, current Oracle/Quant state, or safety of the rest of the repair pipeline. Full pipeline and host qualification remain PARK.

Decision: `PASS_EXACT_BLOB_BASH_SYNTAX_AND_QUANT_NO_REACTIVATION_REGRESSION` / `PARK_FULL_REPAIR_PIPELINE_AND_ORACLE_HOST_QUALIFICATION`.
