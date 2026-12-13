# M06 — F16 native memory gate / isolation, DEV only

## Identity and evidence

- Upstream Hermes commit: 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
- tools/memory_tool.py blob 4de9814df1449113d7344445c740febade5440f1; exact _gate_or_stage excerpt 1030 ASCII bytes, Git blob f3784a4d76d1e51f0afdd0f4e8d6f130db9819fc (independent hash of connector-retrieved excerpt and script assertion).
- tools/memory_tool_store.py blob 026759acd4609ab2213ae89253e93a34d9b739e7.
- Script memory_gate_probe.py blob 6761fe62c9c384b89c397e5072615f780ff0914c; raw log memory_gate_probe.log blob 5b79156c5590466da1d4a94b4a8fd202970ccae7, both read back from GitHub matching local git hash-object.
- Local Linux Python 3.13.5 PID596, exit0; exact excerpt compiled/executed with inert imports, decision, staging, store and error adapters. No native store write, live profile, secret, real project, network call, or actual approval-module failure.

## Executed observations

5/5 assertions characterize behavior, not five security passes. Import missing and import broken (injected ModuleNotFoundError and RuntimeError): returns None, no evaluate/stage call. Allow returns None after evaluation. Deny returns success=false. Stage returns success=true/staged=true; no store operation executed. The native caller _memory_tool statically treats None from _apply_write_gate as permission to proceed with a store call. This is a fail-open branch in the excerpt, not proof of an exploitable production condition or real unauthorized write.

## Scope / snapshot (static, NOT_EXECUTED)

get_memory_dir resolves get_hermes_home()/memories per call; _path_for maps only memory/user to MEMORY.md/USER.md. The path alone establishes profile scope, not independent project isolation within one profile. load_from_disk (store lines 222–257) populates a frozen snapshot after threat scanning; format_for_system_prompt (657–660) returns that snapshot, not live disk state. Removing an entry on disk is therefore not sufficient evidence of revocation of a previously built prompt. No cross-project disclosure or session-revocation test executed here.

## Decision and minimal next admission criterion

REUSE Git canonical facts and admitted controller/authority. Do not treat native write_approval as sole authority, staged success as durable write, or frozen memory as current authorization. Keep native memory mutation and project-data recall unadmitted until the existing M03/M04 boundary proves fail-closed behavior on unavailable approval, authorized project scope, and stale-session denial/revalidation; preserve STOP and do not weaken existing guards. No new memory system, no active config/skill change, no patch to upstream, no promotion. Explicitly qualify disabled host/tool/provider paths rather than infer universal isolation from a single flag. F17 semantic recall remains PARK absent a demonstrated gap. No final F16 or R8 claim.

## Continuity

Independent of F24 pending explicit historical cession 7677598533; no ARM/AMD/Mac claim. M02 R3 diagnostic does not admit real model; C2 remains separate. M05 owns its gateway delta, M03 owns authority and runtime. No extra cost, no asynchronous task. Reviewer distinct; PR #28 remains DEV draft. Next action when eligible: consume terminal F24 evidence or run exact prepared native bench after cession/permissions; model-dependent paired qualification only after M02 admission with held-out evaluator and intact guards.
