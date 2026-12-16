# M01 — fresh-base stage candidate (DEV only)

Decision: PASS_SCOPE_STAGE_FRESH_BASE_BLOB_COMPOSITION / PARK_REVIEW_AND_FULL_ORACLE_STAGE_PIPELINE.

Main parent: ac0f098d81e931ec647296857dd318aac7a87965; main tree: 328e383fd8efc9e485e876f69f0177aa8ed62c41.
Source: PR #121 @ 9915960aa244d7acc0412faa25c4db380a7d7f1d; tree 3d91f1fa1f82be4fd01bfd0f6fd0f258cb073b05.
PR #116 @ dde5a516e4c880ddae68fec956998a06b04602cc.
Common ancestor 23c222c0f35469c5dc1853d95865d6403aeaaad7; tree 0f74fae77ca90357ad2ba82dd70846d7ebfba8e7.
PR116 mergeable=false, 12 ahead/55 behind observed; PR121 21 ahead/55 behind vs pinned main. No conflict in the nine non-ETAT paths: exact ancestor and main entries equal by blob and mode (including absence); both old branches untouched. Reuse the nine existing Git blobs at mode 100644 on pinned main and preserve the current ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. No workflow files in pinned tree.

Stage source main 35697c2cf5fc9790af9027d8b5b4eba3f239aa81; combined candidate 2f3428b761e0d488baba1c89fcc433bb1a407d6b. Comparing PR116 and PR121 source text: five initial lines and 99 trailing lines identical, including the complete no-Quant-reactivation guard. The two maintained test blobs remain e37d37dd0f5a0d10f01a2a11f02180393d886ffe and d283f47ed6a49722ab13d9e1199486c997df28a5. Existing exact-blob receipts are reused, not rerun: PR116 guard 8 markers on its parent source; PR121 log guard 14/14 on final source. No claim that both tests were executed against this composed branch or that a full script ran. No exploit reproduction. Actual source tree names correct the ETAT transposition: stage log-parent RECEIPT.md blob 4e6714e8a193860d06ffc4112044666793786b5c; TEST.log blob 02c631bf5bd9f6c383b1a1e84453869c2e589ff3.

Oracle connector reports quant-p0-targer OFFLINE (last seen 15h ago); Mac online, not substituted. Live services and bootstrap witness UNKNOWN. No SSH, systemctl, model, stage/repair script, runtime, permission change, STOP change, merge, activation, real project or paid action. Old chat status UNKNOWN. Only separate DEV Git candidate; no automatic promotion. Next: distinct review of fresh-base candidate, benign maintained tests in an admitted environment when needed, and Oracle read-only state on actual availability. Preserve all original PRs and existing gates.
