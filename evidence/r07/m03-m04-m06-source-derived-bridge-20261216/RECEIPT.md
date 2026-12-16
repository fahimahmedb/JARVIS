# R07 — M03 / M04 / Hermes / M06 source-derived bridge

**Verdict:** `PASS_SCOPE_R07_SOURCE_DERIVED_M03_M04_HERMES_M06_COMPOSITION`  
**Finding:** `FINDING_RESULT_READER_SIGNATURE_MISMATCH_RESOLVED_AT_COMPOSITION_SITE`  
**Disposition:** `PASS_SCOPE` / `PARK_FULL_HERMES_PACKAGE_IMPORT_AND_REAL_M03_ADMISSION`

## Scope and baseline

- Evidence-only branch published from `main` HEAD `fc4ca7b3fb365b98d95381884d4e81cf87bbe258`; `ETAT.md` blob `3e4576e78bb959cfe7e3cbf60f4aaa71bf9b2953`. The witness executed against the immediately preceding source snapshot `715342880a4d19e0a11e8ceb84bdecfac326f963`; the only intervening commit changed `ETAT.md`, not source files.
- M04 controller candidate consumed read-only from `m04/controller-m03-project-binding-20261216`, HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`. It is diverged from current main (16 ahead / 33 behind); it was not rebased, merged, or modified.
- Main M04 binder source: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- M06 verifier source: `tools/m06_l10_native_find_dev.py` blob `b378c99e4814f1982f9f681756fd27730f98653a`, with receipt helpers and source guards pinned in `source-pins.json`.
- Hermes upstream pin: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64` (v1.0.2).

## Finding and minimal composition

The candidate M04 controller exposes `result_reader(grant, args)`, while the M04 binder calls its supplied `result_reader(args)`. Direct wiring was executed and failed closed before reading. The minimal composition adapter `functools.partial(controller_read, grant)` was then used; no product code or durable wrapper was added.

## Executed checks

- Nominal source-derived chain: synthetic M03 scope fixture → guarded M04 controller → M04 binder → source-derived Hermes registry method slice → M06 `FIND_MANY` verifier: PASS.
- Bare worker thread without propagated context: refused before reading.
- Worker thread wrapped with the pinned Hermes `propagate_context_to_thread` ContextVar core: successful dispatch and M06 verification.
- Toolset selection: `jarvis_m04_document` is visible when explicitly enabled and under unrestricted selection; hidden for empty or explicitly disabled selection.
- Wrong session scope: refused.
- M03 project mismatch: refused before transport construction.
- Unknown M03 guard: refused before transport construction.
- Sticky revocation remains terminal even if the external guard later returns true.
- Revocation during read: refused without returning a projection.
- Callback retained after controller close: refused.
- M06 final authority check revoked on check 10: refused at final gate.
- The nominal M06 receipt remains `claim_status=UNKNOWN`, `authority_granted=false`, `model_coverage=EXCERPTS_ONLY`.

The reproducible witness is stored as `witness.py.gz.b64`. Decode with:

```sh
base64 -d witness.py.gz.b64 | gzip -dc > witness.py
python3 -I -B -S witness.py
```

## Limits — not promoted

This is a **source-derived contract test**, not a full module integration:
- M04 binder/controller and M06 verifier function slices were transcribed from their pinned blobs; the full JARVIS package was not imported.
- Hermes `ToolRegistry` is a source-derived relevant method slice. The full Hermes package/module was not imported; plugin paths were not exercised, and the dispatch argument-validation helper was reduced to required/unknown checks for this valid-schema test.
- The pinned `propagate_context_to_thread` ContextVar propagation core was exercised with no CLI prompt callbacks in the scratch.
- The M04 controller candidate was transcribed from its branch source blob; `GhReadOnlyGet` and `GitHubDocumentReader` were synthetic doubles.
- The M03 scope was a synthetic fixture, not a trusted request-origin proof. The Transverse trusted-request-origin blocker remains in force.

No live M03 controller, Hermes agent, GitHub transport, credentials, Oracle, Quant service, real project, model, or iPhone route was used. This result does **not** clear `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, any STOP, or any admission. No activation, permission, spend, main-branch change, or `ETAT.md` change was made.

## Next action

R07's bounded source-derived composition lot is complete. A full Hermes module/runtime test remains parked until the exact checkout and authorized DEV environment are available. The trusted M03 request-origin proof remains blocked with its owner; no synthetic fixture can substitute for it.
