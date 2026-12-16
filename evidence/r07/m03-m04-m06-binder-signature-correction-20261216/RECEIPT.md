# R07 corrective receipt — M03 → M04 → Hermes → M06 binder contract

Date: 2026-12-16  
Status: **PASS_SOURCE_DERIVED_BRIDGE_RETEST_SCOPED**  
Supersedes: the callback-signature conclusion and nominal-chain PASS in the earlier R07 receipt at `support/r07-m03-m04-m06-source-derived-bridge-20261216`.

## Purpose

Correct one material source-transcription error found while reconciling the previous R07 bridge against current canonical source. This correction is evidence-only. It does not modify product code, `ETAT.md`, the M04 candidate branch, or the previous R07 branch.

Publication branch: `support/r07-m03-m04-m06-binder-signature-correction-20261216`  
Base: `main@61c464fbf03e3fb2ad6852f3871b5f5cb8d7aeb0`

## Finding and challenge

The previous witness pinned `jarvis/hermes_document.py` to blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, but its transcribed `bind_document_tool` slice called:

```python
row=result_reader(args)
```

The exact pinned source calls:

```python
row=result_reader(grant,args)
```

The M04 candidate controller callback has the matching two-argument signature:

```python
def result_reader(request_grant,args):
```

The old witness therefore manufactured a signature mismatch and used `partial(controller_read,grant)` to compensate. Against the actual binder contract, that partial adapter is wrong: the binder supplies `grant,args`, so the pre-bound grant would be supplied twice.

Consequences:
- The old `REFUSED_TYPE_MISMATCH_BEFORE_READ` result is invalid.
- The old nominal chain that depended on the partial adapter is not valid evidence of the actual binder/controller composition.
- The earlier bridge PASS is superseded for that seam. The previous branch and files remain untouched.

## Minimal correction and executed verification

The original witness artifact is pinned by its Git blob and decompressed script SHA in `source-pins.json`. `correction.patch` records the exact minimal transformation. The corrected script SHA-256 is `db99356b5ed9c431a984e4bcf22ef9c593ed13b55d07f2a11b31e2ef7b86c2f4` (67,898 bytes).

Executed once in an isolated ChatGPT Python scratch (CPython 3.13.5), not in a JARVIS checkout or authorized JARVIS DEV runtime. The script uses source-derived function slices, synthetic scope/transport/reader fixtures, and no network, credentials, Oracle, Quant, or real project.

Results:
- Direct `result_reader(grant,args)` wiring: **PASS**; one reader call.
- `partial(controller_read,grant)` negative control: refused before reader access.
- Corrected source-derived M03-scope-fixture → M04 candidate controller → binder → Hermes ToolRegistry slice → M06 verifier composition: **PASS, scoped**.
- Bare thread without propagated context: refused; propagated context: pass.
- M03 project mismatch and unknown guard: refused before transport construction.
- Sticky revocation: no read; revocation during read: no projection; escaped callback after close: refused.
- M06 verifier: 4 verified batch queries; `authority_granted=false`, `claim_status=UNKNOWN`, `model_coverage=EXCERPTS_ONLY`; final revocation refused at the final gate.

The exact test summary is in `terminal.log`.

## Limits preserved

- The M03 scope is a synthetic fixture; trusted request-origin provenance is still **UNKNOWN/BLOCKED**.
- The M04 controller is still an unmerged candidate on `m04/controller-m03-project-binding-20261216`; at this publication snapshot it is 16 commits ahead / 59 behind current main. No promotion or merge is implied.
- The full Hermes package and full JARVIS package were not imported. This is a source-derived function-slice bridge, not full-module or runtime qualification.
- No live Hermes agent, Oracle, Quant service, real project, network call, credential, installation, deployment, activation, or spending was used.
- No STOP was lifted. No production or permanent activation is authorized by this receipt.

## Decision and next gate

`PASS_SOURCE_DERIVED_BRIDGE_RETEST_SCOPED` for the corrected callback seam and synthetic source-derived composition only.  
`BLOCK_FULL_MODULE_RUNTIME_QUALIFICATION` pending an exact checkout and authorized DEV runtime.  
`PARK_TRUSTED_M03_ORIGIN_AND_M04_CANDIDATE_PROMOTION` with their respective owners; R07 does not resolve those gates.

The next admissible R07 action is a full-module retest only after the M04 candidate is reconciled with current main and the required M03 trusted-origin evidence is admitted. Until then, this receipt is the corrected scoped proof; it is not an activation decision.
