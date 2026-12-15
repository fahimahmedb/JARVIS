# R08 — G02/F04 — single-root loss sensitivity (DEV only)

Claim: #21 [7734857977](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7734857977). Main observed 03549909144c30fbf7551e6e5c5078b7496fa24f, base Astra III 44661d5efa3892cd41492a4eeab87c9da9242ea4. Other R08 claim #7734768604 terminal #7734916439 and close #7734931100, not reproduced. M06 #7734842233 separate. No runtime, project access or changes to main/ETAT, no qualification or approval.

Decision: PASS_SCOPE_DEV_ROOT_LOSS_SENSITIVITY / CANDIDATE_DEV_ONLY / PARK_ADOPTION. Under a caller-attested fixed root graph with every listed dependency necessary, nominal SUPPORTED is not necessarily robust to a single lost root. Preserve the existing corroborate result; remove all currently valid claims dependent on the selected lost root, use exact corroborate again. Never choose a favorable deletion to resolve a nominal conflict. The caller must attest the roots, source identity, actual validity and relevance; no new authority, automatic alternative search or gate. Scope limited to one root at a time; no probability, availability, root authenticity, independence, or live security proven. Cap 64 root scenarios; larger sets UNKNOWN. Multiple simultaneous losses, replacement of roots, actual dependency alternative logic and atomicity are not tested.

Reproduction in clean local scratch with the files in this directory: python -I -B test_root_loss.py. Test runs exact function fragments, not full package. Source GETs at base Astra III: strategy.py 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e (require/natural/label); evidence.py 137383196ff4c4dc61f27bf937859edf06decdf5 (Claim/reconcile); team.py e473156d8d909c3ccc307eb9da928b2ab7ab143e (_known/corroborate). Remote fragments re-extracted from these exact sources, Git blob SHAs checked against local execution pins; no dependency substitution in these functions, dataclass injected from standard library. Independent oracle enumerates combinations and compares sum of set cardinalities to union cardinality; no call to corroborate in oracle.

Actual Linux Chat Python 3.13.5 PID400, python -I -B test_root_loss.py, process exit0, outer container command successful, 3/3 methods, 4 source pins pre/post. 7203 nominal configurations (7^4 x3), 3050 not supported nominally, 4153 supported; 2341 fragile, 1812 robust, 12066 single-root residual scenarios, 7344 residual witness checks. Zero divergences from oracle. Three minimal witnesses and eight guard scenarios, no model invocation. Timing 0.336s is test-suite time only, no performance claim. The 7203 and 12066 are different levels of the same synthetic grid, not independent samples or mission counts.

Pins:
- strategy.part: aae75ad4c6de6f1ef23939e8dbdf1958967eb7b4
- evidence.part: f69ed0e52eb2e83efac8e9129be25c50ef8db44a
- team.part: 92dc437d382e02aaa49f6432d224ebdc920e6118
- root_loss.py: 391286476bdd0734bde5d858ec67bc2005d2f08b
- test_root_loss.py: 0deff27bedcf0ea43f51b9fcff49ab7787ac9bf9
- run.log: 69975f8348da5637d6edccec678854e646b918ab

Consumer M04/M06: review dependency semantics and whether nominal support needs a resilience diagnostic in a real evidence decision; keep existing admission and qualification unchanged. Any actual root loss or provenance change requires current independent verification, not this hypothetical simulation. PARK adoption until separate review and meaningful consumption. No additional cost.
