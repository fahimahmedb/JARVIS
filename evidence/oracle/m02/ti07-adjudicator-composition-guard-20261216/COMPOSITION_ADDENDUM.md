# M02 — TI07 adjudicator composition addendum

Date: 16 December 2026  
Status: \`PASS_SCOPE_TI07_ADJUDICATOR_COMPOSITION_BINDING_FIXTURE\` / \`PASS_SCOPE_TI07_CALLER_RATER_ID_SUBSTITUTION_CLOSED_IN_SCRATCH\` / \`UNKNOWN_TRUSTED_AUTHOR_REGISTRY_AND_REAL_HUMAN_PROVENANCE\` / \`PARK_ADOPTION_PENDING_TRUSTED_IDENTITY_EVIDENCE\`

## Scope and exact sources

Evidence-only follow-up to the M02 adjudicator/rater input-binding challenge. No TI07 source or candidate is changed.

- Prior challenge branch: \`m02/ti07-adjudicator-rater-binding-challenge-20261216\`, HEAD \`bc26363c5ef9c3ec41b2d02b5f113c79f24f0a51\`, receipt blob \`6d06c41d133fbb0c09b98a2e83373bc887ddb466\`.
- Candidate branch: \`m02/ti07-human-reference-candidate-failclosed-types-v2-20261216\`, HEAD \`1ac466ed98819fa6485bfa2ac348f2571d4ffef5\`.
- Exact candidate copy: \`candidate_v2.py\`, Git blob \`479a92f544d2ce5149132dbba5d636347e3179bd\`, SHA-256 \`2d0c851ada311e4aa005c533160f7c164a5f38f6da5538ae8323c60aa9785970\`.

The probe AST-loads only \`good_sha\`, \`id_set\`, \`rater_guard\`, and \`adjudicator_guard\` from the exact candidate copy. The candidate's existing 38-case fixture block is not rerun.

## Scratch-only composition

The wrapper performs these steps in one function:
1. Run \`rater_guard(raters, author_ids)\`.
2. Stop and return its UNKNOWN disposition unless it returns PASS.
3. Derive \`validated_rater_ids = [r["id"] for r in raters]\` from the records just validated.
4. Call \`adjudicator_guard(adjudication, validated_rater_ids, author_ids)\`.

There is no caller-supplied \`rater_ids\` parameter. The prior decoy-ID input that made an overlapping adjudicator pass is therefore unavailable through this composition function.

## Test plan and actual execution

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.  
Command: \`python3 -I -S -B composition_probe.py\`.  
Result: exit 0; 13/13 expected outcomes matched.

- Distinct third rater: PASS.
- Third rater overlapping either validated rater or the supplied author list: UNKNOWN.
- Prior uncomposed helper with decoy rater IDs: false PASS reproduced; composed helper using validated IDs: UNKNOWN.
- Duplicate or unhashable rater IDs, invalid/empty author registry, and missing third-rater record: structured UNKNOWN.
- No-disagreement case: PASS.

## Material limitations retained

Two negative controls deliberately remain accepted by this scratch wrapper:

1. If the caller supplies a decoy \`author_ids\` registry, an actual candidate author can be presented as the third rater and the helper returns PASS. The composition binds rater IDs but cannot authenticate the author registry.
2. Syntactically valid all-zero SHA-256 qualification receipt strings are accepted. Hash syntax does not prove receipt existence, authenticity, human identity, qualification, blindness, or independence.

Therefore the composition closes only the specific caller-supplied rater-ID substitution gap. It does not qualify human raters, authenticate candidate authors, or establish a trusted identity registry.

## Evidence artifacts

| File | Git blob | SHA-256 |
|---|---|---|
| \`candidate_v2.py\` (inherited exact source copy) | \`479a92f544d2ce5149132dbba5d636347e3179bd\` | \`2d0c851ada311e4aa005c533160f7c164a5f38f6da5538ae8323c60aa9785970\` |
| \`composition_probe.py\` | \`19c216d95b4941c7fd2f2ee2471389056189f675\` | \`7da3db2b43597d6bfb46a7d0b053b1cd34144b08e241057e0cfa5aee14aace7a\` |
| \`composition-run.log\` | \`78ef111134a40b8d1469bf76717f7b8fe9f7fae8\` | \`ec922296e9676d95b698cbb539bf014b9dfaac9d5124563b3501e56704e48b83\` |

## Decision and limits

- \`PASS_SCOPE_TI07_ADJUDICATOR_COMPOSITION_BINDING_FIXTURE\`.
- \`PASS_SCOPE_TI07_CALLER_RATER_ID_SUBSTITUTION_CLOSED_IN_SCRATCH\`.
- \`UNKNOWN_TRUSTED_AUTHOR_REGISTRY_AND_REAL_HUMAN_PROVENANCE\`.
- \`PARK_ADOPTION_PENDING_TRUSTED_IDENTITY_EVIDENCE\`: no candidate/source patch or adoption.
- No real human, model, runtime, endpoint, network, final/holdout, Oracle, Quant, project, permission, service, threshold, cost, or activation was used.
- C2 remains **STOP / NON_EXECUTED**. No hidden or refused work was accessed or replayed.
- No distinct human reviewer or formal APPROVE is claimed.
