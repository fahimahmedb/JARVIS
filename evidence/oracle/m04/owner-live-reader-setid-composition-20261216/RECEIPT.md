# M04 — OWNER LIVE reader ownership + setuid/setgid composition

**Verdict:** PASS_SOURCE_COMPOSITION_8_8 / REUSE_READER_WITNESS_3_PASS_AND_SETID_WITNESS_8_8 / PARK_FULL_PACKAGE_AND_LIVE_TRANSPORT / BLOCK_CREDENTIAL_HANDOFF_PENDING_ELF_CLOSURE.

## Canonical branch and source pins

- Composition branch: m04/owner-live-reader-setid-composition-20261216.
- Base main: 8ffb830f906ddb19cf59442064e5e647ea2cf1fb.
- Final observed main: 881833bdc61f3c2ba280eb3d455889241faa8d4d. ETAT blob 44b2b3a369911e146c2d50186f1a567b0c45b3c0. ETAT blob e18e86aa264869b494f7cd289f9f7909bd223116.
- Branch snapshot: dc67742703e7af08c49344758abce614bd60a195; 7 ahead / 7 behind; merge-base 8ffb830f906ddb19cf59442064e5e647ea2cf1fb. The main-side change is separate documentation; no rebase or merge.
- Combined `jarvis/owner_document.py` blob: ce58cb45c8bbefe46ec715e31c877071110b5c6f.
- Reader candidate source reused: m04/owner-live-controller-owned-reader-20261216, blob 3095efa5ef5fa121057dfbabe309d3132fda527e.
- Setid candidate source reused: m04/owner-live-setid-guard-code-20261216, blob 6ebff6339bb59fda3ecba4135fe7afee4d71d305.
- Combined maintained tests:
  - tests/test_m04_owner_document.py blob f0da4a00dc0d6b0f33fad823c1f09ed6fa07e55.
  - tests/test_m04_live_owner.py blob af91024a7d34d1575c4e4c9061585596451689e7 (unchanged from main).
  - tests/test_m04_owner_executable_privilege_bits.py blob c0d0aca8cf5bf8c9433748ef1d96be942524eac1.

## Minimal composition

The combined file is the reader-ownership candidate with the setid/setgid predicate from the separate guard candidate:
- `_trusted_live_gh()` is byte-for-byte identical to the setid candidate function.
- `_inspect_documents()`, generic `inspect_documents()`, and `inspect_live()` are byte-for-byte identical to the reader candidate functions.
- The generic LIVE API refuses before consulting a caller-supplied reader.
- The dedicated LIVE path creates its own reader and calls the private worker.
- The executable guard requires root ownership, rejects group/other write, and now also rejects `stat.S_ISUID | stat.S_ISGID`.
- `runtime_admitted` remains False.

## Verification actually performed

- Static source-composition checks executed against the exact fetched combined blob: 8/8 PASS:
  1. trusted executable guard equals the setid candidate;
  2. private worker equals the reader candidate;
  3. generic public API equals the reader candidate;
  4. dedicated LIVE path equals the reader candidate;
  5. setuid/setgid bits are rejected;
  6. root-owner guard retained;
  7. group/other-write guard retained;
  8. runtime admission remains False.
- Prior reader receipt reused, not replayed: blob e6267904e9b9c09b07574acbf0154a041f117382. Its source-derived witness recorded 3 assertions PASS for rejecting generic caller-owned LIVE readers and preserving local/capture behavior.
- Prior setid receipt reused, not replayed: blob 6d38dbbd2667438dd8b9e60952be2c4b5eb64dc5. Its source-derived witness recorded 8/8 assertions PASS for root-owned 0755 acceptance and rejection of 04755, 02755, 0775 and non-root-owned executable cases.
- The combined branch's three maintained test files were copied; they were not run in a complete checkout. The 8/8 result above is static source composition, not a package/runtime test.

## Limits retained

- `_inspect_documents` being private is a public-API boundary, not a sandbox against arbitrary Python code already executing in-process.
- The setuid/setgid check closes that executable metadata vector only. It does not prove complete ELF loader closure. The separate `PT_INTERP` candidate does not yet close `DT_FILTER` / `DT_AUXILIARY`; parent-chain and other loader metadata remain separate findings.
- No real `gh` executable, token, credential, network, Popen, project, service, runtime, Oracle or Quant was used. No LIVE handoff, activation, permission, STOP, cost, PR, merge or promotion occurred.
- C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK.

## Next action

On an exact authorized DEV checkout, run the three combined maintained tests and the full applicable M04 regression suite. Then reconcile the parent-chain/ELF candidates and close the remaining loader metadata counterexamples before any credential handoff. Keep LIVE and promotion parked.
