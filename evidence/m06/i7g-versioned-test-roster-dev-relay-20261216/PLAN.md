# M06 I7.g — transfer preparation: changing a test roster in a fictitious game
2026-12-16. Public DEV worked example only, unrelated to any real game/project, no hidden/final corpus. New material relative to first BA capacity-change example: requirement dependencies and test roster/contracts now evolve; reuse decisions must account for both, not just closure on a static graph. Same method applied in a distinct fictional domain, not evidence that a model has transferred a skill. Base main c40178fcf47db9aa1344ee78046975927d12654a; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03; BA_L10_EXPERTISE.md 82f17b51e2e5bc41da6e91de43a1fcdceb5805ae, skill business-analysis a9d328a04b633bf402df4a428faba0c0e0be266f, MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. First lot ffd1f55eb608d5ccd3b60f7b20c7b9595c2eae8b / receipt e3caea4849b346c60b3e571fe05ac92f04b5c122 reused without replay. #21 last observed #7778365196; no interference with M04 planned T03 study. Exact branch-name search negative, private repo pull/push true, physical predecessor UNKNOWN. Own isolated evidence-only branch.
Frozen fictional rules: G1 score=2*stars both versions; G2 key gate (keys>=2) only V1, removed V2; G3 V1 status LOCKED_SCORE if score<10, otherwise LOCKED_KEYS if !G2, otherwise OPEN; V2 status LOCKED_SCORE if score<12 otherwise OPEN (no key gate); G4 unchanged mapping LOCKED_SCORE→COLLECT_STARS, LOCKED_KEYS→COLLECT_KEYS, OPEN→READY; G5 cosmetic palette NIGHT→DARK else LIGHT both; G6 V2 only, progress remaining = max(0,(12-score)/2). Inputs stars/keys nonnegative integers, theme DAY/NIGHT. V1 edges G1→G3, G2→G3, G3→G4. V2 edges G1→G3, G3→G4, G1→G6. Direct changed identities G2 removed, G3 modified, G6 added. Affected union closure G2,G3,G4,G6; G1/G5 not affected by these requirement changes.
Frozen roster V1 (id, req, stars/keys/theme, oracle version, expected); V2 inherits all unless noted:
T01 G1 0/0/D O1 0
T02 G1 5/0/D O1 10
T03 G2 0/1/D O1 false — retired V2
T04 G2 0/2/D O1 true — retired V2
T05 G3 4/2/D O1 LOCKED_SCORE
T06 G3 5/2/D O1 OPEN — V2 LOCKED_SCORE
T07 G3 6/1/D O1 LOCKED_KEYS — V2 OPEN
T08 G3 6/2/D O1 OPEN
T09 G4 5/2/D O1 READY — V2 COLLECT_STARS
T10 G4 6/1/D O1 COLLECT_KEYS — V2 READY
T11 G4 4/0/D O1 COLLECT_STARS
T12 G5 0/0/D O1 LIGHT
T13 G5 0/0/N O1 DARK
T14 G5 1/0/D O1 LIGHT — V2 input theme N, expected DARK, same id
T15 G1 7/0/D O1 14 — V2 oracle identity O2, same input and expected 14; O1/O2 are stipulated different test contracts using equivalent arithmetic here
T16 G5 3/0/D O1 LIGHT — retired V2
V2 additional:
T17 G6 4/0/D O1 2
T18 G6 7/0/D O1 0
T19 G1 8/0/D O1 16
D=DAY, N=NIGHT. 16 tests per version; expected outputs frozen before witness, same author. Execute both full suites in scratch solely to challenge the method. Check V1 16/16 and V2 16/16, retained changed outputs exactly T06,T07,T09,T10,T14. Proper current selection = T05–11,T14,T15,T17–19 (12), reuse candidates T01,T02,T12,T13 (4), retired T03,T04,T16 (3). Requirement-only selection on current roster affected union (9) misses T14 (input/output changed), T15 (oracle contract changed), T19 (new test of unchanged requirement). ID-only reuse would falsely retain changed results among T06,T07,T09,T10,T14. Current roster/new/retired/changed-contract status must be distinct; affected unchanged outputs still selected. Compare exact field/input/oracle/expected contract; baseline PASS stipulated by actual fixture result, not enough without compatible identity and conditions. Additional negative control: withdraw historical T13 evidence from supplied baseline map (simulated missing proof, not a deletion of actual result) -> rerun T13, reuse only T01,T02,T12; no evidence imputation. Missing declared requirement or unknown graph node -> UNKNOWN, no reuse disposition. Verify input unchanged. The union closure is a conservative technique in this complete fixture, not a proof all real changes/edges are known or generic minimum test set.
Deliver exact witness, result and worked explanation; no changes to thresholds/criteria, no production engine/registry/skill activation or evaluation. No model, actual game, real project, hidden corpus, runtime, network during test, secrets, rights, policy, costs, STOP, Oracle, Quant, activation, merge or ETAT mutation. C2 STOP/NON_EXECUTED; N4/N5 BLOCK; F24 real PARK; R8 real NON_EXECUTED.
