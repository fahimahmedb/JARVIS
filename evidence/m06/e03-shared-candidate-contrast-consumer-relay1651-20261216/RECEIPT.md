# M06 — E03 joint shared-candidate contrast, consumer receipt
2026-12-16. PASS_SCOPE_M06_E03_JOINT_CONTRAST_DESCRIPTIVE_COUNT_RECONCILIATION / FINDING_GAP_REDUCTION_ALONE_NOT_SELECTED_SUCCESS / PARK_PRODUCT_ADOPTION_AND_REAL_E03 / UNKNOWN_AUTHENTICATED_SHARED_IDENTITY_AND_EXECUTION_ATTESTATION.

Base observed main ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03, MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. Exact branch-name search immediately before publication showed only the R08 producer. Physical predecessor remains UNKNOWN; independent arithmetic/read-only work, no shared runtime or replay.

Producer support/r08-e03-shared-candidate-contrast-relay1645-20261216 @ 269a28df3614096d2ae13ebd39ed4c844519ae70. Re-fetched PLAN.md at 3271d3e3ddc089de86b67d03623e8884f1d71189 blob 79e53d1e57069ae107a58cadf8bfdfb598c25d91, witness.js at 11fc9730a4da6b92b1366d4c506e9bfb26f34f23 blob 8bd9ca475fd50cae094ebf821557ba6a8300161e, RESULT.json at terminal commit blob 2f4c775d955e58c7c5375cb0c0c12c2f3361248f. Compare plan to terminal: 2 ahead / 0 behind, witness and terminal only. Git commit timestamps 15:50:57Z / 15:51:22Z / 15:51:36Z; terminal reports start 15:51:31.055Z, elapsed 4583 ms, normal V8 return, nine checks passed, 10 malformed fixtures. Source and plan blob references match API readback; trusted execution clock and actually executed bytes are not independently attested. No producer witness was executed by M06.

M06 independent count arithmetic actually executed in V8 scratch (no producer import): for a fixed union of k labeled candidates, membership is A-only/B-only/both. Ordered arm-pair count including selected elements is q(k)=k*3^(k-1)+4*k*(k-1)*3^(k-2), second term zero at k=1. Multiply by C(n,k) and 3^k for ternary maps, 4^k for the sum of binary completions. Identical arms contribute C(n,k)*k*3^k; disjoint arms C(n,k)*k*(k-1)*2^(k-2)*3^k (zero at k=1). Totals over n=1..4:
| n | comparisons | completions | identical | disjoint |
|---|---:|---:|---:|---:|
|1|3|4|3|0|
|2|132|232|24|18|
|3|3060|7020|144|378|
|4|55200|164944|768|5292|
|Total|58395|172200|939|5688|
4/4 counts agree with producer RESULT.json. These are deterministic coverage counts, not independent samples. The producer's 4791 sharper cases and exhaustive vector parity remain reported, not independently rerun. The witness enumerates canonical-order subsets rather than every permutation; this suffices for the stated set-based estimand, not an order-sensitive policy.

Source-derived argument: possible (s,o) pairs for a fixed nonempty arm are (0,0) all fail; (0,1) selected fails and some other passes; (1,1) selected passes. Joint compatibility against fixed labels and shared unknown assignments is necessary and sufficient for these pairs under stipulated common verdicts. For identical pool and selection, the contrast is exactly (0,0,0) even if both outcomes remain unknown. No causal inference or model performance follows.

Consumer boundary: do not rank policies on deltaGap alone. Analytical synthetic example (not a product test): A={x}, B={x,y}, both select x; x=F,y=P. Then s_A=s_B=0, o_A=0,o_B=1, g_A=0,g_B=1; vector A-B=(0,-1,-1). Apparent smaller gap in A is caused by lost opportunity, not selected success. Retain all three components, exact pool/candidate identity, actual resource budget and comparison context; do not score UNKNOWN as an observed failure. This extends, and does not replace, M02's existing receipt c23f8728a012fc26e3d3c62bc0e200dde5839f7c (opportunity distinct from success). Equal scope/id strings alone are not authenticated shared verdict custody; no joint tightening without that premise.

Decision: reuse producer terminal and consume its descriptive contract; no source patch or new scoring gate. M02 retains E03 protocol and any future same-scope identity/qualification decision. Real E03, product adoption, and qualification PARK; C1 BLOCK, C2 STOP/NON_EXECUTED, N4/N5 BLOCK. No actual model, masked/real corpus, project, Oracle, Quant, runtime, permission, credential, service, STOP, cost, activation, merge, or ETAT mutation. Role-consumer review by same connected GitHub principal, not independent formal approval. Next useful action only on a genuinely new M02/R08 contract or admitted mission result; do not repeat enumeration/count checks.
