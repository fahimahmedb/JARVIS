# M03 — native read authority alternative (2026-12-14)

Base cb88fa540bc5c52d3120e99322d6558c3caf9e5d. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Objective: find an existing independent read path for the exact protected owner receipt, without new authority, R4, STOP, real projects or host access.

## Executed contrast
Exact native gateway/session_teammate_waits.py blob 157317a9eac9131f1d38254241709e617fb46421 and bots/delivery_status.py blob bfeefe7ba4ef419dcaf31e8caaef4571f2eedc47, plus native_admissions.sql blob 24fc7ecb94ed238ce9f4f8662084f736e009555a (JARVIS). Retrieve these three pinned inputs beside the reproducer, then run python test_native_read_candidate.py in a disposable local scratch. The script verifies their Git blob hashes. Executed locally, PID445, Python3.13.5, SQLite3.46.1, pipeline exit 0/0. Six contrasts PASS; fixture removed; target files byte-identical across every read. Real SQLite and exact modules, synthetic profiles/identities/authority/roster/persistence interfaces explicitly doubled. No real admission or permission proven.
- Script 4a803b50fa442f25d0dafb22ebb8310133a3acf2
- Terminal bda8bab124f49c543d15bee47865ef79f920cdfb

A live Kanban receipt alone is not listed. Complete responses coincide for valid queued vs absent row, different principal/request, and terminal vs claimed delivery with absent row. Retry follows a different receipt without exposing its identity. Scope filter and missing capability refusal work on fixture. REJECT bot_delivery.list as authority for the exact original durable admission. It remains a legitimate delivery status projection.

## Other native surfaces inspected (source, not execution)
- session_active_list.py 4de92e3fbb36d3f6527340c83bb26800e69d8778: session status projection, not exact receipt; session_live_listing.py 8352fa978ae7a641f36ded6c143bd8b291e498ca masks pending entries, not independent durable proof.
- persistence_assembly.py b4d27648b9c014c1e1318f17a4b787cef5bfbf7f L258–293 and _holder.py 5ba985b0a26cdcf66e5ecca7aaac93e7cbe14770 L478–520: local mode=ro does not supply independent OS read permission. Prior 0600 proof remains applicable.
- _admission_store.py 655789823f05aa1aad8ab3c5b5e13b052f91aab1 L121–132: internal get/find, not an independently authorized endpoint. find filters principal, not the existing strict callback's cross-principal ambiguity check.
- runtime_bootstrap.py 59c2cc4a8e312f61684ca570c4bb709cca937f9e: interactive purpose includes create/read/submit/control/approve/respond, not a narrow receipt-read grant. No grant minted or redeemed.
- Prior receipt/attach/resolve rejection remains unchanged (#7706356949). These findings are scoped to inspected surfaces, not an exhaustive proof of absence.

## New downstream consumption — REUSE, not rerun
M04 commit 0358ec107d1ddad7a72c660a2baaade648f91f26 receipt blob 2ca00534e8b1b44adb405d4084a4a6bc73869ca7 and terminal b087b855bc35a0815bc783a6e1ed2f39775749b8 directly read. PID740, 1/1, 10.498s: during local child 856, identical-byte owner DB replaced with different inode; child -9, no projection. Restoration yields receipt True but latch remains False. Eight GET fixture children and three authority children reaped. This is actual local consumption of M03 guard, NOT native independent controller admission nor real GitHub access. No rerun.

## Decision
BLOCK remains on independent admitted controller with protected exact owner receipt (including WAL), authentic identity pin and STOP/reconciliation. No alternative inspected here changes admission. R4 host NON_EXECUTED and frozen (#7697932440); no replay of prior proofs, no new permissions, cost, project access, service or main/ETAT mutation. Next: consume existing authenticated receipt boundary if genuinely admitted, with exact identity and independent protected read; otherwise PARK. No new architecture.
