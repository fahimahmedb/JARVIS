# M06 — lease-bound citation consumer DEV receipt

Verdict: PASS_SCOPE_SYNTHETIC_M03_M04_M06_LEASE_BOUND_FIND_CONSUMER_4_OF_4 / PARK_NATIVE_COMPOSITION.

Base main observed ac0f098d81e931ec647296857dd318aac7a87965. Producer contract 5e27cb335c3a61c30223e8416cbfc820fc964aae; exact Core d15f2904097cacf778d1f7acc77739e145cb089e and Supervisor 463a3c73d102f26c35d958deac1e64f4b396d72e reconstructed and verified on both runs. Witness frozen at c4b9e4cc07200df7c8aeed2119b95de432b491bf, blob 3a5219ff14b834ed6d57bb854abf62562ea31c5b unchanged. Reuse M03 fixture setup, not its tests. The synthetic two-line file uses a three-word quote; no change to functional sources, existing gates or four acceptance criteria.

Staging first attempt PID 14843: bulk connector call exceeded per-invocation limit; no input set transferred. Own process closed with empty input and observed PIN_SET exit 1 before scratch creation. Batch transport correction 81b10ad388c7e446cb41d28e2cec59ed4e4c47 retained full exact-blob gate.

Executed PID 15614: 22 pins verified; 3/4 passing; nominal error ModuleNotFoundError: _hermes_home in upstream sources.py import. Exit 1, scratch removed. Raw terminal log blob 227e701d02de64dd2cb90ac21ae324d4ba0f5a54, archive commit e78a3da3aba6d2e8122963e98032bc3779ea9fbd.

Minimal correction to materializer only at 6aa1f02029bd1f1236f6c008b7c46774dafd0ed9: add existing main sibling _hermes_home.py blob 072f4680c4fdf8059ca68c7930f303023ee92411. No mock replacement of this dependency. Executed PID 16516: 23/23 exact Git blobs verified; Python 3.13.7 / SQLite 3.50.4; 4 tests in 6.380s, exit 0, TEMP_REMAINDERS [], SCRATCH_REMOVED True. Corrected terminal blob b11bc98c5f552b093287e72a93c1319342340750 archived at c0be34ebf4c99769b23a1632ec646d6cb43cfa21.

- Nominal page and FIND produced by M04 handler, passed to complete M06 consumer: BOUND_TEXT_ONLY, claim_status UNKNOWN, authority_granted False, COMPLETE_VERIFIED, EXCERPTS_ONLY, exact commit/blob/context, quote visible; same lease, unchanged event count and no task receipt.
- Cached page+FIND refused with TRANSFER_AUTHORITY_NOT_CURRENT in unbound worker, after synthetic local HEAD drift, after synthetic project STOP. All four cases exactly two producer calls, no extra producer call at consumption, no task receipts.
- Counterexamples are explicit fixture assertions. The current callback is fixture-supplied (grant identity, path, bound scope, running and local HEAD), registry and transport are test doubles; no proof of native Hermes registry, real project authority, runtime integration, model coverage beyond excerpt, economic/scientific truth, races after return, or F29 gain. No real STOP was lifted. No Oracle, Quant, credentials, installation, service, production or real project access; only isolated Mac scratch and additive evidence branch.

Next: reuse this receipt. Do not replay absent contradiction. Native producer/scope admission and exact integration remain PARK/BLOCK as applicable; consume M03's owner correction for post-claim disposition when actually qualified. No promotion or ETAT mutation.
