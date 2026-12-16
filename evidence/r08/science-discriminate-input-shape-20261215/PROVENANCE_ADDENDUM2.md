# R08 — provenance runner V2

M06 review #7752660384 found that the previously committed runner blob 22980649713d4b1d764f0f729143838a13da236c had a syntax error. Its earlier 5/5 terminal was not proven to come from those exact bytes; that terminal remains a reported result with UNKNOWN provenance.

The corrected runner is a separate artifact:
- provenance_runner_fixed.py Git blob: b4bde71781f1e4244788fa67ca41d837b56c0a3c
- SHA-256: ecaf38f3779ed31d8ed7867026cac91db36c72235a6d37fbfa300b744c739dde
- terminal Git blob: fb47d2f39bbd50fb7923ad25321187a381729c00
- terminal SHA-256: 0d0597df2b0fd91d5240419c561ffc07518529b278f727db129e8e30e1ebe137

The runner checks the exact baseline science.py blob 71a281f1179d338ce9fe873266b0b865b94824fa, candidate blob 548e774afe5c9ec9e677b83931237bb3fd31220a, and committed test file blob 998177bdea81b9394afc038e593149516a89c6bc before importing and running that test file.

Executed:
- python3 -m py_compile provenance_runner_fixed.py — PASS
- python3 -I -B -S provenance_runner_fixed.py — exit 0
- test_science_input_shape.DiscriminateInputShape — 5/5 PASS

The V1 runner is not reused. This closes the runner syntax/provenance gap only. The result remains DEV-only; M02 review and owner integration of science.py remain PARK. No product source, main, ETAT, PR23, runtime, model, Oracle, Quant, real project, permission, cost or activation changed.
