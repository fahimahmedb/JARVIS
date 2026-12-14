# R07 — PASS_SCOPE_R07_NATIVE_DISPATCH_OWNER_REVOCATION_DEV_ONLY

## Scope and input
Third independent integration lot. Actual native Hermes scoped registry at upstream 750c82d8c6ea29fe0d431cd71d4baef86692eb64 (9 exact blobs matching PR73, including registry cdb33762d9fdf370ddba65d7f7445e7403ab9d7f) → actual M04 controller 044a820bccb84ff87db9744c21e6953feddf1538 → actual M06 independent verifier, with M03 V2 admission guard and real SQLite synthetic owner rows. Reuse first R07 harness e30238a07dc6e455c3da9828216b6805d07a0494 and manifest 9b77f444a778ecabd923cf2f8896f32accafcee8 from 1a60858651e8cba7849a81a91dbd33135853f270; previous lot 83bb40b1f81b1e5c8fdf7e733c3bf147965b2001. Tested source main 865568f67a10a3562f85413b6ddfcb12fed7e417; branch base 29f7710d4752f3cd7a3d9fc5927bde3b921fa438 differs only in AGENTS. No replay of PR73: here M03 V2 guard reads the changed admission row during native dispatch after controller result is ready but before native handler returns.

## Execution and result
Mac private scratch, Python 3.13.7 / SQLite 3.50.4; process PID 59241, wrapper 59227, exit 0 at 2026-12-14T22:54:09.482311Z, 1 distinct method ran 6.405 s, wrapper 7.180 s, 28/28 source pins before and after.
- Nominal native dispatch produced independently verified receipt, 4 pages, 23 local synthetic GETs.
- On second dispatch a test-only boundary wrapper sets actual synthetic owner row terminal after actual controller result is ready, before native publication.
- Native handler returns DOCUMENT_READ_REFUSED; independent verification also refuses. 27 GETs at revocation (4 legitimate reads before it), not claimed zero across entire second dispatch.
- Restore owner row started; raw guard true but latch false. No additional GET after restoration, registry dispatch and escaped reader refuse.
- Native scoped registration removed; only 2 intentional owner fixture writes; logical owner restoration (physical SQLite bytes can change), board unchanged, 3 identity children reaped, own fixture removed.

## Evidence and reproduction
Archive blob ac0a759acd82eed52ec03309f4b5d27cf1446860, gzip SHA256 83936a449052f82edffb1039c8ea3abf917523b46bc7077f8b67931391002c8c, base64 text 6309 bytes. Decode base64, gunzip JSON and base64-decode each value, verify Git blob IDs:
- test_r07_native.py: `281fbfa33896f62718999f2a1e15332dc7548403`
- terminal-native.log: `709a7f7580a740816efe19c1320693b567c09c6e`
Use first lot archive/manifest and exact pinned Hermes release files (9 pins in native script). Use own isolated mode-0700 DEV directory and private HOME/TMPDIR/XDG_CONFIG_HOME/HERMES_HOME, then run python3 -I -B -u test_r07_native.py with cwd work. No model or real credential needed. No separate product code or durable native registration installed.

## Limits / consumer
DEV only: local synthetic project Git and synthetic local gh subprocesses, real SQLite guards, real controller/registry/verifier, three real local identity subprocesses with synthetic Linux identity callbacks on Darwin; STOP/reconciled fixture booleans. Python audit guard is not an OS sandbox. Not a real native M03 worker-bound admission, not Oracle/model/iPhone, no real project access, no durable production publication. T04 BLOCK, T03 NON_EXECUTED; no promotion or authority change. M03/M04/M06 can consume evidence; independent review and actual admitted identity remain required. R07 neither merges nor changes owner branches or ETAT.