# M06 — E03/D04 consumer reconciliation (2026-12-16)

Verdict: PASS_SCOPE_M06_E03_SOURCE_PINS_WRAPPER_AND_TERMINAL_RECONCILIATION / NO_CHANGE_REQUIRED_TO_FIXED_SINGLE_LOOK_CONTRACT / PARK_SEQUENTIAL_PEEKING_AND_ADOPTION / UNKNOWN_EXECUTED_PAYLOAD_INDEPENDENT_REPRODUCTION.

## Scope and anti-overlap
Main observed 750e573d2d42a0fa229253eb722f3e03333820ee, ETAT blob 4b344313e07b6df5be135bc492f6c2196671c619. Last M06 issue #21 comment 7753757847 at 23:49:04Z; no later M06 comment in the inspected timeline. Old chat physical state UNKNOWN; no global quiescence asserted. This distinct evidence-only consumer lot consumes the newly published R08 terminal 7754027346 (00:02:12Z), for claim 7736426917 and intake 7738693665. No replay of producer computation or inspection of hidden corpus/holdout.

## Primary objects actually fetched
R08 support commit 73b0ca1d95a0c861077af1771d81f2d9363ae9ea: only four evidence paths in commit metadata. Receipt 98a8c3796583c876ad4b5bf335cfc1c284d57674, manifest 6c8b4c716cbf203e098935228df8d3525fe30a48, terminal f960a01704d077aa91347ed9892c679ab25fe8c1, witness wrapper 29c1e0dcb19c12dbcb3466328e7c2c8106f16038.

At Astra snapshot 44661d5efa3892cd41492a4eeab87c9da9242ea4, all five manifest paths were fetched and their Git blob IDs compared programmatically directly against parsed manifest (5/5):
- phase3/astra3/learning.py 01d6f0934e1c2d515c58b54c8775603e1eee2336
- phase2/astra2/evidence.py 137383196ff4c4dc61f27bf937859edf06decdf5
- phase2/astra2/strategy.py 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e
- phase3/tests/test_learning.py 827c428ea9885c7d107eb1bbe186a7202a163d05
- phase3/LEARNING.md b5f3148e1ada840e91f304f68c9958d967e27c85
Two initial manual-copy comparisons of the strategy pin were false negatives due to transcription, resolved by direct manifest parsing; no source discrepancy.

Independent wrapper byte check: ASCII 8414 bytes, SHA-256 c7a07fae7b1bbfa3a98656121b2a8de0ce2a393c98f9a7adb863326e3d536edf equals terminal and manifest. JS SHA-256 implementation self-check against known abc vector passed before hashing wrapper. Wrapper declares embedded payload SHA-256 8298c8695822fb660db2ad92811b917eb0ddac25a38fc6d796ee85affc40fcba and decodes/decompresses, asserts hash, executes embedded payload, no sidecar in visible wrapper. Payload not decompressed or executed by M06; internal DP implementation, executed-payload independence and byte-exact rerun not independently established. This is not a full runtime attestation.

## Reported run and consumer decision
Producer terminal records earlier three RED harness attempts (not counted), final Python 3.13.5, -I -B -S wrapper command, exit 0, empty stderr, assertions PASS. Source-isolated module with exact helpers and unused stubs, not full package. Frozen comparison matches claim metadata: one n=256 look versus n=64/128/192/256 prefixes, H0 p=.05; boundaries 0/2/4/6, one-look 0.026250794003902102, four-look 0.08781485227271352. M06 checked reported ratio by division = 3.345226519992504, delta +6.156405826881142 percentage points. Early p=.0375241392 becomes final p=.0554442738. Producer reports independent=False/frozen=False DESCRIPTIVE, critical final VETO, each without p. No M06 model, witness or DP rerun.

Static source cross-check: tail uses exact Fraction(sum(comb(n,k)*a**k*(b-a)**(n-k)),b**n). validate recomputes learn(train)==locked; uses transfer and literal True independent/frozen; stateless, cannot enforce single inspection or independently establish those flags. transfer checks unique origins, unseen family labels relative to discovery, same contract, no exposed/human_hint flags, not independent provenance or Bernoulli assumptions.

Material consumer boundary: denominator is len(avoided), not total holdout rows. In a future admissible mixed applied/avoided cohort, do not quote parent-count as statistical denominator. Also eligible excludes critical but not losses; validate status VETO if critical OR losses. Thus a noncritical loss may coexist with a numeric conditional_p; status VETO takes precedence over any p-value. This is static inference from source, not a new executed case or evidence of failure of the frozen single-look experiment. Do not repair producer source solely on this observation; consumers must retain existing veto, report n/avoided and keep fixed independence/custody and inspection conditions.

M06 intake status: producer terminal located, scoped static provenance and aggregate consistency checked. Distinct QA/reviewer acceptance of embedded oracle and full reproducibility remains UNKNOWN. No new gate, threshold, corpus, test, registry, skill, promotion, main/ETAT, PR28/PR90, Oracle/Quant/project, credential, service, STOP, cost or activation changed. F29 gain UNKNOWN, R8 not executed, N4/N5 BLOCK pending existing independent F7/K0 custody/reference freeze; F24 real PARK/non-executed. Do not inspect actual hidden evaluation data or replay E03/D04. Next useful action: consume independent QA evidence when published; F29 native bridge only in admitted synthetic DEV, existing M03 binding and M02 model admission separate.
