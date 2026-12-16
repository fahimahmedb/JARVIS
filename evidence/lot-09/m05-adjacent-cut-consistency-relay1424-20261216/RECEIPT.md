# M05 — adjacent observed cut consistency — relay 14:24 CET, 2026-12-16

FINDING_SYNTHETIC_INCOMPATIBLE_ADJACENT_CUTS_ACCEPTED / PASS_SCOPE_M05_CANDIDATE_CUT_LENGTH_CONSISTENCY / PARK_DISTINCT_REVIEW_FULL_REGRESSION_NATIVE_ADMISSION.

Main observed again ac0f098d81e931ec647296857dd318aac7a87965; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. Prior M05 strict receipt 9b30033109b8e4b9adad32aeecf7d0b449f9c977 / #7772398531 consumed without replay. Concurrent M05 #7772445519 published on the R3 candidate; physical cessation UNKNOWN, no exclusivity. No mutation of shared R3 branch c604582c2da0775ef9ae162db14d9c618f748bd8 or selected PR94.

## Exact subject and challenge

Selected PR94 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c: parser 3731b4306767f8c4592f65c8c0a6f54d77aedb56; selected native core b98e569f635597d8f5cf5a63660de4f85ee58592. Both rehashed locally before execution. Historical shared-cut receipt ad9fc2414fac109afef6a5d8a204890dd6c7b584 distinguishes intersecting constraints on a single boundary from unseen segmentation. Main producer jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56 read only: nonfinal cuts at 16384 or up to three bytes earlier to avoid splitting UTF-8. Hence adjacent nonfinal segment lengths must be 16381..16384.

New synthetic witness uses independent greedy code-point packing, not actual M04 runtime. Both adjacent constraints individually accepted, but combined excerpts force cut1=16381 and cut2=32768, implying length 16387; reverse order same. A separate pair cut1=16384, cut2=32764 implies length 16380. Current parser reports and permits raw detail in all three ordered adverse cases. No proof of production occurrence, auth bypass, or incorrect business verdict (still UNKNOWN). The fixture's source identity fields are synthetic; malformed variants deliberately inconsistent.

## Local candidate

19 added lines: maintain reachable cut positions through existing per-boundary domains and allowable segment lengths, no new dependency, no producer/reader/runtime change. Necessary consistency only; not sufficient to establish actual hidden bytes, exact greedy cutting, provenance, authentication or admission. Candidate full parser 920e255b6fe025a6c6880050775bdf6d9957e330; insertion b3bd73dec661c060e926055b508a2a243afba7fa.

## Execution

Private local Linux scratch, Node v22.16.0, TypeScript 5.8.3, no installation. Final harness ea195ecd293bfd87f7a74d0a9b62fa1d8d834734, node --experimental-strip-types adjacent-cuts.mjs baseline then candidate, exits 0/0 (PID629/656). Baseline 33/33 expected observations, including 3 adverse acceptances; candidate 33/33 expected observations (3 adverse refusals, 30 accepted controls including 16 genuine UTF-8 combinations, isolated constraints, unobserved lengths through 1 MiB). Not 66 independent fixtures or 33 defects. Initial narrower 22-check diagnostic superseded by final harness, not counted. Baseline log 7e4a859b540185d48617383d87e92fd9da008a6b; candidate log a505cb7285ceb3e556407a1869cb08972f259018. Candidate strict tsc --noEmit --target ES2022 --module ESNext --moduleResolution Bundler --lib ES2022,DOM --strict --skipLibCheck m05-consultation-core.ts m05-consultation-summary.ts exit0, empty log e69de29bb2d1d6434b8b29ae775ad8c2e48c5391.

Regression after source change, not replay of unchanged subject: exact PR94 segment-geometry.test.mjs e52522c7fe4de47d22d1c492994cbfcffa690e7e, fixture 979100eaf07db4b9183ea510e83e01c0e26cbf1e, r07-projection.json 23ceecb840435bb2d10b76d58b74192d1b6ac917 (all 3 verified by git hash-object). node --experimental-strip-types --test segment-geometry.test.mjs, PID705 exit0, 4/4 pass, log 587ab135cffad96feaa15dd7bfe9f91d10f4343f. Full historical regression, full reader/presentation integration, TSX, native build, DOM, iPhone NOT_EXECUTED for candidate. No independent review by this author.

## Decision / next

Evidence-only candidate, no change to currently selected parser or concurrent native composition. Request distinct review of necessary geometry proof and full regression on this candidate before any selection/integration decision; no extra runtime admission gate. M04 producer unchanged. Preserve four M05 BLOCKs, C01/C10 PARTIAL, F21/F22 PARK and C2 STOP/NON_EXECUTED. No host, Oracle, real project, service, permission, deployment, paid resource, STOP or activation touched.
