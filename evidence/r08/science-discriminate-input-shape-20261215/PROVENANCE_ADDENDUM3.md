# R08 provenance runner V3

M02 review #7752830173 identified two remaining provenance gaps. Both are corrected in V3.

## Helper fragment
HELPERS_SOURCE is a selected fragment, not the complete strategy.py file, so its Git blob must not be compared directly to the full-file blob. I re-extracted the exact functions require, natural, label, impact and frontier from the pinned strategy.py source blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e. The extracted 1,633-character fragment matches witness.HELPERS_SOURCE byte-for-byte. Its own Git blob is b87b73c18389157c0b8dd3d2f1ace903921c953e. Runner V3 asserts that fragment blob before executing the test.

## Manifest
The historical PROVENANCE_SHA256SUMS is retained unchanged. Its V2 entry points to the V1 filename. PROVENANCE_SHA256SUMS_V3 is the authoritative manifest for V3 and uses the exact V3 runner and terminal paths.

## V3 identities and run
- provenance_runner_v3.py Git blob 309e28d9fb5e69c884dac9a65b3da8cfd7ef7499; SHA-256 935f4347ff794f5ed9e0559f8edce1d2695bc0ba9d65ddf39bc44b99cada73cf.
- provenance-v3-terminal.log Git blob 4adab318db8b569b49f12f52b19a73d1f0f7f0c5; SHA-256 fe7eb43e36073a7dc7b76e32a33a4cb2249b53fa36dea8a3911b67a08d8ebe0f.
- Strategy full source blob 37b5a6e3e5b631ede7cb9b7160a07f8571165e9e; extracted helper fragment blob b87b73c18389157c0b8dd3d2f1ace903921c953e.
- Science baseline, candidate and committed test blobs remain 71a281f1179d338ce9fe873266b0b865b94824fa, 548e774afe5c9ec9e677b83931237bb3fd31220a and 998177bdea81b9394afc038e593149516a89c6bc.

Executed with CPython 3.13.5:
- py_compile provenance_runner_v3.py: PASS.
- python3 -I -B -S provenance_runner_v3.py: exit 0.
- Committed test file: 5/5 PASS.

V1 and V2 remain historical and are not invoked by V3. The V3 result is DEV-only. M02 re-review and owner integration of science.py remain PARK. No product source, main, ETAT, PR23, runtime, model, Oracle, Quant, real project, permission, cost or activation changed.
