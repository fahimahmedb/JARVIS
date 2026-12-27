# Full-module regression addendum — M01 DEV

Date: 2026-12-16. Supplements the historical RECEIPT.md, without replacing it.

Candidate commit: c6c5ebf5fd85970974ec5ecb3dcbca9856e8e66e. Exact full source Git blob: 5644f30bf01035754a88a698aa74c5a73f9d02b5 (23345 bytes). Source and all five test files were reconstructed from GitHub reads and locally checked using Git blob SHA-1 before execution.

Test blobs:
- test_m01_context_fixture.py: 2b48d12fc743f714297eee339afad5144ddf8022
- test_m01_context_wire_pin.py: 6200e804f3e44820818fae264bdc0bdf62f98614
- test_m01_decoded_tool_arguments.py: a2f69333773cb364046e248a2a3d32f9846e016b
- test_m01_preamble_exact.py: bc181c9ecbde5984b31d8b6e51889d69ff9b718d
- test_m01_preamble_count_stability.py: ca49d3f0e90e8bd448e6f457b8c8fe5e505dd04e

Executed using CPython 3.13.5, standard unittest in isolated scratch. Full module targeted suite 7/7 PASS, output identical to earlier regression receipt. All five relevant test modules: 43/43 PASS, exit 0, 0.302 s. See FULL-SUITE.log (Git blob 6247fa13a870dd3100ca5da5e33f8215053fb03d, SHA-256 6dac9326bb7a5c1115e4c54d136a32252ab7f044909817df37e28e9261928f05).

Scope: author regression, synthetic/mock inputs, not whole repository suite, not independent review, not native model/runtime or Oracle end-to-end. No access to shared host, no permission/token changes, no Quant changes, no STOP lifted, no promotion or activation. qualified=false preserved. Keep PR DRAFT pending independent review; current physical host status UNKNOWN. Next: independent reviewer validates exact code and tests, then authorized integration if admitted.
