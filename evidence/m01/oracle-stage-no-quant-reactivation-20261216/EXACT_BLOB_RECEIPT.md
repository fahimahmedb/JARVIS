# M01 addendum — exact-blob regression for Oracle stage Quant no-reactivation

- Lot: M01-ORACLE-STAGE-QUANT-NO-REACTIVATION-EXACT-BLOB-TEST-20261216
- Parent candidate: PR #116, branch `m01/oracle-stage-no-quant-reactivation-20261216`.
- Staging script blob: `fbcb63445f8167806409d407e107c1891eff878e`.
- Maintained test blob: `d283f47ed6a49722ab13d9e1199486c997df28a5`.

## Result

The exact staging script and maintained regression test were reconstructed in a clean local scratch directory. `git hash-object` matched both Git blob IDs byte-for-byte before execution.

Environment: Linux x86_64, Bash 5.2.37, Python 3.13.5.

- `bash -n` on the exact staging script: PASS.
- `bash -n` on the exact maintained test: PASS.
- Maintained test against the exact staging script: exit 0.
- Exact four-unit read set and order: PASS.
- All four Quant units individually active: each blocks with exit 2.
- Empty state, active timer, failed service and failed state read: each blocks/fails closed.
- The fake `systemctl` rejects every command except `show`; no mutating invocation was observed.

Eight named PASS markers were emitted. This upgrades the prior test-only source-slice evidence to exact-blob syntax and maintained-regression evidence for the bounded Quant gate.

## Limits

Only the extracted `M01_QUANT_NO_REACTIVATION` marker function was executed, with a disposable fake `systemctl` first in `PATH`. The complete Oracle staging script was syntax-checked but never invoked. Its HTTP request, model calls, test suite, workspace creation, staging log writes, and other pipeline effects were not exercised.

No actual Oracle host, SSH, sudo, systemd manager, service, timer, Quant process, model, network request, stage path, claim, permission, token, credential, deployment, merge or activation was touched. No lock against concurrent external activation or current Oracle/Quant state is claimed. Full stage pipeline and host qualification remain PARK.

Decision: `PASS_EXACT_BLOB_ORACLE_STAGE_QUANT_NO_REACTIVATION_REGRESSION` / `PARK_FULL_ORACLE_STAGE_PIPELINE_AND_HOST_QUALIFICATION`.
