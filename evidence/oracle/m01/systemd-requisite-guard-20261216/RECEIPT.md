# M01 — systemd prerequisite without implicit Quant activation

Date: 2026-12-16
Status: PASS_SCOPE_SYSTEMD_REQUISITE_GUARD / NO_CHANGE_REQUIRED_TIMER / PARK_ORACLE_RUNTIME_ADMISSION

## Scope and baseline

Independent defensive configuration lot for the JARVIS Oracle wake unit. No overlap with PR #100 (.gitignore), M01 GGUF PR #89, or the active M01 timing/projection/cgroup workstreams.

Base `main`: `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`.
Baseline unit blob: `deploy/systemd/jarvis-oracle.service` = `e51f3c0b0c79c14136cf5a3c15171c80fdeea22b`.
Baseline contained:
- `After=quant-local-model.service`
- `Requires=quant-local-model.service`

Systemd's official unit documentation states that `Requires=` activates the listed unit when the configuring unit is activated. `Requisite=` instead does not start the listed unit and fails the current start if that unit is not already active; it should be paired with `After=` for ordering:
https://www.freedesktop.org/software/systemd/man/latest/systemd.unit

This matters because OWNER's current decision prohibits reactivating the Quant units without a new OWNER decision.

## Minimal correction

Branch: `m01/systemd-requisite-guard-20261216`.
Change commit: `dca26a7a1e7e9135cf846dba9e16d582a275e533`.
Candidate unit blob: `b3f65fccc6a8e5fd0e68586d4ad6d53a6ac86187`.

Exactly one directive changed:
`Requires=quant-local-model.service` → `Requisite=quant-local-model.service`.
`After=quant-local-model.service` remains. The timer was not changed; its blob remains `0e25a087894f8f706ddac059f0e830633ba0b5ed`.
All service identity, environment, filesystem, namespace, capability, address-family, network, CPU, memory, timeout and umask hardening directives were preserved.

## Test actually executed

Scratch-only, no project checkout or host interaction. Runtime used: systemd 257 (257.9-1~deb13u1).

- Test script: `evidence/oracle/m01/systemd-requisite-guard-20261216/test_systemd_requisite_guard.sh`, blob `5724c552f43a2b84c587836482d40739348f7bbf`, SHA-256 `48ebdee0bf194cb1a90dd3493e6f656ba4ce181bffae3e6e370bc833c6ad7241`.
- Output: `evidence/oracle/m01/systemd-requisite-guard-20261216/stdout.log`, blob `51eb8b851c47b38752aa7f3255e3d0aab47110bc`, SHA-256 `3bbf0cb0d18583324b2f38c9c7132bf4706f8a9ca0fec4e74c1fd5b889903afa`.
- Candidate policy: PASS.
- Negative control: restoring the original `Requires=` line was rejected by the policy check.
- `systemd-analyze verify`: candidate service + timer + synthetic dependency parsed successfully; baseline service also parsed successfully (the change is semantic, not a syntax repair).
- Existing hardening directives: preserved.
- No `systemctl`, service start/stop/enable/disable, network call, Oracle host, model, or Quant service action was executed.
- Published service/timer/test blobs were re-read and matched the scratch inputs used for the test.

## Limits and decision

This is a static unit-file correction and parser/policy test. It is not a runtime transaction test on Oracle and does not prove that no other path can start Quant. It only removes this unit's direct pull-in dependency: if the model unit is inactive, the JARVIS wake unit should fail its prerequisite instead of starting it. If the legacy model unit is active, `Requisite=` can still permit the wake; no such state was checked or changed here.

No host unit, timer, service, model, process, permission, token, secret, quota, deployment, runtime, Oracle or Quant state was touched. No activation or spend.

Decision: keep candidate on the isolated branch; do not install or activate it. Main integration/review remains pending.

## Publication correction record

A first draft of the test script was published with over-escaped shell sequences (`fac4eb08ebfbefdeb534564f478b296ebcc87e88`). The post-publication reread exposed the defect before relying on its output. That draft is superseded and is not the tested artifact. The corrected script blob `5724c552f43a2b84c587836482d40739348f7bbf` was then run against the exact published service and timer blobs; the terminal output above is from that corrected run. No product/runtime action occurred during the correction.
