# M06 — F29 native skill usage telemetry boundary (DEV only)

2026-12-14, reprise OWNER after #7711302154. Main observed d461e7755253bf934fec71fb81566965f31ea1f1; PR28 parent aff55778a5ad3c24954cf8d9243165753e2b4a9f. Distinct from previous resolver, renderer, dedup and deps probes: exercise the registered handler's usage calls together with the native sidecar mutation and dedup bodies. No repeated PR49/50 tests, no model, no real skill or project access.

## Exact inputs and actual execution

Upstream NousResearch/hermes-agent pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Three complete source texts retrieved and Git blob SHA1 independently recalculated in JS (SHA1 abc vector verified), then excerpts reconstructed locally and rehashed before execution:

| Source / full blob | Excerpt / Git blob |
|---|---|
| tools/skills_tool.py 1c065f7faa73f27da69441fa7042ad67104f571f | wrapper.py 1617B d6f7f9d01c25df992cb939ced755ee87e6bcf806 |
| tools/skills_tool_dedup.py ee11cf05cd3231d07a3da5b67dbd1b64488eb88d | dedup.py 1998B d25c41699c9f048982ac1e147acbe648c9cd26a7 |
| tools/skill_usage.py 032c17eb0d0a53a83108d66e6ab25df4af208b06 | usage.py 7872B 5d82faca31ac9879d389ad649cbc8403a4f0f550 |

Candidate.md = unchanged F29 skill 486d74b7c5712d8c886bd9a8dfe87f3d5599a795 (2023B). Four pins verified. Linux local Python3.13.5 PID458, env -i HOME/TMPDIR private, python -I -B probe.py, exit0. Real scratch JSON sidecar, native flock and real atomic replace/file fsync via explicit non-native writer adapter; skill_view return adapter reading the exact candidate (not native resolver/parser or actual model prompt); home, provenance, background-review=false, lifecycle receiver adapters; no native lifecycle registry or external hook invoked. Audit hook denies process/socket operations, no attempts observed; not an OS sandbox proof. Source modules not fully imported. The second-write error is injected in adapter, not an observed OS failure. No runtime or intellectual qualification.

## Seven observations

- Full handler response increments view_count and use_count, writes twice, emits loaded to fixture receiver even though no model runs. No agent-created marker conferred.
- Identical repeat in same task returns unchanged stub; sidecar bytes, writes and events unchanged.
- Fresh task AND session in same home share the name-keyed sidecar, counts 2/2 and reused=true.
- Separate fixture home/task starts at 1/1; prior sidecar unchanged.
- Fixture patch_generation=1 (not native patch) produces reuse_after_patch=true on a full load of the unchanged exact candidate, without a model or evidence of useful transfer.
- Corrupt JSON sidecar remains byte-exact, no write or lifecycle event; handler still returns full success.
- Failure injected only on second write leaves view_count=1, use_count=0, no event and full success.

7/7 expected observations, 7 fixture reads, 10 attempted writes, 4 captured lifecycle events, zero denied process/network attempts. All candidate copies byte-identical; internal fixture root removed and absence asserted. This is not seven security guarantees and not a count of intellectual uses.

## Decision and next action

REUSE existing candidate 486d74b7... and appariement B/B+skill #7678948208/#7678969606, no new registry, no candidate edit. Fresh session/cache alone does not establish independent telemetry state. For first admitted pair, use existing isolated run roots with equivalent starting sidecar/config and no automatic curator/reviewer mutation or external lifecycle effects; if the chosen loading path writes, capture native sidecar changes and real emitted body separately from quality. Do not remove protections or load extra tools in only one arm. If actual prompt delta/side effects cannot be isolated, attribution remains BLOCK/UNKNOWN; no generic gate on beta. Native use/view/reused/reuse_after_patch counts and handler success are observability only, never proof of application, semantic correctness or measured gain; an absent hook/count does not prove no full result. R8 remains NON_EXECUTED and gains UNKNOWN. No new product patch warranted by this witness (behavior expected). F24 real restore and actual M02/M03/M04 admission separate. PR50 review still distinct; no self-approval. No main/ETAT, active skill, authority, hôte, model, cost or activation changed.

## Reproduce

Archive reproducer.json.gz.b64 blob de33c92400524564fd5bdd9be0b90b515a69312a (4433B, SHA256 041c53037f71b4ccb4bcdbbe3661d29d6565669aea175c613926eb5a0761b882). Decode base64/gzip/JSON as UTF-8 data only. Members probe.py Git blob 938844c5047d896706b89a4c7b2480f1ebe78629 SHA256 07fba9ed6084076fad495f4157f4ea9d231d1ca87dd708e615655891de147f7c and probe.log blob 5fc839752bf3f0bbe7f33d64532edd3cd7aca785 SHA256 5c028ebbdee7d9d09a99695fa8c5f614b666683bdffb5ef7b3061cb271af49a7. For source excerpts, select ranges from full pinned sources from start marker inclusive to end marker exclusive, rstrip each, join with two LF, final LF:
- wrapper.py: def _skill_view_with_bump( -> two LF then registry.register( followed by LF and four spaces name="skill_view".
- dedup.py: _skill_view_tracker: -> LF def release_replaced_skill_view.
- usage.py: ten ranges (each start as below -> LF plus end): def _skills_dir() -> def _read_lines(; def _now_iso() -> def _parse_iso_timestamp; def _int_or_zero( -> def activity_count(; def _empty_record() -> def _backfilled(; def _load_usage_strict() -> def load_usage(; def save_usage( -> def get_record(; def _locked_update( -> def seed_record_if_missing(; def _mutate( -> def _set_field(; def _bump( -> def telemetry_provenance(; def _emit_skill_lifecycle( -> def bump_patch(.
- candidate.md: copy exact SKILL.md from PR28 at fe32ec8aa451d26fc1c26113f867a8ae6b39e8c0, same receipt-skill-native-candidate path. Verify all four pins, create home and tmp subdirs mode0700 in private scratch, launch env -i HOME=<scratch>/home TMPDIR=<scratch>/tmp PATH=/usr/bin:/bin LANG=C.UTF-8 python3 -I -B probe.py. No external dependencies.
