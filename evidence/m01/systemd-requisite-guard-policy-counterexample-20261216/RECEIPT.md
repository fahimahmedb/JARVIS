# M01 — systemd prerequisite policy counterexample (DEV-only)

Date: 2026-12-16  
Status: FINDING_SYSTEMD_POLICY_LIST_VALUE_BYPASS / PARK_PR101_REVIEW_AND_INTEGRATION

## Exact subject and reused evidence

- PR #101: `m01/systemd-requisite-guard-20261216`, HEAD `bc6d8b8f2929a4e708b822c7e447108290ced89e`, base `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`, OPEN/DRAFT, no formal reviews, GitHub `mergeable=false` at recheck.
- Current `main` at recheck: `f6d7affe7d3cd1f692cb5e986c0f2e6763b5a4cb`.
- Current-main unit blob: `deploy/systemd/jarvis-oracle.service` = `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`, still containing `Requires=quant-local-model.service`.
- PR candidate unit blob: `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`; it changes that single directive to `Requisite=quant-local-model.service` and preserves `After=`. Timer blob remains `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
- Existing test script blob: `5724c552f43a2b84c587836482d40739348f7bbf`; existing receipt blob: `ddba79b9593232f21d3a88d48d0a5e6a0a076a1c`. Their reported systemd 257 parser/policy test was reused, not replayed.

## New counterexample actually executed

The published `policy_check()` rejects only exact single-value lines matching `Requires|Wants|BindsTo|Upholds=quant-local-model.service`. systemd's unit documentation allows multiple space-separated unit names in `Requires=` and `Wants=`; `Requires=` activates every listed unit.

A local scratch reproduction of the exact published predicate was run with the candidate's required `After=` and `Requisite=` lines plus this synthetic line:

```ini
Requires=telemetry.service quant-local-model.service
```

Actual output:

```text
POLICY_CHECK=PASS_WITH_PULL_IN_BYPASS
BYPASS_LINE=Requires=telemetry.service quant-local-model.service
```

This is a test-policy counterexample only. No systemd manager, `systemd-analyze`, `systemctl`, host, Oracle, model or Quant unit was invoked in this new check.

## Finding and bounded conclusion

- **Finding:** the regression guard does not reject a list-valued dependency containing `quant-local-model.service`; the baseline negative control tests only the exact one-item spelling.
- **Not found:** the current PR candidate unit itself contains no `Requires=`, `Wants=`, `BindsTo=` or `Upholds=` dependency on Quant. The one-line candidate change remains semantically consistent with the stated direct-dependency objective.
- **Scope limit:** this does not establish that no other activation path exists. Implicit `.requires/` links, drop-ins and other units were not inspected on Oracle. Host state remains UNKNOWN.
- **Decision:** retain the finding and keep PR #101 DRAFT / PARKED. Do not modify its shared branch, rebase, merge, install or activate it from this lot. A future correction should parse all dependency list members (and add a negative fixture with the model as a later list member) before independent review. No global no-activation guarantee is claimed.

## Effects and limits

No PR branch, main service file, timer, host unit, service, process, permission, token, secret, quota, STOP, deployment or activation was changed. No Oracle/Quant access or runtime test was performed. The only new execution was the isolated local policy-predicate reproduction above.

Primary documentation: https://www.freedesktop.org/software/systemd/man/latest/systemd.unit


## Follow-up: systemd parser acceptance of the counterexample

A second isolated scratch check used systemd 257 (257.9-1~deb13u1). The synthetic JARVIS unit contained all three lines:

```ini
After=quant-local-model.service
Requisite=quant-local-model.service
Requires=telemetry.service quant-local-model.service
```

Synthetic `quant-local-model.service` and `telemetry.service` units were supplied. `systemd-analyze verify --man=no` returned exit 0: `SYSTEMD_ANALYZE_VERIFY_LIST_VALUED_REQUIRES=PASS`. No `systemctl`, manager transaction, service start/stop, host, Oracle, model or Quant unit was invoked. This confirms the list-valued bypass is valid systemd unit syntax; it still does not demonstrate a runtime activation on Oracle.
