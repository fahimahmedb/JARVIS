# M03 — S08 consumer boundary for R08 probe continuation

**Verdict:** \`CONNECT_AT_CALLER_BOUNDARY_ONLY\` / \`PASS_SCOPE_M03_S08_CONTINUATION_STATIC_CONSUMER_REVIEW\` / \`NO_CHANGE_REQUIRED_IN_S08_ADAPTER\` / \`PARK_ADOPTION\`.

## Exact sources

- Main base: \`03549909144c30fbf7551e6e5c5078b7496fa24f\`; no main or ETAT write.
- R08 claim #7735747051 terminalized by #7735977557: support commit \`75688b0d4584c2b28d0e35bcb1198a9532f4d3e7\`; receipt blob \`74111ad6d991bd7f18ee92eedbb97614273ea43c\`; archive blob \`302e01753ed006b8022ee85b339d0f41f353cba4\`; compressed SHA256 \`2bccff3938d5aa42b607555fa8b440b81b2221483ba66c20c8acdeeef245775e\`; extracted \`continuation.py\` blob \`704aace5ec42e290f47d6919a81938ffa947d08d\`.
- Exact allocation dependencies GET-verified at parent support \`25bb4f221ac9ec5f18338d8b64a6d2cc4acafd49\`: \`allocation.py\` \`5795b50a376c60c7147ca0478fb3d7b0c7f659f7\`; \`advise.part\` \`b3b8d85f997850d3cd2a18e8b76b035e40b7fd20\`; \`fits.part\` \`9aef856069c49b918a21ca397510c40e4c308f1b\`; \`frontier.part\` \`4a16bcdf9e9f1130f099b506c0a7a401d07b8600\`; \`helpers.part\` \`aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4\`.
- Existing M03 S08 recourse adapter: \`m03_keyed_recourse.py\` blob \`5df7a56c295822879563129b1e7dee3b43048c2c\`; its receipt blob \`39bb55754967944ce615ceabba553c57e24070b0\`; upstream Astra \`strategy.py\` blob \`f7317e0d44448d75efd19e7cf4bfe7b6d6202592\`.
- M03 S08 requirements: \`02_BESOINS.md\` blob \`7518571772fd10f4e139e791abcfb44eb21eda7e\`; \`03_SFD.md\` blob \`99a8fec59204f49cb4bcb69516afae1b39f4db23\`.

## Consumer contract comparison

R08 \`resume_probe\` is a pure resource-continuation projection. It recomputes the prior probe choice, checks scope/signature/bit, verifies reported spend is within cap and that \`after = left - spent\`, preserves reserve, restricts worlds while retaining \`?\`, adds the probe signature to the returned history, decrements depth, recomputes future advice, and reports \`future_guarantee\`, \`net_from_before\` and \`prior_floor_preserved\`. The caller must attest the source, current scope and actual spend/fee.

M03 S08 \`compare_recourse\` has a different input/output contract: total final utilities from the same origin, a per-commitment switch-cost matrix (including sunk loss), one keyed signal, and a \`by_commitment\` result. \`None\` forbids a transition; staying costs zero. It does not accept a receipt, resource vector, reserve, history or remaining horizon.

**No direct adapter is valid.** R08 returns an aggregate continuation guarantee and future allocation advice, not a per-commitment utility/switch-cost matrix or \`by_commitment\`. Converting the scalar to a commitment table would invent missing alternatives and lose same-origin semantics. The safe connection is only at the existing caller boundary: authenticate/validate the receipt and actual usage, persist idempotent state, use R08 to project remaining resources/worlds/horizon, then separately supply complete same-origin utility and switch-cost evidence to M03 S08 if a strategic recourse decision is needed. A false \`prior_floor_preserved\` is a replan signal, not an instruction to switch.

## Material limits

- \`scope\` is caller-attested string equality; the receipt has no receipt ID, nonce, idempotency key, snapshot ID or persisted consumed marker. Repeating the same inputs can reproduce the same advice. No anti-replay or transaction is proven.
- The helper checks arithmetic and caps but does not authenticate that the physical spend/fee actually occurred. No runtime, tool, host, permission or caller admission is proven.
- The helper always returns \`execution_authorized=False\`; it is not a dispatcher, queue, registry, solver replacement or controller.
- R08's 256-case local witness and two \`?\` branches are cited, not rerun. Its independent implementation review remains due; this M03 review is consumer compatibility only.
- Existing M03 S08 recourse remains DEV-only; M02 real qualification/admission remains a prerequisite to activation.

## Executed static check

Python 3.13.5 isolated subprocess, exit 0. Exact Git blob pins checked for both candidate and M03 adapter; AST checks verified the seven receipt fields, two allocator calls, S08 adapter's keyed inputs, absence of per-commitment output in the continuation projection, absence of replay identifiers, and no authority/side-effect imports. This is a static contract check, not a runtime or numerical test.

Reproduce by extracting \`continuation.py\` from the R08 archive and fetching the M03 adapter at the main base above, then:

\`\`\`sh
python3 -I -B consumer_boundary_check.py continuation.py m03_keyed_recourse.py
\`\`\`

No product code, main, ETAT, PR, Oracle, Mac/AMD host, Quant service, model, real project, cost, activation or blocked/STOP replay changed.
