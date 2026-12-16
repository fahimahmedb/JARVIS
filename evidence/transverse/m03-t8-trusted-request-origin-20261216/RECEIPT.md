# Transverse — T8 trusted request-origin crosswalk (DEV evidence only)

**Verdict:** `PASS_SCOPE_TRANSVERSE_T8_TRUST_ORIGIN_DEPENDENCY_REVIEW` / `BLOCK_TRUSTED_REQUEST_ORIGIN_NOT_IDENTIFIED` / `PARK_M03_IMPLEMENTATION`.

## Role and boundary

Ingénieur transverse: raccord/correctif ciblé entre les contrats de provenance T3 et T8. This is a cross-role evidence note, not a M03 implementation, not an independent identity review, and not an approval of PR99. M03 remains owner of its SFD, code, tests and acceptance criteria.

## Exact current pins at publication

- main: `e2acb05d859018b7d13011e02512bfc4b322e01f`
- ETAT blob: `58a86761f5f7b96deb90af0e66484cc5b810d19f`
- MANDAT blob: `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`
- AGENTS blob: `60aacdfab4617ce65fbb07360c2ab221e604d411`
- roles/README blob: `49f7fc0bedcaae8897dc6a59f411e9ae8a0521a0`
- PR99: `a1b8c0c180a0661059223985c967eef91091ef9b`, OPEN/DRAFT, unmerged.
- T8 review branch: `m03/t8-request-provenance-contract-review-20261216`, HEAD `d18126d4cf75c551ac2acab0ed8f9c8bbb2a9b6c`; receipt blob `95298ed11828c3ca87fcc3b83fb94f8db79fd8d8`; issue comment [#7755118688](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7755118688).
- T3 contract branch: `m03/t3-claim-binding-dev-20261216`, HEAD `4bd792d4fc7338cdc55e38a9703c910a0d51722a`; receipt blob `bec5f1f0fb4ba1e08ea6e0506a2535e899dc9b60`; contract witness blob `887574491438940d3d9fd8bcd6b329175a08fd9a`; terminal blob `9275444d81c6c51a2c35677c83bd428de730f92f`.

## Evidence reused, not replayed

T8's exact SFD blob is `88f0443bf56d3e06ea0972f50dd91e0d9607596a`; strategy blob `572cf8d2036bbc4cd0a44f891dcdc7aa097c846f`. The T8 receipt reports 10/10 static assertions on PR99's exact source pins. It finds that no request-A object reaches `Supervisor.admit_next()` or `LocalBackend.propose(candidates)`; the escalation payload is free text and the durable event is associated with B, not A.

T3's existing contract challenge reports CPython 3.13.5, 13/13 tests, exit 0. Its 13th case demonstrates that a caller-supplied `trusted_runs` index plus self-asserted producer/reviewer/oracle identity strings can be forged and accepted by a pure shape validator. The T3 receipt explicitly concludes that the trust source must be protected and external to the caller. This evidence is reused without rerunning the T3 or T8 tests.

## Cross-role finding

T8's proposed next step says to transmit an identity/fingerprint for request A emitted by a trusted caller. That is necessary but insufficient unless the origin itself is authenticated outside that caller. If the proposed `request_id`, `subject_sha`, `caller_id`, `trusted_runs` or equivalent fields are merely supplied by the same caller/model and validated for shape, T3's already-demonstrated forgery pattern applies unchanged.

The minimal safe dependency is therefore:

1. Reuse an already-authoritative, protected source for request A, if one exists; do not accept model-generated text or caller-asserted identity fields as proof of origin.
2. Bind the protected request to the exact subject/claim and objective version (and source fingerprint where applicable); reject a request from another subject or a stale objective.
3. Preserve that binding in the existing `ESCALATION_REQUESTED` event together with B, within the existing transaction. Do not add a queue, memory, registry or new authority.
4. If no protected request-origin source is currently available, keep T8 BLOCK/PARK; do not manufacture a trusted identity or claim that a schema field authenticates it.

The M03 T8 SFD already says that the model requests escalation but grants no permission. This crosswalk preserves that rule; it does not identify or create the missing protected source.

## Decision and limits

- Crosswalk only: no product code, tests, PR99, main, ETAT, permission, quota, STOP, Oracle, Quant, runtime, real project, credential or shared effect changed.
- No new test was executed. T3's 13/13 and T8's 10/10 are prior, exact-pinned evidence reused without replay.
- No protected request-origin source was identified in the reviewed T8 receipt/SFD; that remains UNKNOWN/BLOCK, not an inferred permission.
- No independent reviewer identity or PR approval is claimed.

**Next action for M03 owner:** identify and bind an existing protected request-origin source to A, or retain BLOCK/PARK until one is available; then test forged caller identity and cross-subject/stale-objective requests before any adoption. Transverse does not patch M03's core/supervisor paths.