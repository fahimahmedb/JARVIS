# R07 — PASS_SCOPE_R07_NATIVE_INFLIGHT_GET_REAPED_DEV_ONLY

## Input and new boundary
Fourth distinct lot, not a replay of earlier nominal, cached-receipt or pre-publication tests. Source main 865568f67a10a3562f85413b6ddfcb12fed7e417; support base 29f7710d4752f3cd7a3d9fc5927bde3b921fa438. Actual Hermes registry 750c82d8c6ea29fe0d431cd71d4baef86692eb64 and M04 controller 044a820bccb84ff87db9744c21e6953feddf1538, M03 V2 guard. Reuse first harness and manifest from 1a60858651e8cba7849a81a91dbd33135853f270 and third native harness 281fbfa33896f62718999f2a1e15332dc7548403 from 1c440904a2bc497734c828fd65853549bf809569. Only disposable synthetic GET executable extended with PID marker, 8-second sleep and completion marker; no pinned source modified. Owner thread changes actual synthetic SQLite admission only after observing live child (signal zero, not termination).

## Executed evidence
Mac, Python 3.13.7 / SQLite 3.50.4; test PID 59421, wrapper 59407, actual GET child 59459. Exit 0 at 2026-12-14T22:55:51.625683Z; 1 method 2.565s, wrapper 3.494s; 28/28 source pins before and after.
- Owner terminal while child alive; transport raised GH_CONTROLLER_REVOKED, native handler returned DOCUMENT_READ_REFUSED.
- Child absent via ProcessLookupError after dispatch; no completion marker; no test termination signal. Measured 0.065s from pre-write timestamp to dispatch return (one local observation, not a latency guarantee); 12-second GET timeout was not reached. Exactly one GET.
- Restore owner row started; raw guard true but controller latch false; native and escaped reader refuse; no additional GET.
- Scoped native registration removed, only two intentional owner fixture writes, logical restoration, board unchanged, three identity children reaped and own fixture removed.
- No M06 method rerun here: third lot covers independent verifier, this lot covers live transport cancellation.

## Evidence/reproduction
Archive blob 30190c2cd7cd4cf4716162a09196eae36f4de441, gzip SHA256 c6bfd1b63238c7c57f049900763405cc2075e0fc32ea8e9bf285c97a6a071cda, base64 text 5305 bytes. Decode base64, gunzip JSON and base64-decode each value, verify Git blob IDs:
- test_r07_inflight.py: `5f79961a69c540a2932966e6eeef487a937e337a`
- terminal-inflight.log: `f317dac21df081b43f006bfab0a4d5c17c10ba69`
Stage first and third harness/manifest and exact pinned source blobs in a fresh private mode-0700 DEV directory as described by their receipts. Run python3 -I -B -u test_r07_inflight.py with cwd work and clean private environment. No network, real credentials or production writes.

## Limits and consumers
Local synthetic Git/gh/SQLite; actual native registry, M04 controller and M03 guard, real process lifecycle; Linux identity callbacks synthetic on Darwin. No real worker admission or OS sandbox claim. T04 BLOCK, T03 NON_EXECUTED unchanged. No model, Oracle, project, iPhone, activation, merge, or owner branch changes. M03/M04 consume after review; no authority promotion.