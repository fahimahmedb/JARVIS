# M05 — R3 minimum ingress accounting guard

**Verdict:** `PASS_SCOPE_M05_R3_INGRESS_FLOOR_GUARD_DEV` / candidate-only. This receipt does not authorize or qualify a native build.

## Exact subjects

- Parent candidate: `dev/m05-r3-stage-acceptance-guard-20261216` @ `924dbb48a6aae47e8d8f03d07be07bc9310ba695`.
- New isolated branch: `dev/m05-r3-ingress-floor-guard-20261216`.
- Stage writer before/after: blob `59e07e43be4a9b857d0101dab88d324345d9b3fe` → `e99ea24b2a0280c46e3029e640721892ead8bc33`.
- R3 builder before/after: blob `cdd71b729870e45bba3776a525f11920918da024` → `cf07a2e909ac8b28fea16b4eb08965098677b2cb`.
- New regression test: `test_m05_r3_ingress_floor.py`, blob `507742e1f89ffe798e191f0a36266db0edd8910b`.
- Prior 12-case regression test was not modified or rerun.

## Finding — source-level counterexample

The stage writer's `final_ingress` checked only that the final systemd ingress counter did not regress below the sampled counter and did not exceed the 95,000,000-byte cap. It did not require the counter to cover the network response bodies independently measured by the child.

The child log records `PASS_STAGE_ARCHIVES 56942892`; the stage receipt records `body_expected = 56942892`. However, the R3 builder accepted any nonnegative `ingress` up to the cap, without comparing it to `body_expected`.

A synthetic counterexample was executed against the exact relevant function logic and receipt shape:
- final journal ingress `0`, sampled ingress `0` → producer returned `0`;
- root-owned receipt `ingress = 0`, `body_expected = 56942892` → consumer returned the pinned source hash and accepted the receipt.

This is a measurement-integrity gap in the candidate guard, not evidence that the actual host counter was underreporting.

## Minimal correction

1. Stage writer defines `STAGE_BODY_EXPECTED = 56942892` and rejects `final_net < STAGE_BODY_EXPECTED` with `FINAL_INGRESS_BELOW_EXPECTED_BODY`.
2. The stage receipt uses the same constant for `body_expected`.
3. R3 builder requires `body_expected <= ingress <= STAGE_INGRESS_CAP`, after validating the exact expected body size.
4. New AST-based regression tests cover producer rejection at one byte below the floor, producer acceptance at the floor, consumer rejection below the floor, and consumer acceptance at the floor.

## Executed verification

Environment: Linux, CPython 3.13.5, root-owned temporary directory with synthetic UID 994 / GID 987 files.

- RED counterexample: both producer and consumer accepted a synthetic zero-byte ingress counter despite the 56,942,892-byte measured body.
- GREEN: `python3 -I /tmp/m05-ingress-floor-check/evidence/lot-09/m05-native-terminal-boundary-20261213/r3-stage-acceptance-guard-dev/test_m05_r3_ingress_floor.py -v` — 3/3 PASS, 0 failures.
- `python3 -I -m py_compile` on the local minimal source excerpts and test harness — exit 0.
- The local AST fixture used the exact relevant function bodies copied from the versioned source blobs. It was not a full Git checkout and did not execute the committed test file against the complete repository. The committed test is designed to extract those functions from the exact files in a normal checkout; full-checkout execution remains UNKNOWN.

Local minimal AST fixture SHA-256:
- stage writer excerpt: `05f333df44cb95187c506f4741c068d7fc395fe769be267e818bb0e84dfcb97b`
- builder excerpt: `01c3e0fa66a758652c271a2c09748e49f1252020440c1cf16ec27bd2359baba0`
- test harness copy: `4046d338e44a873357d875bec165d5e4e143bb7c5a0fe8890150fffb815231b2`

## Explicit non-execution and limits

No stage preparation was replayed. No systemd unit, network, package install, protected stock, local host scratch, renderer, React/Vitest, WebKit/Safari, simulator or physical iPhone was executed. No product source, PR94, main branch, runtime, service, auth, permission, STOP, cost, deployment or activation was changed.

The four M05 blockers remain unchanged:
- `BLOCK_M05_BUILD_AUTHORIZED_PATH`
- `BLOCK_LOCAL_BROWSER_POLICY`
- `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`
- `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`

## Next admissible action

Only after the existing authorized build path and already-pinned local stock are genuinely accessible: verify the exact source pins against the stage receipt, then run the R3 phases once under the existing envelope and collect their own terminal receipts. Do not bypass EACCES or replay the earlier preparation.
