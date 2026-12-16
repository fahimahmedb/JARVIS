# M06 I7.b / I7.g — public DEV worked example: BA change impact
2026-12-16. Scope: a fully fictitious training course, no connection to real training or other projects. This is a deterministic public development case for acquiring/teaching a BA method, not a held-out final, model benchmark, skill activation, new memory or score. Base main c40178fcf47db9aa1344ee78046975927d12654a; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03; BA_L10_EXPERTISE.md 82f17b51e2e5bc41da6e91de43a1fcdceb5805ae, existing business-analysis skill a9d328a04b633bf402df4a428faba0c0e0be266f, MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc. M06 current E12/I7a receipts 13de7164497d8c5bc00ddbc865ae0f9e639400b9 and 68504a88bf5dfdad1586519b5c0d56e78ee45fbf, coordination #7778086214 reused without replay. #21 last observed #7778236611. Targeted searches BA/requirements/traceability/impact found no equivalent M06 case; M02 historical traceability review 82c3d6151d2e9ed27da6bff165bddd5cf40b3262 concerns archive recovery, not this case. Private repo pull/push true; old physical thread UNKNOWN. Own isolated evidence-only branch.
Need: BA skill's existing trace INT→need→case→oracle→proof→decision applied to a change request; avoid stale evidence with same requirement ID and unnecessary rerun where full dependency scope is genuinely unchanged. Do not treat selective test count as time saved. The fixture is small, transparent, not a generic impact engine.

Fictional spec frozen: input prereq boolean, day integer relative to fixed deadline day 0, occupied integer nonnegative, tariff STANDARD/REDUCED. All test inputs valid. R1 eligibility = prereq and day<=0; R2 place availability = occupied<capacity; R3 status = INELIGIBLE if !R1, otherwise ADMITTED if R2, else WAITLISTED; R4 reason = NEED_PREREQUISITE if prereq false, else DEADLINE if day>0, else SEAT_AVAILABLE for ADMITTED and CAPACITY_REACHED for WAITLISTED; R5 informational price in fictional units = STANDARD 100, REDUCED 60, unrelated to actual registration/payment. Dependencies R1→R3/R4, R2→R3, R3→R4. R5 isolated. Change CR-01: capacity V1=10 → V2=12; no other formula/criterion changes. Direct requirement version change R2; dependent R3/R4 must be rechecked even when their own text does not change.

Frozen test roster (id, field, inputs prereq/day/occupied/tariff, expected V1→V2):
T01 eligibility T/-1/0/S true→true
T02 eligibility F/-1/0/S false→false
T03 eligibility T/0/0/S true→true
T04 eligibility T/1/0/S false→false
T05 availability T/0/9/S true→true
T06 availability T/0/10/S false→true
T07 availability T/0/11/S false→true
T08 availability T/0/12/S false→false
T09 status T/0/9/S ADMITTED→ADMITTED
T10 status T/0/10/S WAITLISTED→ADMITTED
T11 status T/0/11/S WAITLISTED→ADMITTED
T12 status T/0/12/S WAITLISTED→WAITLISTED
T13 status F/0/10/S INELIGIBLE→INELIGIBLE
T14 status T/1/10/S INELIGIBLE→INELIGIBLE
T15 reason T/0/10/S CAPACITY_REACHED→SEAT_AVAILABLE
T16 reason T/0/12/S CAPACITY_REACHED→CAPACITY_REACHED
T17 reason F/1/10/S NEED_PREREQUISITE→NEED_PREREQUISITE
T18 reason T/1/10/S DEADLINE→DEADLINE
T19 price T/0/10/S 100→100
T20 price F/1/12/R 60→60
S=STANDARD, R=REDUCED. Expected outputs independently stipulated here before witness. Frozen traces: T01–04 R1; T05–08 R2; T09–14 R3; T15–18 R4; T19–20 R5. Execute both full suites only as DEV oracle check, not as a real retest campaign. Expected baseline 20/20 and V2 20/20. Changed actual outputs exactly T06,T07,T10,T11,T15 (5). Correct impact closure R2,R3,R4 selects 14 tests T05–18, leaves 6 candidates for reuse T01–04,T19–20, covers all 5 changed outputs and includes 9 impacted cases with unchanged output. Direct-only R2 selection 4 tests misses 3 changed outputs; remove edge R2→R3 and challenge catches missing affected tests. Preserve separate R5 price even when eligibility/admission changes. Expect 6/6 reused candidates have identical observed outputs in this known complete fixture; this is not proof dependency analysis is universally complete. Check input unchanged, invalid graph with unknown node must not certify reuse (fixture helper returns UNKNOWN, no product gate). No retest cost claim, no estimate of real model expertise, no F29/R8 promotion.

Deliver: source and result pinned, worked explanation of trace closure, counterexample and reuse conditions; optional reuse of this publicly visible case for future admitted model/skill development. No actual model, runtime, hidden/real corpus, real project, service, network during test, secrets, permissions, policy, costs, STOP, Oracle, Quant, activation, merge or ETAT mutation. No second register, no production comparator. C2 STOP/NON_EXECUTED; N4/N5 BLOCK; F24 real PARK; R8 real NON_EXECUTED.
