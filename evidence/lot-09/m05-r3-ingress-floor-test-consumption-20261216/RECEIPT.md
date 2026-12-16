# M05 — R3 ingress-floor committed-test consumption

Date: 2026-12-16  
Evidence branch: `dev/m05-independent-source-tests-20261216` (evidence-only; based on main `59d1374049d7d75dd9a47b2b3e3420bbeb46b508`)  
Verdict: `PASS_SCOPE_M05_R3_INGRESS_FLOOR_COMMITTED_TEST_3_3` / `PARK_FULL_CHECKOUT_AND_NATIVE_STAGE_PENDING_ADMISSION`.

## Exact source identities

Existing candidate branch: `dev/m05-r3-ingress-floor-guard-20261216` @ `550e92caf6dda1599ae4310b75e75e96c7e0b953`.

- R3 builder file blob: `cf07a2e909ac8b28fea16b4eb08965098677b2cb` (exact).
- Committed regression test blob: `507742e1f89ffe798e191f0a36266db0edd8910b`; local `git hash-object` recalculated the same blob ID.
- Writer source pin used for the test: `e99ea24b2a0280c46e3029e640721892ead8bc33`.
- The current evidence branch's writer path is blob `71a910acae7e7ed4ff6545a167d3e0108be38830`, not `e99ea...`; a direct source comparison confirmed the selected `final_ingress` function and `RESOURCE_MESSAGE_ID`, `INGRESS_CAP`, `STAGE_BODY_EXPECTED` assignments are byte-identical between those blobs. The test was run with the selected writer nodes extracted from `e99ea...`, not by claiming the full branch file was identical.

## Test actually executed

The committed test file `test_m05_r3_ingress_floor.py` was run in a private scratch tree with only the selected top-level AST nodes copied from the exact pinned writer and builder blobs. It was not a full checkout and did not execute either module's top-level program.

Runtime: CPython 3.13.5, Linux 6.18.64 x86_64, effective UID 0. Command:
`PYTHONDONTWRITEBYTECODE=1 python3 -I -B .../test_m05_r3_ingress_floor.py -v`

Result: 3/3 PASS (0.011 s):
- builder accepts exact measured body floor;
- builder rejects underreported root receipt;
- writer rejects underreported final ingress and accepts exact body floor.

Fragment SHA-256: writer `89aa25b59456b7524ce82fd619a58dce30b43d15910712502f795e20a4424259`; builder `2545b33468f5169906b51f859e9671f7d04c64a4971d528e83511450667c753b`; committed test `60d3fe6dd731d38c6d1b550935182269ef79b45a6a4706aa1e7861644b75b783`.

## Scope and blocker

No native stage, systemd unit, service, build, renderer, browser, network, package install, Oracle host, or stock source was touched. The local execution container contains only `/mnt/data/JARVIS-reference.md`; `/var/lib/jarvis-qual/hermes-source/.git` and any checkout under `/mnt/data` are absent. Existing stock is recorded by OWNER proof #7684236515 as Oracle path `/var/lib/jarvis-qual/hermes-source` at the pinned Hermes HEAD; that remote stock was not accessed or re-downloaded.

`BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`, and C2 `STOP / NON_EXECUTED` remain unchanged. The next native stage requires an admitted path to the already-existing pinned stock and the existing isolation envelope; do not download another archive or bypass local access controls. No code, auth, service, permission, STOP, cost, Oracle, Quant, runtime, or activation changed.
