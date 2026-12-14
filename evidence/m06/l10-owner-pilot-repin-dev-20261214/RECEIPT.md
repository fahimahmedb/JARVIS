# M06 — L10 owner pilot repin DEV, 2026-12-14

Scope: existing synthetic-only CLI after M04 memory and M06 PR50 integration. No host, model, real project, grant, cost, activation or ETAT change. Previous terminal #7711748254. Original pilot 922502559bf84ffdd2d12ec83d9a3c70bf92aa77, candidate ff02e85e5a31fa1a745534847d226f83f6323fda. Only two hash literals change, no behavior/policy weakening. Memory d2082b3e6d81836a878d6eea5275d28a628ce542 -> 74fe8113f3512d58450d3342d33ed8cdaebd8d56; receipt 457b1c8c70240cc6608a1c1221e63dd31f8b8165 -> c6dad37397d7aa2853b3b05822baff6bb5d619f8. Other eight pins unchanged. Tested against source main aa5cdac6b208b8279ae9df7428735f42ff2ea903, all 11 file blobs including original pilot re-read in nontruncated tree at 8450cfbca995dc4a82e7405efdba697bb9476f6d. Complete dependency bytes independently rehashed locally.

Actual local Python 3.13.5 PID1566 exit0: two negative controls reproduce the original and partial-pin failure; corrected candidate 12/12 CLI controls, historical frozen receipt suite 18/18 explicitly rerun because its dependencies changed. Real Git fixtures only; exit 0 bound text with UNKNOWN claim and no authority, exit 3 no match, exit 2 refusal, exit 1 integrity/interpreter block. Same-size tampering refused, restoration and all pins verified. No model learning or final blind test.

Initial PID1201 stdout (retained) stopped on wrong test expectation: one-word "snapshot" returned QUOTE_SIZE, not QUOTE_NOT_EXACT_OR_AMBIGUOUS. Corrected only the harness oracle after reading the guard minimum 3 words. Historical 18-case suite still exercises real ambiguous quotes. No product change between attempts, no double count of initial cases. "historical RED" in final log means old/partial pilot run again in current harness. Initial traceback observed in tool output, not retained in stdout file; no invented stderr artifact.

Reproduce in a disposable copy of the exact PR checkout (never an active checkout): copy regression.py from this evidence directory to the checkout root; run python -I -B regression.py with isolated HOME/TMPDIR and Git available. Harness temporarily mutates pilot/dependency in that scratch only, restores in finally, and verifies all blobs and removal of its fixture directory. Do not execute against production or shared checkout.

Exact raw evidence:
- regression.py 4904fb847beaeb3faf4e5470ded4df606319029a; SHA256 12eed1927b6ed16d9771083839a50ff6562e78d2a02b7f334e783b510ebea900
- regression.log b33b998dd30afc0cfbd54183dabd4288b114dd98; SHA256 a23dd9496dd9d387b525cd8d3db356a25514da2059e7c0d97301eee16280a9dc
- regression-initial.py a419f356879e10bb121859c1bfde2c6311881699
- regression-initial.log e4a97bb5afab94bdc754dda11796a1bcd71c7d1a (stdout only)
Decision: narrow DEV correction for review. Not a promotion, model gain, production admission or F24/R8 completion.
